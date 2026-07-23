from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from typing import Any


def canonical_json(value: Any) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def content_id(domain: bytes, value: Any) -> str:
    return "sha256:" + hashlib.sha256(domain + canonical_json(value)).hexdigest()


@dataclass(frozen=True)
class CausalContext:
    """The expression's WAS–IS–CAN BE address and participants."""

    was: str
    is_now: str
    can_be: tuple[str, ...] = ()
    speaker: str = "unknown"
    listener: str = "unknown"
    intent: str = "unknown"
    domain: str = "general"
    surrounding_text: str = ""

    @property
    def cid(self) -> str:
        return content_id(b"WHYTRANSLATE/CONTEXT/1\0", asdict(self))


@dataclass(frozen=True)
class TranslationRequest:
    source_language: str
    target_language: str
    source_text: str
    context: CausalContext

    def __post_init__(self) -> None:
        if not self.source_language or not self.target_language:
            raise ValueError("source and target languages are required")
        if not self.source_text:
            raise ValueError("source text is required")

    @property
    def cid(self) -> str:
        return content_id(
            b"WHYTRANSLATE/REQUEST/1\0",
            {
                "source_language": self.source_language,
                "target_language": self.target_language,
                "source_text": self.source_text,
                "context": self.context.cid,
            },
        )


@dataclass(frozen=True)
class TranslationCandidate:
    target_text: str
    reconstructed_was: str
    reconstructed_is: str
    reconstructed_can_be: tuple[str, ...]
    reconstructed_intent: str
    unresolved: tuple[str, ...] = ()
    provider: str = "local-ledger"
    evidence: tuple[str, ...] = ()

    @property
    def cid(self) -> str:
        return content_id(b"WHYTRANSLATE/CANDIDATE/1\0", asdict(self))


@dataclass(frozen=True)
class TranslationResult:
    status: str
    request_id: str
    candidates: tuple[TranslationCandidate, ...]
    why: tuple[str, ...]
    boundary: tuple[str, ...] = ()
    exact: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
