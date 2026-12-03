import argparse
import json
import logging
from pathlib import Path
from uuid import UUID, uuid4

from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.types import Command
from openai import OpenAIError

from db import database_url
from github_client import PublicationError
from input_guard import clean_thread, redact
from workflow import build_graph


def show(graph, config):
    snapshot = graph.get_state(config)
    if not snapshot.values:
        raise ValueError("Run not found")

    output = {
        key: value for key, value in snapshot.values.items()
        if key != "thread"
    }
    output["run_id"] = config["configurable"]["thread_id"]
    output["next"] = list(snapshot.next)

    if any(task.interrupts for task in snapshot.tasks):
        if "approve_fix" in snapshot.next:
            output["status"] = "awaiting_fix_approval"
        elif "approve_issue" in snapshot.next:
            output["status"] = "awaiting_issue_approval"

    resolution = output.get("resolution", {})
    if resolution:
        output["resolution"] = {
            key: value for key, value in resolution.items()
            if key not in {"updated_text", "diff"}
        }

    print(json.dumps(output, indent=2))

    if resolution.get("diff"):
        print(resolution["diff"])


def main():
    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("setup")

    start = commands.add_parser("start")
    source = start.add_mutually_exclusive_group(required=True)
    source.add_argument("--thread-file", type=Path)
    source.add_argument("--gmail-thread")

    for name in ("show", "decide", "decide-fix", "retry"):
        command = commands.add_parser(name)
        command.add_argument("run_id", type=UUID)

        if name in {"decide", "decide-fix"}:
            command.add_argument("decision", choices=["approve", "reject"])

        if name in {"decide", "decide-fix", "retry"}:
            command.add_argument(
                "--feedback",
                default="",
                help="Describe what should change in the next draft.",
            )

    args = parser.parse_args()

    with PostgresSaver.from_conn_string(database_url()) as saver:
        if args.command == "setup":
            saver.setup()
            print("Checkpoint tables ready.")
            return

        graph = build_graph(saver)
        run_id = uuid4().hex if args.command == "start" else args.run_id.hex
        config = {"configurable": {"thread_id": run_id}}

        if args.command == "start":
            if args.gmail_thread:
                from gmail_client import get_thread

                thread = get_thread(args.gmail_thread)
            else:
                thread = json.loads(args.thread_file.read_text(encoding="utf-8"))

            cleaned = clean_thread(thread)
            print(f"Run ID: {run_id}", flush=True)
            graph.invoke({"thread": cleaned}, config=config)

        elif args.command != "show":
            snapshot = graph.get_state(config)
            if not snapshot.values:
                parser.error("Run not found.")

            paused = any(task.interrupts for task in snapshot.tasks)
            approval_waiting = paused and any(
                node in snapshot.next
                for node in ("approve_issue", "approve_fix")
            )
            feedback = redact(args.feedback).strip()

            if args.command == "retry":
                if approval_waiting:
                    # At a review pause, retry means regenerate the draft.
                    graph.invoke(
                        Command(resume={
                            "decision": "reject",
                            "feedback": feedback,
                        }),
                        config=config,
                    )
                elif paused:
                    parser.error("This run is paused at a different kind of interrupt.")
                elif not snapshot.next:
                    parser.error("This run has finished and has no pending work.")
                elif feedback:
                    parser.error("--feedback applies when a draft is waiting for approval.")
                else:
                    # Resume the pending step after a technical failure.
                    graph.invoke(None, config=config)
            else:
                expected = (
                    "approve_issue"
                    if args.command == "decide"
                    else "approve_fix"
                )
                if not approval_waiting or expected not in snapshot.next:
                    parser.error(f"This run is not waiting at {expected}")

                if args.decision == "approve" and feedback:
                    parser.error("Use reject with --feedback to request changes.")

                graph.invoke(
                    Command(resume={
                        "decision": args.decision,
                        "feedback": feedback,
                    }),
                    config=config,
                )

        show(graph, config)


if __name__ == "__main__":
    try:
        main()
    except OpenAIError as exc:
        raise SystemExit(
            f"OpenAI request failed: {type(exc).__name__} "
            f"(code: {getattr(exc, 'code', None)}). "
            "Check the model, API project, and credit balance."
        ) from None
    except (ValueError, KeyError, PublicationError) as exc:
        raise SystemExit(str(exc)) from None