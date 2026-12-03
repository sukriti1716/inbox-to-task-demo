import json

from pydantic import BaseModel

from agent_support import INPUT_RULE, model_name, require_completed
from document_search import search_documents
from model_client import get_openai_client


class ChecklistItem(BaseModel):
    text: str
    source_id: str


class TaskDraft(BaseModel):
    title: str
    description: str
    checklist: list[ChecklistItem]


class TaskAgent:
    def draft(self, summary: dict, feedback: str = "") -> dict:
        sections = search_documents(summary["action"])

        response = get_openai_client().responses.parse(
            model=model_name(),
            instructions=(
                f"{INPUT_RULE} Draft one GitHub issue for the requested action. "
                "Use reviewer_feedback, if provided, to improve the draft "
                "while preserving the scope of the original email. "
                "Add up to five useful checklist items, each citing a supplied "
                "chunk ID. Include a checklist item only if it directly helps "
                "complete the requested action. Use an empty checklist if the "
                "guides add nothing useful. Omit deadline text because Python "
                "attaches the email deadline separately."
            ),
            input=json.dumps({
                "action": summary["action"],
                "guides": sections,
                "reviewer_feedback": feedback,
            }),
            text_format=TaskDraft,
            max_output_tokens=1500,
            store=False,
        )

        draft = require_completed("task", response, response.output_parsed)
        title = draft.title.strip()
        description = draft.description.strip()
        sources = {section["chunk_id"] for section in sections}

        if not title or not description or len(draft.checklist) > 5:
            raise ValueError("Invalid issue draft")

        checklist = []
        for item in draft.checklist:
            text = item.text.strip()
            source_id = item.source_id.strip()

            if not text or source_id not in sources:
                continue

            checklist.append({
                "text": text,
                "source_id": source_id,
            })

        return {
            "title": title,
            "description": description,
            "checklist": checklist,
            "due_date": summary["due_date"],
            "deadline_message_id": summary["deadline_message_id"],
        }