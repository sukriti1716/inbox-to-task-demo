import argparse
import hashlib
import json
import logging
import os
import re
from collections import defaultdict
from pathlib import Path
from time import monotonic

from db import ROOT, connect
from model_client import get_openai_client

log = logging.getLogger(__name__)
DIMENSIONS = 1536


def embedding_model() -> str:
    return os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


def split_document(path: Path):
    text = path.read_text(encoding="utf-8")
    parts = re.split(r"^##[ \t]+(.+)$", text, flags=re.MULTILINE)

    for number, (heading, body) in enumerate(
            zip(parts[1::2], parts[2::2]), start=1
    ):
        body = body.strip()

        for offset in range(0, len(body), 1500):
            content = body[offset:offset + 1700].strip()
            if content:
                identity = f"{path.name}:{number}:{offset}:{heading}:{content}"
                digest = hashlib.sha256(identity.encode()).hexdigest()[:16]
                yield (f"{path.name}#{digest}", path.name, heading.strip(), content)

            if offset + 1700 >= len(body):
                break


def embed(texts: list[str], model: str) -> list[list[float]]:
    response = get_openai_client().embeddings.create(
        model=model,
        input=texts,
        dimensions=DIMENSIONS,
    )
    log.info("embedding model=%s tokens=%s", model, response.usage.total_tokens)

    ordered = sorted(response.data, key=lambda item: item.index)
    if [item.index for item in ordered] != list(range(len(texts))):
        raise ValueError("Expected one embedding per input")

    return [item.embedding for item in ordered]


def ingest() -> int:
    chunks = [
        chunk
        for path in sorted((ROOT / "docs").glob("*.md"))
        for chunk in split_document(path)
    ]
    if not chunks:
        raise ValueError("Add Markdown guides with ## headings to docs/")

    model = embedding_model()
    rows = []

    for offset in range(0, len(chunks), 32):
        batch = chunks[offset:offset + 32]
        vectors = embed([f"{heading}\n{text}" for _, _, heading, text in batch], model)
        rows.extend(
            (*chunk, model, json.dumps(vector))
            for chunk, vector in zip(batch, vectors, strict=True)
        )

    with connect() as db, db.cursor() as cursor:
        db.execute("LOCK TABLE knowledge_chunks IN SHARE ROW EXCLUSIVE MODE")
        db.execute("DELETE FROM knowledge_chunks")
        cursor.executemany(
            """
            INSERT INTO knowledge_chunks
                (chunk_id, source_file, heading, content, embedding_model, embedding)
            VALUES (%s, %s, %s, %s, %s, %s::vector)
            """,
            rows,
        )

    return len(rows)


def search_documents(query: str, mode: str = "hybrid", limit: int = 4) -> list[dict]:
    query = query.strip()
    if not query or mode not in {"keyword", "vector", "hybrid"} or not 1 <= limit <= 10:
        raise ValueError("Provide a query, a valid mode, and a limit of 1–10")

    started = monotonic()
    model = embedding_model()
    vector = embed([query], model)[0] if mode != "keyword" else None
    rankings = []

    with connect() as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

        if mode != "vector":
            rankings.append(db.execute(
                """
                WITH words AS (
                    SELECT unnest(tsvector_to_array(to_tsvector('english', %s))) AS word
                ), terms AS (
                    SELECT to_tsquery(
                        'simple', string_agg(quote_literal(word), ' | ')
                    ) AS query
                    FROM words
                )
                SELECT chunk_id, source_file, heading, content
                FROM knowledge_chunks CROSS JOIN terms
                WHERE embedding_model = %s AND search_text @@ terms.query
                ORDER BY ts_rank_cd(search_text, terms.query) DESC, chunk_id
                LIMIT 10
                """,
                (query, model),
            ).fetchall())

        if vector is not None:
            rankings.append(db.execute(
                """
                SELECT chunk_id, source_file, heading, content
                FROM knowledge_chunks
                WHERE embedding_model = %s
                ORDER BY embedding <=> %s::vector, chunk_id
                LIMIT 10
                """,
                (model, json.dumps(vector)),
            ).fetchall())

    chunks = {}
    scores = defaultdict(float)

    for ranking in rankings:
        for position, chunk in enumerate(ranking, start=1):
            key = chunk["chunk_id"]
            chunks[key] = chunk
            scores[key] += 1 / (60 + position)

    ordered = sorted(chunks, key=lambda key: (-scores[key], key))
    results = [chunks[key] for key in ordered[:limit]]

    log.info(
        "retrieval mode=%s elapsed_ms=%.0f sources=%s",
        mode,
        (monotonic() - started) * 1000,
        [row["chunk_id"] for row in results],
        )
    return results


def main():
    logging.basicConfig(level=logging.INFO)

    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ingest")

    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument("--mode", choices=["keyword", "vector", "hybrid"], default="hybrid")

    args = parser.parse_args()
    if args.command == "ingest":
        print(f"Indexed {ingest()} chunks.")
    else:
        results = search_documents(args.query, mode=args.mode)
        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()