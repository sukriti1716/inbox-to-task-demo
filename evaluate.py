import json

from db import ROOT
from document_search import search_documents
from input_guard import clean_thread
from thread_agent import ThreadAgent

CASES = [
    (
        "compatibility.json", "2026-12-03", "c2",
        {"client-inventory.md", "testing-guide.md"},
    ),
    (
        "rollback.json", "2026-12-04", "r1",
        {"release-policy.md", "rollback-runbook.md"},
    ),
]


def main():
    agent = ThreadAgent()

    sample = clean_thread({
        "subject": "Contact dev@example.com",
        "messages": [{"id": "m1", "body": "Ask owner@example.com for the notes."}],
    })
    if "@" in json.dumps(sample) or sample["messages"][0]["id"] != "m1":
        raise AssertionError("The input guard should mask emails and preserve message IDs")

    for filename, due, message_id, expected_files in CASES:
        path = ROOT / "fixtures" / filename
        thread = clean_thread(json.loads(path.read_text(encoding="utf-8")))
        summary = agent.analyze(thread)

        if (summary["due_date"], summary["deadline_message_id"]) != (due, message_id):
            raise AssertionError(f"{filename}: incorrect deadline or source")

        print(f"{filename}: deadline passed")
        for mode in ("keyword", "vector", "hybrid"):
            rows = search_documents(summary["action"], mode=mode, limit=4)
            found = {row["source_file"] for row in rows}
            hits = expected_files & found

            print(f"  {mode}: {len(hits)}/{len(expected_files)} expected sources")
            if mode == "hybrid" and hits != expected_files:
                raise AssertionError(f"Hybrid retrieval missed {expected_files - found}")


if __name__ == "__main__":
    main()