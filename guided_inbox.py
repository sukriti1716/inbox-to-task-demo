"""Select a Gmail thread and review Inbox to Task drafts in one session."""

import argparse
import json
import os
import re
import subprocess
import sys
from html import unescape
from pathlib import Path
from uuid import UUID

from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials

from clarification import MAX_ANSWER_LENGTH, NODE, clarification_question


ROOT = Path(__file__).resolve().parent
GMAIL_THREADS = "https://gmail.googleapis.com/gmail/v1/users/me/threads"
GMAIL_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]

USE_COLOR = (
        sys.stdout.isatty() and os.environ.get("TERM") != "dumb"
        and "NO_COLOR" not in os.environ
)
CYAN, GREEN, RED, DIM, BOLD = "1;36", "32", "31", "2", "1"

PROGRESS = {
    "read_thread": "Email request extracted",
    "review_request": "Request checked",
    "prepare_draft": "Issue draft prepared",
    "resolve_issue": "Proposed change prepared",
}


def style(text, color):
    return f"\033[{color}m{text}\033[0m" if USE_COLOR else text


def safe_text(value):
    return "".join(char for char in str(value) if char.isprintable() or char in "\n\t")


def section(title):
    print()
    print(style(title, CYAN))
    print(style("─" * 56, DIM))


def select_thread(query=""):
    section("1  Choose a Gmail conversation")
    if not query:
        query = input('Gmail search (e.g. subject:"Invoice Compatibility"): ').strip()
    if not query:
        return None

    credentials = Credentials.from_authorized_user_file(
        str(ROOT / "gmail-token.json"), GMAIL_SCOPES
    )
    with AuthorizedSession(credentials) as session:
        response = session.get(
            GMAIL_THREADS, params={"q": query, "maxResults": 10}, timeout=30
        )
        response.raise_for_status()
        threads = response.json().get("threads", [])

    if not threads:
        print("No conversations matched. Try another search.")
        return None

    label = "conversation" if len(threads) == 1 else "conversations"
    print(f"Found {len(threads)} matching {label}.")
    for index, thread in enumerate(threads, start=1):
        snippet = re.sub(r"</?b>", "", thread.get("snippet", ""), flags=re.IGNORECASE)
        snippet = "".join(char for char in unescape(snippet) if char.isprintable())
        print(f"  {style(str(index), BOLD)}  {snippet or thread['id']}")
    print("  0  Cancel")

    choices = {str(index): thread["id"] for index, thread in enumerate(threads, start=1)}
    valid_numbers = ", ".join(choices)
    while True:
        choice = input(f"Select a conversation ({valid_numbers}) or type 0 to cancel: ").strip()
        if choice in {"", "0"}:
            return None
        if choice in choices:
            return choices[choice]
        print(f"Enter one of these numbers: {valid_numbers}, or 0 to cancel.")


def run_cli(*arguments, verbose=False):
    messages = {
        "start": "Reading the selected email and preparing an issue draft…",
        "show": "Loading the saved run…",
        "decide": "Updating the issue review…",
        "decide-fix": "Updating the proposed change review…",
        "retry": "Retrying the saved issue draft…",
        "answer": "Rechecking the request with your answer…",
    }
    print(f"\n{style(messages[arguments[0]], CYAN)}", flush=True)
    if arguments[0] == "answer":
        script, script_args = "clarification.py", arguments[1:]
    else:
        script, script_args = "review_cli.py", arguments
    process = subprocess.Popen(
        [sys.executable, "-u", str(ROOT / script), *script_args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
    )
    output = []
    with process.stdout:
        for line in process.stdout:
            output.append(line)
            if verbose:
                print(safe_text(line), end="", flush=True)
            elif line.startswith("Run ID: "):
                print(style(safe_text(line.rstrip()), DIM), flush=True)
            else:
                progress = re.match(r"INFO:workflow:node=(\w+) elapsed_ms=", line)
                if progress and progress[1] in PROGRESS:
                    print(style(f"  · {PROGRESS[progress[1]]}", DIM), flush=True)

    if process.wait():
        if not verbose:
            print(safe_text("".join(output)), end="")
        run_id = arguments[1] if arguments[0] != "start" else next(
            (line.removeprefix("Run ID: ").strip() for line in output
             if line.startswith("Run ID: ")),
            None,
        )
        if run_id:
            print(f"Reopen guided_inbox.py and paste this Run ID: {safe_text(run_id)}")
        raise SystemExit("Workflow command failed. See the details above.")

    for index, line in enumerate(output):
        if line.strip() != "{":
            continue
        payload = "".join(output[index:])
        try:
            state, end = json.JSONDecoder().raw_decode(payload)
        except json.JSONDecodeError:
            continue
        if isinstance(state, dict) and "run_id" in state:
            tail = payload[end:].strip("\n")
            _, separator, diff_body = tail.partition("--- ")
            diff = f"--- {diff_body}" if separator else ""
            return state, diff or state.get("resolution", {}).get("diff", "")
    raise SystemExit("The review CLI did not report the run state. Try --verbose.")


def show_issue(state):
    section("2  Review the GitHub issue")
    draft = state["draft"]
    print(style(safe_text(draft["title"]), BOLD))
    print(safe_text(draft["description"]))
    if draft.get("checklist"):
        print("\n" + style("Checklist and sources", BOLD))
    for item in draft.get("checklist", []):
        print(f"  · {safe_text(item['text'])}")
        if item.get("source_id"):
            print(style(f"    Source: {safe_text(item['source_id'])}", DIM))
    if draft.get("due_date"):
        print(f"\nDue {safe_text(draft['due_date'])}")


def show_fix(state, diff):
    section("3  Review the proposed change")
    resolution = state["resolution"]
    print(style(safe_text(resolution["heading"]), BOLD))
    print(f"File: {safe_text(resolution['path'])}")
    if state.get("issue", {}).get("url"):
        print(f"GitHub issue: {safe_text(state['issue']['url'])}")

    print()
    for line in diff.splitlines():
        color = DIM
        if line.startswith("+") and not line.startswith("+++"):
            color = GREEN
        elif line.startswith("-") and not line.startswith("---"):
            color = RED
        print(style(safe_text(line), color))
    if not diff:
        print("Diff unavailable. Run with --verbose to inspect the CLI output.")

    guides = sorted({
        evidence["source_file"]
        for citation in resolution.get("citations", [])
        for evidence in citation.get("evidence", [])
        if evidence.get("source_file")
    })
    if guides:
        print(style(f"\nSources: {safe_text(', '.join(guides))}", DIM))


def review(result, *, verbose=False):
    state, diff = result
    run_id = state["run_id"]
    stages = {
        "awaiting_issue_approval": "decide",
        "awaiting_fix_approval": "decide-fix",
    }
    while True:
        if NODE in state.get("next", []):
            section("Clarify the request")
            print(safe_text(clarification_question(state)))
            answer = input("Your answer (Enter to pause): ").strip()
            if not answer:
                print(f"Paused. Run ID: {run_id}")
                return
            if len(answer) > MAX_ANSWER_LENGTH:
                print("Keep the answer to 1,000 characters or fewer.")
                continue
            state, diff = run_cli("answer", run_id, answer, verbose=verbose)
            continue

        command = stages.get(state.get("status"))
        if state.get("status") == "awaiting_approval":
            if "approve_issue" in state.get("next", []):
                command = "decide"
            elif "approve_fix" in state.get("next", []):
                command = "decide-fix"
        if not command:
            break
        if command == "decide":
            show_issue(state)
            approve_action = "publish the GitHub issue"
        else:
            show_fix(state, diff)
            approve_action = "open a draft pull request"

        print()
        print(f"  {style('approve', GREEN)}  {approve_action}")
        print(f"  {style('reject', BOLD)}   give feedback and request a revision")
        print(f"  {style('quit', DIM)}     pause this run")

        while True:
            choice = input("Decision (approve / reject / quit): ").strip().lower()
            if choice in {"quit", "q"}:
                print(f"Paused. Run ID: {run_id}")
                return
            if choice in {"approve", "a"}:
                state, diff = run_cli(command, run_id, "approve", verbose=verbose)
                break
            if choice in {"reject", "r"}:
                feedback = input("What should change? ").strip()
                if feedback:
                    state, diff = run_cli(
                        command, run_id, "reject", "--feedback", feedback, verbose=verbose
                    )
                    break
                print("Enter feedback to request a revision.")
            else:
                print("Enter approve, reject, or quit.")

    section("Run result")
    if state.get("status") == "draft_pr_opened":
        print(style("Draft pull request opened", GREEN))
    else:
        print(f"Status: {safe_text(state.get('status', 'unknown'))}")
        reason = state.get("resolution", {}).get("reason") or state.get("supervisor", {}).get("reason")
        question = state.get("summary", {}).get("clarification_question")
        for detail in dict.fromkeys((reason, question)):
            if detail:
                print(safe_text(detail))
    for label, key in (("GitHub issue", "issue"), ("Draft pull request", "pull_request")):
        url = state.get(key, {}).get("url")
        if url:
            print(f"{label}: {safe_text(url)}")
    print(style(f"Run ID: {run_id}", DIM))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verbose", action="store_true", help="show workflow logs and raw output")
    args = parser.parse_args()

    section("INBOX TO TASK")
    print("Gmail  →  GitHub issue  →  Draft pull request\n")
    entry = input("Gmail search or saved Run ID (Enter for search prompt): ").strip()
    run_id = None
    if entry:
        try:
            run_id = UUID(entry).hex
        except ValueError:
            pass
    if run_id:
        result = run_cli("show", run_id, verbose=args.verbose)
        if result[0].get("next") == ["prepare_draft"]:
            choice = input("Issue draft is pending. Type retry to continue or Enter to quit: ")
            if choice.strip().lower() != "retry":
                return
            result = run_cli("retry", run_id, verbose=args.verbose)
        review(result, verbose=args.verbose)
        return

    thread_id = select_thread(entry)
    if thread_id:
        review(run_cli("start", "--gmail-thread", thread_id, verbose=args.verbose),
               verbose=args.verbose)


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nClosed guided review.")
