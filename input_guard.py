import re

EMAIL = re.compile(
    r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",
    re.IGNORECASE,
)
SECRET = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|github_pat_[A-Za-z0-9_]{16,}|"
    r"gh[pousr]_[A-Za-z0-9]{16,})\b"
)
MESSAGE_ID = re.compile(r"[A-Za-z0-9_.-]{1,128}")


def redact(text: str) -> str:
    text = SECRET.sub("[token redacted]", text)
    return EMAIL.sub("[email redacted]", text)


def clean_thread(thread: dict) -> dict:
    if not isinstance(thread, dict) or not isinstance(thread.get("subject"), str):
        raise ValueError("A thread needs a subject")

    messages = thread.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("A thread needs at least one message")

    seen_ids = set()
    sender_aliases = {}
    cleaned = []

    for message in messages:
        if not isinstance(message, dict):
            raise ValueError("Each message must be an object")

        message_id = message.get("id")
        body = message.get("body")

        if not isinstance(message_id, str) or not MESSAGE_ID.fullmatch(message_id):
            raise ValueError("Each message needs a valid ID")
        if message_id in seen_ids:
            raise ValueError("Message IDs must be unique")
        if not isinstance(body, str) or not body.strip():
            raise ValueError("Each message needs text")

        seen_ids.add(message_id)
        item = {"id": message_id, "body": redact(body)}

        sender = message.get("sender")
        if isinstance(sender, str) and sender.strip():
            address = EMAIL.search(sender)
            sender_key = address.group().casefold() if address else sender.strip().casefold()
            alias = sender_aliases.setdefault(
                sender_key, f"sender_{len(sender_aliases) + 1}"
            )
            item["sender"] = alias

        sent_at = message.get("sent_at")
        if isinstance(sent_at, str):
            item["sent_at"] = redact(sent_at)

        cleaned.append(item)

    return {"subject": redact(thread["subject"]), "messages": cleaned}