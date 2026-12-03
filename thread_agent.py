from __future__ import annotations

import json
from datetime import date

from pydantic import BaseModel

from agent_support import INPUT_RULE, model_name, require_completed
from model_client import get_openai_client


class ThreadSummary(BaseModel):
    action: str | None
    due_date: str | None
    deadline_message_id: str | None
    clarification_question: str | None


class ThreadAgent:
    def analyze(self, thread: dict) -> dict:
        response = get_openai_client().responses.parse(
            model=model_name(),
            instructions=(
                f"{INPUT_RULE} Extract one request relevant to the inbox owner. "
                "Preserve the requested deliverable and important details. "
                "Use the latest explicitly confirmed deadline in YYYY-MM-DD "
                "and cite its message ID. An acknowledgment keeps the previous "
                "deadline. Use null for both deadline fields if unclear. "
                "Ask one clarification question when ownership is ambiguous. "
                "If the thread has no actionable request, return all nulls."
            ),
            input=json.dumps(thread),
            text_format=ThreadSummary,
            max_output_tokens=1000,
            store=False,
        )

        summary = require_completed(
            "thread", response, response.output_parsed
        ).model_dump()

        for field in ("action", "clarification_question"):
            summary[field] = (summary[field] or "").strip() or None

        due = summary["due_date"]
        source = summary["deadline_message_id"]

        if due is not None:
            if date.fromisoformat(due).isoformat() != due:
                raise ValueError("Expected a deadline in YYYY-MM-DD")
            if source not in {message["id"] for message in thread["messages"]}:
                raise ValueError("Unknown deadline message ID")
        elif source is not None:
            raise ValueError("A deadline source requires a date")

        if not summary["action"] and (due or summary["clarification_question"]):
            raise ValueError("A deadline or clarification requires an action")

        return summary