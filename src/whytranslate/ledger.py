from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .models import (
    CausalContext,
    TranslationCandidate,
    TranslationRequest,
    canonical_json,
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS translations (
    candidate_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    source_language TEXT NOT NULL,
    target_language TEXT NOT NULL,
    source_text BLOB NOT NULL,
    context_id TEXT NOT NULL,
    context_json BLOB NOT NULL,
    candidate_json BLOB NOT NULL,
    provenance TEXT NOT NULL CHECK (provenance IN ('given', 'derived')),
    privacy TEXT NOT NULL CHECK (privacy IN ('private', 'public'))
);
CREATE INDEX IF NOT EXISTS translations_lookup
ON translations(request_id, provenance);
"""


class TranslationLedger:
    """Local, content-addressed translation memory. Private by default."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.executescript(SCHEMA)

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "TranslationLedger":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def add(
        self,
        request: TranslationRequest,
        candidate: TranslationCandidate,
        *,
        provenance: str = "given",
        privacy: str = "private",
    ) -> str:
        if provenance not in {"given", "derived"}:
            raise ValueError("provenance must be given or derived")
        if privacy not in {"private", "public"}:
            raise ValueError("privacy must be private or public")
        self.connection.execute(
            """
            INSERT OR IGNORE INTO translations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                candidate.cid,
                request.cid,
                request.source_language,
                request.target_language,
                request.source_text.encode("utf-8"),
                request.context.cid,
                canonical_json(request.context.__dict__),
                canonical_json(candidate.__dict__),
                provenance,
                privacy,
            ),
        )
        self.connection.commit()
        return candidate.cid

    def exact(self, request: TranslationRequest) -> tuple[TranslationCandidate, ...]:
        rows = self.connection.execute(
            """
            SELECT candidate_json FROM translations
            WHERE request_id = ? AND provenance IN ('given', 'derived')
            ORDER BY candidate_id
            """,
            (request.cid,),
        ).fetchall()
        candidates = []
        for (payload,) in rows:
            data = json.loads(payload)
            for field in ("reconstructed_can_be", "unresolved", "evidence"):
                data[field] = tuple(data.get(field, ()))
            candidates.append(TranslationCandidate(**data))
        return tuple(candidates)

    def export_public(self) -> Iterable[dict[str, object]]:
        rows = self.connection.execute(
            """
            SELECT request_id, context_json, candidate_json, provenance
            FROM translations WHERE privacy = 'public' ORDER BY candidate_id
            """
        )
        for request_id, context, candidate, provenance in rows:
            yield {
                "request_id": request_id,
                "context": json.loads(context),
                "candidate": json.loads(candidate),
                "provenance": provenance,
            }
