from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from typing import Protocol

from .models import content_id


MAX_PAGE_BYTES = 10 * 1024 * 1024
SKIP_TAGS = frozenset({"script", "style", "noscript"})


class WebPageError(ValueError):
    pass


def validate_public_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"}:
        raise WebPageError("webpage URL must use http or https")
    if not parsed.hostname or parsed.username or parsed.password:
        raise WebPageError("webpage URL must have a public host and no credentials")
    if parsed.port not in {None, 80, 443}:
        raise WebPageError("webpage URL must use the standard HTTP or HTTPS port")
    try:
        addresses = {
            item[4][0] for item in socket.getaddrinfo(parsed.hostname, parsed.port or 443)
        }
    except socket.gaierror as error:
        raise WebPageError(f"cannot resolve webpage host: {parsed.hostname}") from error
    for address in addresses:
        ip = ipaddress.ip_address(address)
        if not ip.is_global:
            raise WebPageError("webpage host resolves to a non-public address")
    return url


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        validate_public_url(newurl)
        return super().redirect_request(request, fp, code, msg, headers, newurl)


def fetch_public_html(url: str, *, max_bytes: int = MAX_PAGE_BYTES) -> tuple[str, str]:
    validate_public_url(url)
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "WHYTranslate/0.1 (+public webpage translation)"},
    )
    with opener.open(request, timeout=30) as response:
        final_url = validate_public_url(response.geturl())
        content_type = response.headers.get_content_type()
        if content_type not in {"text/html", "application/xhtml+xml"}:
            raise WebPageError(f"unsupported webpage content type: {content_type}")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > max_bytes:
            raise WebPageError("webpage exceeds the configured size limit")
        payload = response.read(max_bytes + 1)
        if len(payload) > max_bytes:
            raise WebPageError("webpage exceeds the configured size limit")
        charset = response.headers.get_content_charset() or "utf-8"
        return final_url, payload.decode(charset, errors="replace")


@dataclass(frozen=True)
class PageBlock:
    identity: int
    source_text: str
    before: str
    after: str


@dataclass(frozen=True)
class PageTranslation:
    identity: int
    target_text: str
    unresolved: tuple[str, ...] = ()


@dataclass(frozen=True)
class PageResult:
    status: str
    source_url: str
    source_language: str
    target_language: str
    page_id: str
    translated_blocks: int
    total_blocks: int
    unresolved: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


class PageProvider(Protocol):
    name: str

    def translate_page(
        self,
        *,
        source_url: str,
        source_language: str,
        target_language: str,
        blocks: tuple[PageBlock, ...],
    ) -> tuple[PageTranslation, ...]:
        ...


class ParsedPage(HTMLParser):
    """A semantic HTML token stream with replaceable visible text nodes."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tokens: list[tuple[str, str | int]] = []
        self.blocks: list[PageBlock] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        self.tokens.append(("raw", self.get_starttag_text()))
        if tag.lower() in SKIP_TAGS:
            self._skip_depth += 1

    def handle_startendtag(self, tag: str, attrs) -> None:
        self.tokens.append(("raw", self.get_starttag_text()))

    def handle_endtag(self, tag: str) -> None:
        self.tokens.append(("raw", f"</{tag}>"))
        if tag.lower() in SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            self.tokens.append(("raw", data))
            return
        if not data.strip() or not re.search(r"\w", data, re.UNICODE):
            self.tokens.append(("raw", html.escape(data, quote=False)))
            return
        identity = len(self.blocks)
        leading = data[: len(data) - len(data.lstrip())]
        trailing = data[len(data.rstrip()) :]
        self.blocks.append(PageBlock(identity, data.strip(), leading, trailing))
        self.tokens.append(("block", identity))

    def handle_comment(self, data: str) -> None:
        self.tokens.append(("raw", f"<!--{data}-->"))

    def handle_decl(self, decl: str) -> None:
        self.tokens.append(("raw", f"<!{decl}>"))

    def handle_pi(self, data: str) -> None:
        self.tokens.append(("raw", f"<?{data}>"))

    def unknown_decl(self, data: str) -> None:
        self.tokens.append(("raw", f"<![{data}]>"))

    @property
    def page_id(self) -> str:
        return content_id(
            b"WHYTRANSLATE/WEBPAGE/1\0",
            [asdict(block) for block in self.blocks],
        )

    def reconstruct(self, translations: tuple[PageTranslation, ...]) -> tuple[str, tuple[str, ...]]:
        mapping = {item.identity: item for item in translations}
        if len(mapping) != len(translations):
            raise WebPageError("provider returned duplicate block identities")
        unknown = set(mapping).difference(range(len(self.blocks)))
        if unknown:
            raise WebPageError(f"provider returned unknown block identities: {sorted(unknown)}")
        unresolved: list[str] = []
        output = []
        for kind, value in self.tokens:
            if kind == "raw":
                output.append(str(value))
                continue
            block = self.blocks[int(value)]
            translated = mapping.get(block.identity)
            if translated is None:
                output.append(block.before + html.escape(block.source_text, quote=False) + block.after)
                unresolved.append(f"block:{block.identity}:missing")
                continue
            output.append(
                block.before + html.escape(translated.target_text, quote=False) + block.after
            )
            unresolved.extend(
                f"block:{block.identity}:{reason}" for reason in translated.unresolved
            )
        return "".join(output), tuple(unresolved)


def parse_page(source: str) -> ParsedPage:
    page = ParsedPage()
    page.feed(source)
    page.close()
    return page


def translate_webpage(
    url: str,
    *,
    source_language: str,
    target_language: str,
    provider: PageProvider,
) -> tuple[str, PageResult]:
    final_url, source = fetch_public_html(url)
    page = parse_page(source)
    translations = provider.translate_page(
        source_url=final_url,
        source_language=source_language,
        target_language=target_language,
        blocks=tuple(page.blocks),
    )
    reconstructed, unresolved = page.reconstruct(translations)
    result = PageResult(
        status="candidate" if translations else "unknown",
        source_url=final_url,
        source_language=source_language,
        target_language=target_language,
        page_id=page.page_id,
        translated_blocks=len({item.identity for item in translations}),
        total_blocks=len(page.blocks),
        unresolved=unresolved,
    )
    return reconstructed, result
