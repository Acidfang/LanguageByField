from __future__ import annotations

from typing import Protocol

from .ledger import TranslationLedger
from .models import TranslationCandidate, TranslationRequest, TranslationResult


class CandidateProvider(Protocol):
    name: str

    def propose(self, request: TranslationRequest) -> tuple[TranslationCandidate, ...]:
        ...


class Translator:
    """Ledger first. AI candidates never become truths by themselves."""

    def __init__(
        self,
        ledger: TranslationLedger,
        provider: CandidateProvider | None = None,
    ):
        self.ledger = ledger
        self.provider = provider

    def translate(self, request: TranslationRequest) -> TranslationResult:
        exact = self.ledger.exact(request)
        if exact:
            return TranslationResult(
                status="determined",
                request_id=request.cid,
                candidates=exact,
                why=(
                    "exact source bytes and causal context matched",
                    "stored given/derived translation reconstructed the same address",
                ),
                exact=True,
            )

        if self.provider is None:
            return TranslationResult(
                status="unknown",
                request_id=request.cid,
                candidates=(),
                why=("no exact causally addressed translation exists in the ledger",),
                boundary=("MISSING_TRANSLATION_DERIVATION",),
            )

        candidates = self.provider.propose(request)
        if not candidates:
            return TranslationResult(
                status="unknown",
                request_id=request.cid,
                candidates=(),
                why=("the assistant produced no usable candidate",),
                boundary=("MISSING_TRANSLATION_DERIVATION",),
            )
        return TranslationResult(
            status="candidate",
            request_id=request.cid,
            candidates=candidates,
            why=(
                f"{self.provider.name} proposed target-language reconstructions",
                "proposals are isolated from the truth ledger until verified",
            ),
            boundary=("UNVERIFIED_CAUSAL_EQUIVALENCE",),
        )
