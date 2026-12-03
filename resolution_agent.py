from __future__ import annotations

import json
import re
from difflib import unified_diff

from pydantic import BaseModel

from agent_support import INPUT_RULE, log_usage, model_name, require_completed
from document_search import search_documents
from model_client import get_openai_client


class ProposedBullet(BaseModel):
    text: str
    passage_ids: list[str]


class ResolutionDraft(BaseModel):
    heading: str | None
    bullets: list[ProposedBullet]
    missing_information: str | None


class EvidenceError(ValueError):
    """The draft omitted a citation or selected an unavailable passage."""


SEARCH_TOOL = {
    "type": "function",
    "name": "search_project_docs",
    "description": "Search the team's project guides for documentation facts.",
    "strict": True,
    "parameters": {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    },
}


def normalized_heading(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))

class ResolutionAgent:
    def _choose_search(self, issue: dict, missing: str | None) -> str:
        response = get_openai_client().responses.create(
            model=model_name(),
            instructions=(
                f"{INPUT_RULE} Call the search tool with one short query for "
                "the facts needed to finish the original documentation request. "
                "If a gap is supplied, focus on that gap. "
                "Use reviewer_feedback from the issue to focus the search "
                "while keeping the original email's scope."
            ),
            input=json.dumps({
                "issue": issue,
                "missing": missing,
            }),
            tools=[SEARCH_TOOL],
            tool_choice={"type": "function", "name": "search_project_docs"},
            parallel_tool_calls=False,
            max_output_tokens=500,
            store=False,
        )
        log_usage("resolution_search", response)

        calls = [item for item in response.output if item.type == "function_call"]
        if (
                response.status != "completed"
                or len(calls) != 1
                or calls[0].name != "search_project_docs"
        ):
            raise ValueError("Expected one project documentation search call")

        query = json.loads(calls[0].arguments)["query"].strip()
        if not 1 <= len(query) <= 300:
            raise ValueError("Invalid search query")

        return query

    def _draft_edit(
            self,
            issue: dict,
            original: str,
            passages: dict,
            citation_feedback: str | None,
    ) -> ResolutionDraft:
        response = get_openai_client().responses.parse(
            model=model_name(),
            instructions=(
                f"{INPUT_RULE} Propose one new Markdown section that completes "
                "the original documentation request. Treat the issue checklist "
                "as suggestions and exclude anything outside the original request. "
                "Use reviewer_feedback from the issue to revise the proposed edit "
                "while keeping the original email's scope. "
                "Use citation_feedback, if present, to correct citation errors. "
                "Give a short heading without Markdown marks and one to six "
                "single-line bullets. Each bullet must cite at least one exact "
                "passage_id from the supplied passages. Select passages that "
                "support the entire bullet. Put IDs in passage_ids. "
                "Describe checks to run without claiming they ran. "
                "If evidence is missing, or the task requires changing code, "
                "deploying, running live checks, or editing an existing section, "
                "return a null heading, an empty bullet list, and explain what "
                "is missing."
            ),
            input=json.dumps({
                "issue": issue,
                "current_file": original,
                "passages": list(passages.values()),
                "citation_feedback": citation_feedback,
            }),
            text_format=ResolutionDraft,
            max_output_tokens=2200,
            store=False,
        )
        return require_completed("resolution", response, response.output_parsed)

    def propose(
            self,
            issue: dict,
            target: dict,
            path: str,
            reviewer_feedback: str = "",
    ) -> dict:
        issue = {**issue, "reviewer_feedback": reviewer_feedback.strip()}
        original = target["text"]
        passages = {}
        seen_chunks = set()
        missing = None
        citation_feedback = None

        for _ in range(2):
            # A citation correction can reuse the passages already retrieved.
            if citation_feedback is None:
                query = self._choose_search(issue, missing)

                for source in search_documents(query, limit=6):
                    chunk_id = source["chunk_id"]
                    if source["source_file"] == "team-brief.md" or chunk_id in seen_chunks:
                        continue

                    seen_chunks.add(chunk_id)

                    for paragraph in re.split(r"\n[ \t]*\n", source["content"]):
                        quote = paragraph.strip()
                        if not quote:
                            continue

                        passage_id = f"p{len(passages) + 1}"
                        passages[passage_id] = {
                            "passage_id": passage_id,
                            "source_id": chunk_id,
                            "source_file": source["source_file"],
                            "heading": source["heading"],
                            "quote": quote,
                        }

            if not passages:
                missing = "No operational guide passages were retrieved."
                continue

            draft = self._draft_edit(issue, original, passages, citation_feedback)
            missing = (draft.missing_information or "").strip() or None

            if missing:
                citation_feedback = None
                continue

            try:
                return self._build_proposal(draft, target, path, passages)
            except EvidenceError as error:
                citation_feedback = str(error)

        return {
            "status": "blocked",
            "reason": (
                    citation_feedback
                    or missing
                    or "The guides did not support the requested change."
            ),
        }

    def _build_proposal(self, draft, target, path, passages):
        original = target["text"]
        heading = (draft.heading or "").strip()

        if (
                not normalized_heading(heading)
                or len(heading) > 100
                or heading.startswith("#")
                or "\n" in heading
                or "\r" in heading
        ):
            raise ValueError("Invalid section heading")

        existing = {
            normalized_heading(line.strip().lstrip("#"))
            for line in original.splitlines()
            if line.lstrip().startswith("#")
        }
        if normalized_heading(heading) in existing:
            return {
                "status": "blocked",
                "reason": "The target section already exists",
            }

        if not 1 <= len(draft.bullets) <= 6:
            raise ValueError("A proposed section needs one to six bullets")

        lines = []
        citations = []

        for index, bullet in enumerate(draft.bullets, start=1):
            text = bullet.text.strip()
            if not text or "\n" in text or "\r" in text:
                raise ValueError(f"Bullet {index} must be one nonempty line")

            if not bullet.passage_ids:
                raise EvidenceError(f"Bullet {index} needs at least one passage ID")

            evidence = []
            for passage_id in dict.fromkeys(bullet.passage_ids):
                passage = passages.get(passage_id)

                if passage is None:
                    raise EvidenceError(
                        f"Bullet {index} cited an unavailable passage. "
                        "Select an ID from the supplied passages."
                    )

                evidence.append({
                    key: value
                    for key, value in passage.items()
                    if key != "passage_id"
                })

            lines.append(f"- {text}")
            citations.append({"bullet": text, "evidence": evidence})

        prefix = original + ("" if original.endswith("\n") else "\n")
        updated = prefix + f"\n## {heading}\n\n" + "\n".join(lines) + "\n"

        diff = "".join(unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
        ))

        return {
            "status": "fix_proposed",
            "path": path,
            "heading": heading,
            "original_sha": target["sha"],
            "updated_text": updated,
            "citations": citations,
            "diff": diff,
        }