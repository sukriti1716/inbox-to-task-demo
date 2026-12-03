import base64
import logging
import os
import re
from pathlib import PurePosixPath
from urllib.parse import quote

import httpx

from db import connect

log = logging.getLogger(__name__)


class PublicationError(RuntimeError):
    pass


class GitHubClient:
    def __init__(self):
        owner = os.environ["GITHUB_OWNER"]
        repo = os.environ["GITHUB_REPO"]
        self.token = os.environ["GITHUB_TOKEN"]

        if not self.token or not all(
                re.fullmatch(r"[A-Za-z0-9_.-]+", part) and part not in {".", ".."}
                for part in (owner, repo)
        ):
            raise ValueError("Configure your GitHub owner, repository, and token")

        path = PurePosixPath(os.getenv("TARGET_PATH", "docs/release-notes.md"))
        if path.is_absolute() or ".." in path.parts or path.suffix != ".md":
            raise ValueError("TARGET_PATH must be a relative Markdown path")

        self.target_path = path.as_posix()
        self.repository = f"{owner}/{repo}"
        self.url = f"https://api.github.com/repos/{self.repository}"

    def request(self, method, endpoint="", *, payload=None, params=None):
        url = self.url + (f"/{endpoint}" if endpoint else "")
        attempts = 2 if method == "GET" else 1

        for attempt in range(attempts):
            try:
                response = httpx.request(
                    method,
                    url,
                    json=payload,
                    params=params,
                    timeout=20,
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Accept": "application/vnd.github+json",
                    },
                )
                log.info(
                    "github method=%s endpoint=%s status=%s",
                    method, endpoint, response.status_code,
                )

                if response.status_code in {502, 503, 504} and attempt + 1 < attempts:
                    continue

                response.raise_for_status()
                return response.json()

            except httpx.HTTPStatusError as exc:
                raise PublicationError(
                    f"GitHub {method} {endpoint}: HTTP {exc.response.status_code}"
                ) from exc

            except httpx.RequestError as exc:
                if attempt + 1 == attempts:
                    raise PublicationError(
                        f"Could not confirm GitHub {method} {endpoint}"
                    ) from exc

    def issue(self, number: int) -> dict:
        item = self.request("GET", f"issues/{number}")
        if "pull_request" in item:
            raise ValueError("Expected an issue number")

        return {"title": item["title"], "body": item.get("body") or ""}

    def file(self, ref=None) -> dict:
        item = self.request(
            "GET",
            f"contents/{quote(self.target_path, safe='/')}",
            params={"ref": ref} if ref else None,
        )

        if (
                not isinstance(item, dict)
                or item.get("type") != "file"
                or item.get("encoding") != "base64"
        ):
            raise ValueError("Expected a small Markdown file from GitHub")

        return {
            "text": base64.b64decode(item["content"]).decode("utf-8"),
            "sha": item["sha"],
        }

    def _publication(self, row, run_id, operation):
        if row["repository"] != self.repository:
            raise PublicationError("The configured GitHub repository changed")
        if not row["remote_url"]:
            raise PublicationError(
                f"Inspect the prior {operation} attempt for run {run_id} "
                f"in {self.repository}"
            )

        return {
            "number": row["remote_number"],
            "url": row["remote_url"],
            "repository": self.repository,
        }

    def _find_publication(self, db, run_id, operation):
        return db.execute(
            """
            SELECT repository, remote_number, remote_url
            FROM publications
            WHERE run_id = %s AND operation = %s
            """,
            (run_id, operation),
        ).fetchone()

    def _recorded(self, run_id, operation):
        with connect() as db:
            row = self._find_publication(db, run_id, operation)

        return self._publication(row, run_id, operation) if row else None

    def _reserve(self, run_id, operation):
        with connect() as db:
            claimed = db.execute(
                """
                INSERT INTO publications (run_id, operation, repository)
                VALUES (%s, %s, %s)
                ON CONFLICT DO NOTHING RETURNING run_id
                """,
                (run_id, operation, self.repository),
            ).fetchone()

            if claimed:
                return None

            row = self._find_publication(db, run_id, operation)

        return self._publication(row, run_id, operation)

    def _record(self, run_id, operation, remote):
        result = {
            "number": remote["number"],
            "url": remote["html_url"],
            "repository": self.repository,
        }
        with connect() as db:
            db.execute(
                """
                UPDATE publications
                SET remote_number = %s, remote_url = %s
                WHERE run_id = %s AND operation = %s
                """,
                (result["number"], result["url"], run_id, operation),
            )
        return result

    def create_issue(self, run_id, draft):
        lines = [draft["description"]]

        if draft["due_date"]:
            lines.extend([
                "",
                f"**Due:** {draft['due_date']}",
                f"Deadline message: `{draft['deadline_message_id']}`",
            ])

        if draft["checklist"]:
            lines.extend(["", "## Checklist", ""])
            lines.extend(
                f"- [ ] {item['text']} (source: `{item['source_id']}`)"
                for item in draft["checklist"]
            )

        lines.extend(["", f"<!-- inbox-to-task-run:{run_id} -->"])

        known = self._reserve(run_id, "issue")
        if known:
            return known

        remote = self.request(
            "POST", "issues",
            payload={"title": draft["title"], "body": "\n".join(lines)},
        )
        return self._record(run_id, "issue", remote)

    def open_draft_pr(self, run_id, issue, proposal):
        if (
                issue["repository"] != self.repository
                or proposal["path"] != self.target_path
        ):
            raise PublicationError("The repo or target changed after review")

        known = self._recorded(run_id, "pull_request")
        if known:
            return known

        base = self.request("GET")["default_branch"]
        base_ref = self.request("GET", f"git/ref/heads/{quote(base, safe='/')}")
        commit = base_ref["object"]["sha"]
        current = self.file(ref=commit)

        if current["sha"] != proposal["original_sha"]:
            raise PublicationError("The target file changed. Review a fresh proposal.")

        known = self._reserve(run_id, "pull_request")
        if known:
            return known

        branch = f"inbox-to-task/fix-{run_id}"
        number = issue["number"]
        title = f"Document {proposal['heading']} (#{number})"

        self.request("POST", "git/refs", payload={
            "ref": f"refs/heads/{branch}",
            "sha": commit,
        })

        self.request(
            "PUT",
            f"contents/{quote(self.target_path, safe='/')}",
            payload={
                "message": title,
                "branch": branch,
                "sha": current["sha"],
                "content": base64.b64encode(
                    proposal["updated_text"].encode("utf-8")
                ).decode("ascii"),
            },
        )

        sources = sorted({
            f"{item['source_file']} → {item['heading']} (`{item['source_id']}`)"
            for citation in proposal["citations"]
            for item in citation["evidence"]
        })
        source_list = "\n".join(f"- {source}" for source in sources)

        remote = self.request("POST", "pulls", payload={
            "title": title,
            "head": branch,
            "base": base,
            "draft": True,
            "body": f"Closes #{number}\n\n## Sources\n{source_list}",
        })
        return self._record(run_id, "pull_request", remote)