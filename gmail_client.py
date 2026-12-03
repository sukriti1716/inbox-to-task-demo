import base64
from datetime import datetime, timezone
from urllib.parse import quote

from google.auth.transport.requests import AuthorizedSession, Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from db import ROOT

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
CLIENT_FILE = ROOT / "gmail-client.json"
TOKEN_FILE = ROOT / "gmail-token.json"


def save_token(credentials):
    TOKEN_FILE.touch(mode=0o600, exist_ok=True)
    TOKEN_FILE.chmod(0o600)
    TOKEN_FILE.write_text(credentials.to_json(), encoding="utf-8")


def authorize():
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT_FILE), SCOPES)
    save_token(flow.run_local_server(port=0))


def read_plain(part):
    if part.get("mimeType") == "text/plain" and not part.get("filename"):
        data = part.get("body", {}).get("data", "")
        if data:
            padded = data + "=" * (-len(data) % 4)
            return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")

    return "\n".join(
        filter(None, (read_plain(child) for child in part.get("parts", [])))
    )


def get_thread(thread_id):
    credentials = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)

    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
        save_token(credentials)

    with AuthorizedSession(credentials) as session:
        response = session.get(
            "https://gmail.googleapis.com/gmail/v1/users/me/threads/"
            + quote(thread_id, safe=""),
            params={"format": "full"},
            timeout=20,
            )
        response.raise_for_status()
        thread = response.json()

    subject, messages = "", []

    for item in sorted(thread["messages"], key=lambda msg: int(msg["internalDate"])):
        payload = item["payload"]
        headers = {
            header["name"].lower(): header["value"]
            for header in payload.get("headers", [])
        }
        subject = subject or headers.get("subject", "")
        body = read_plain(payload)
        if not body.strip():
            raise ValueError("Choose a test thread with inline plain-text messages")

        messages.append({
            "id": item["id"],
            "sender": headers.get("from", ""),
            "sent_at": datetime.fromtimestamp(
                int(item["internalDate"]) / 1000, timezone.utc
            ).isoformat(),
            "body": body,
        })

    return {"subject": subject, "messages": messages}


if __name__ == "__main__":
    authorize()
    print("Test Gmail account authorized.")