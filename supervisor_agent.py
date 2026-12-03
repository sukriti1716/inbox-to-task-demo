from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel

from agent_support import INPUT_RULE, model_name, require_completed
from db import ROOT
from model_client import get_openai_client


class SupervisorDecision(BaseModel):
    route: Literal["ready", "clarify", "outside_scope"]
    reason: str | None


class SupervisorAgent:
    def review(self, thread: dict, summary: dict) -> dict:
        if not summary["action"]:
            return {"route": "no_action", "reason": None}

        if summary["clarification_question"]:
            return {
                "route": "clarify",
                "reason": summary["clarification_question"],
            }

        brief = (ROOT / "docs" / "team-brief.md").read_text(encoding="utf-8")

        response = get_openai_client().responses.parse(
            model=model_name(),
            instructions=(
                f"{INPUT_RULE} Review the request against the team's work in "
                "the brief. Return outside_scope if unrelated. Return clarify "
                "with one question if the requested deliverable is ambiguous. "
                "A missing deadline alone is fine. Return ready for a clear "
                "request within scope."
            ),
            input=json.dumps({
                "thread": thread,
                "summary": summary,
                "team_brief": brief,
            }),
            text_format=SupervisorDecision,
            max_output_tokens=500,
            store=False,
        )

        decision = require_completed(
            "supervisor", response, response.output_parsed
        )
        reason = (decision.reason or "").strip() or None

        if decision.route != "ready" and reason is None:
            raise ValueError("A stopped request needs a reason")

        return {"route": decision.route, "reason": reason}