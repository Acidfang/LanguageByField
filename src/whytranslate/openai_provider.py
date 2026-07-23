from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .models import TranslationCandidate, TranslationRequest
from .webpage import PageBlock, PageTranslation


SYSTEM_INSTRUCTIONS = """\
Generate translation candidates. Preserve the expression's causal address:
WAS, IS, CAN BE, speaker intent, domain, and surrounding context.
Do not add facts, soften certainty, or make implicit content explicit.
If a distinction cannot be preserved, list it in unresolved.
Return only the requested JSON structure. Your output is a candidate, not truth.
"""


class OpenAIProvider:
    name = "openai"

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        endpoint: str = "https://api.openai.com/v1/responses",
    ):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.model = model or os.environ.get("OPENAI_MODEL", "gpt-5.6-sol")
        self.endpoint = endpoint
        if not self.api_key:
            raise ValueError("OPENAI_API_KEY is required when --ai is used")

    def propose(self, request: TranslationRequest) -> tuple[TranslationCandidate, ...]:
        schema = {
            "type": "object",
            "properties": {
                "candidates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "target_text": {"type": "string"},
                            "reconstructed_was": {"type": "string"},
                            "reconstructed_is": {"type": "string"},
                            "reconstructed_can_be": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                            "reconstructed_intent": {"type": "string"},
                            "unresolved": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": [
                            "target_text",
                            "reconstructed_was",
                            "reconstructed_is",
                            "reconstructed_can_be",
                            "reconstructed_intent",
                            "unresolved",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["candidates"],
            "additionalProperties": False,
        }
        body = {
            "model": self.model,
            "instructions": SYSTEM_INSTRUCTIONS,
            "input": json.dumps(
                {
                    "source_language": request.source_language,
                    "target_language": request.target_language,
                    "source_text": request.source_text,
                    "context": request.context.__dict__,
                },
                ensure_ascii=False,
            ),
            "reasoning": {"effort": "low"},
            "text": {
                "verbosity": "low",
                "format": {
                    "type": "json_schema",
                    "name": "translation_candidates",
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        payload = self._request(body)
        text = payload.get("output_text") or self._output_text(payload)
        parsed = json.loads(text)
        return tuple(
            TranslationCandidate(
                target_text=item["target_text"],
                reconstructed_was=item["reconstructed_was"],
                reconstructed_is=item["reconstructed_is"],
                reconstructed_can_be=tuple(item["reconstructed_can_be"]),
                reconstructed_intent=item["reconstructed_intent"],
                unresolved=tuple(item["unresolved"]),
                provider=self.name,
                evidence=(request.cid,),
            )
            for item in parsed["candidates"]
        )

    def translate_page(
        self,
        *,
        source_url: str,
        source_language: str,
        target_language: str,
        blocks: tuple[PageBlock, ...],
    ) -> tuple[PageTranslation, ...]:
        schema = {
            "type": "object",
            "properties": {
                "translations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "target_text": {"type": "string"},
                            "unresolved": {
                                "type": "array",
                                "items": {"type": "string"},
                            },
                        },
                        "required": ["id", "target_text", "unresolved"],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["translations"],
            "additionalProperties": False,
        }
        body = {
            "model": self.model,
            "instructions": (
                SYSTEM_INSTRUCTIONS
                + "\nTranslate the page as one ordered document. Use every block's "
                "neighbors and the whole page to resolve meaning. Preserve each id "
                "exactly once. Do not translate markup."
            ),
            "input": json.dumps(
                {
                    "source_url": source_url,
                    "source_language": source_language,
                    "target_language": target_language,
                    "blocks": [
                        {"id": block.identity, "text": block.source_text}
                        for block in blocks
                    ],
                },
                ensure_ascii=False,
            ),
            "reasoning": {"effort": "low"},
            "text": {
                "verbosity": "low",
                "format": {
                    "type": "json_schema",
                    "name": "webpage_translations",
                    "strict": True,
                    "schema": schema,
                },
            },
        }
        payload = self._request(body)
        text = payload.get("output_text") or self._output_text(payload)
        parsed = json.loads(text)
        return tuple(
            PageTranslation(
                identity=item["id"],
                target_text=item["target_text"],
                unresolved=tuple(item["unresolved"]),
            )
            for item in parsed["translations"]
        )

    def _request(self, body: dict[str, object]) -> dict[str, object]:
        http_request = urllib.request.Request(
            self.endpoint,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(http_request, timeout=90) as response:
                payload = json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"OpenAI request failed ({error.code}): {detail}") from error
        return payload

    @staticmethod
    def _output_text(payload: dict[str, object]) -> str:
        for item in payload.get("output", []):
            if item.get("type") != "message":
                continue
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    return content["text"]
        raise RuntimeError("OpenAI response contained no output text")
