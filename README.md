# Inbox to Task

Inbox to Task turns a Gmail request into a sourced GitHub issue and, for supported documentation work, a draft pull request. A reviewer approves each GitHub write. The demo uses a synthetic invoice API and its engineering guides.

## Problem

Work requests often arrive by email, while the information needed to act on them lives in separate project guides. Turning a request into a useful issue and a reviewable change means reading the thread, finding the team's rules, and carrying those details into GitHub. Inbox to Task connects those steps and shows the evidence behind the proposed work.

## What it does

1. Select a Gmail conversation in the guided terminal.
2. Extract the action and any explicit deadline. Review whether the request is clear and in scope.
3. Retrieve relevant project-guide excerpts and create a GitHub issue draft with a sourced checklist.
4. Approve, request a revision, or pause. Approval publishes the issue.
5. For supported documentation requests, retrieve supporting evidence and show a proposed Markdown diff. A second approval opens a draft PR.
6. If evidence is missing, show the blocker. In the clarification-enabled build, an ambiguous request pauses for a terminal answer and is reassessed in the same run.

The demo resolver appends a Markdown section to a configured target such as `docs/release-notes.md`. Application-code changes, deployment, and execution of QA tests are outside its current implementation. The demo guides describe synthetic configuration and expected checks.

## Architecture

```mermaid
flowchart TD
    G["Gmail search and thread retrieval"] --> T["Thread Agent extracts the request"]
    T --> S["Supervisor checks scope and clarity"]
    S -->|Clarify| C["Reviewer answers in terminal"]
    C --> T
    S -->|Ready| A["Task Agent drafts the issue"]
    A --> I["Issue approval"]
    I -->|Approve| GI["GitHub creates the issue"]
    GI --> R["Resolution Agent drafts a Markdown diff"]
    R --> F["Fix approval"]
    F -->|Approve| PR["GitHub opens a draft PR"]
    I -->|Revise| A
    F -->|Revise| R
    D["Local Markdown guides"] --> E["Split and embed"]
    E --> P["PostgreSQL document index with pgvector"]
    P --> H["Hybrid keyword and vector search"]
    H --> A
    H --> R
    I -.-> K["PostgreSQL workflow checkpoints"]
    F -.-> K
    C -.-> K
```

| Component | Choice and purpose |
|---|---|
| Workflow | LangGraph routes requests and pauses at review steps. PostgreSQL checkpoints let a run resume by ID. |
| Agents | Thread Agent extracts the request. Supervisor Agent routes it. Task Agent drafts the issue. Resolution Agent proposes the document change. |
| Retrieval | Local Markdown guides are split into chunks, embedded with OpenAI, and indexed in PostgreSQL. Hybrid retrieval ranks keyword and semantic matches for source attribution. |
| Integrations | Gmail OAuth uses read-only access. GitHub writes issues and draft PRs after human approval. |
| Interface | `guided_inbox.py` presents Gmail selection, feedback prompts, and the proposed diff. `review_cli.py` also supports scripted use. |

## Repository layout

| Path | Purpose |
|---|---|
| `guided_inbox.py`, `review_cli.py` | Guided and command-based entry points |
| `workflow.py`, `clarification.py` | Graph routing, review pauses, and configurable clarification flow |
| `*_agent.py` | Request extraction, supervision, issue drafting, and resolution |
| `document_search.py`, `docs/` | Indexing and retrieval over project knowledge |
| `gmail_client.py`, `github_client.py` | Gmail and GitHub integrations |
| `schema.sql`, `compose.yaml` | Database schema and local PostgreSQL service |

## Local setup

### Prerequisites

Python 3.12, Docker with Compose, an OpenAI API key, a Gmail test account, and a private GitHub target repository with Issues enabled. The source repo runs the assistant. The target repo receives the issue and draft PR.

### 1. Install dependencies and configure the app

From the source repository root:

```bash
python3.12 -m venv .venv312
./.venv312/bin/python -m pip install -r requirements.txt
cp -n .env.example .env
```

Populate `.env` with your own credentials:

```dotenv
DATABASE_URL=postgresql://inbox:local_dev@127.0.0.1:5434/inbox_to_task
OPENAI_API_KEY=
OPENAI_MODEL=gpt-4.1-mini
OPENAI_EMBEDDING_MODEL=text-embedding-3-small
GITHUB_OWNER=
GITHUB_REPO=
GITHUB_TOKEN=
TARGET_PATH=docs/release-notes.md
```

Use a fine-grained GitHub token scoped to the target repo with **Issues**, **Contents**, and **Pull requests** set to read and write. Ensure `docs/release-notes.md` exists on that repo's default branch. Keep `.env`, `gmail-client.json`, `gmail-token.json`, and any saved token copies out of Git.

### 2. Start PostgreSQL and index the guides

Start Docker, then run:

```bash
docker compose -p inbox-to-task up -d --wait postgres
docker compose -p inbox-to-task exec -T postgres psql -U inbox -d inbox_to_task -v ON_ERROR_STOP=1 < schema.sql
./.venv312/bin/python review_cli.py setup
./.venv312/bin/python document_search.py ingest
```

Indexing reads the local `docs/` corpus. Run ingestion again after adding or changing guides. The GitHub release-notes file is the proposed write target. To check retrieval:

```bash
./.venv312/bin/python document_search.py search "invoice retry limit idempotency duplicate prevention"
```

Look for `invoice-api-retry-policy.md` and `testing-guide.md` when using the demo guides.

### 3. Authorize Gmail

Enable Gmail API in your Google Cloud project. Configure the OAuth consent screen, add your Gmail account as a test user if the app is in External testing, and create a **Desktop app** OAuth client. Download its JSON, rename it `gmail-client.json`, and place it in the source repository root.

```bash
./.venv312/bin/python gmail_client.py
```

Sign in with the account that will receive the demo email. On the older launcher that expects a subcommand, run `./.venv312/bin/python gmail_client.py authorize`. The app stores local authorization in `gmail-token.json`.

## Run the demo

Send a plain-text email to the authorized Gmail account.

**Subject:** `InboxForgeDemo Retry Readiness`

> Please create a GitHub issue for our Invoice API team to add a short retry-readiness section to the release notes before rollout. QA needs to understand the retry policy and what to verify.

```bash
./.venv312/bin/python guided_inbox.py
```

1. Search for `subject:"InboxForgeDemo Retry Readiness"` and select the numbered conversation.
2. Review the sourced issue checklist. Type `approve` to create the issue, `reject` to enter feedback, or `quit` to pause.
3. Review the proposed Markdown diff and its sources. Type `approve` again to open a draft PR.
4. Open the printed GitHub PR URL and check **Files changed**. The workflow produces a draft PR for review.

Paste the saved Run ID at the opening prompt to continue a paused run. Use `--verbose` if you need the underlying CLI output. A run that has already ended in a blocker needs a new run or a separate reprocessing path.

## Troubleshooting

| Symptom | Check |
|---|---|
| PostgreSQL connection refused | Start Docker, run `docker compose -p inbox-to-task ps`, and check the port in `DATABASE_URL`. |
| No matching Gmail thread | Check the subject and which account you authorized. |
| Resolver reports missing evidence | Run a targeted document search. Verify the source contains the required facts, then re-index it if updated. |
| GitHub permission error | Verify the token's selected repository and permissions and check that the target file exists on the default branch. |

## Demo video

