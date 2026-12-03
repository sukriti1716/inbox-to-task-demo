"""Pause an Inbox to Task run for a human clarification and resume it."""

import argparse
import logging
from datetime import datetime, timezone
from uuid import UUID

from langgraph.types import Command, interrupt


NODE = "clarify_request"
MAX_ANSWER_LENGTH = 1000


def clarification_question(state):
    supervisor = state.get("supervisor") or {}
    summary = state.get("summary") or {}
    return (
            supervisor.get("question")
            or summary.get("clarification_question")
            or supervisor.get("reason")
            or "What should the issue cover?"
    )


def validate_answer(answer):
    if not isinstance(answer, str):
        raise ValueError("Enter your clarification as text.")
    answer = answer.strip()
    if not answer or len(answer) > MAX_ANSWER_LENGTH:
        raise ValueError("Enter a clarification of 1 to 1,000 characters.")
    return answer


def clarify_request(state):
    question = clarification_question(state)
    answer = validate_answer(interrupt({"review": "clarification", "question": question}))
    thread = state["thread"]
    messages = thread["messages"]
    prefix = "inbox-to-task-clarification-"
    used_ids = {message["id"] for message in messages}
    number = len(messages)
    while f"{prefix}{number}" in used_ids:
        number += 1

    reply = {
        "id": f"{prefix}{number}",
        "sender": "Inbox owner (terminal clarification)",
        "sent_at": datetime.now(timezone.utc).isoformat(),
        "body": f"Clarification question: {question}\nInbox owner answer: {answer}",
    }
    return {"thread": {**thread, "messages": [*messages, reply]}}


def resume_answer(graph, config, answer):
    answer = validate_answer(answer)
    snapshot = graph.get_state(config)
    if NODE not in snapshot.next or not any(
            task.name == NODE and task.interrupts for task in snapshot.tasks
    ):
        raise ValueError("This run is not waiting for clarification. Start a new run if it already ended.")
    return graph.invoke(Command(resume=answer), config=config)


def main():
    from langgraph.checkpoint.postgres import PostgresSaver

    from db import database_url
    from review_cli import show
    from workflow import build_graph

    logging.basicConfig(level=logging.INFO)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_id", type=UUID)
    parser.add_argument("answer")
    arguments = parser.parse_args()
    config = {"configurable": {"thread_id": arguments.run_id.hex}}

    with PostgresSaver.from_conn_string(database_url()) as saver:
        graph = build_graph(saver)
        try:
            resume_answer(graph, config, arguments.answer)
        except ValueError as error:
            raise SystemExit(str(error)) from None
        show(graph, config)


if __name__ == "__main__":
    main()
