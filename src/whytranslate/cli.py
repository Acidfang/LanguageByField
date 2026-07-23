from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import Translator
from .ledger import TranslationLedger
from .models import CausalContext, TranslationCandidate, TranslationRequest
from .openai_provider import OpenAIProvider
from .webpage import translate_webpage


def _context(args: argparse.Namespace) -> CausalContext:
    return CausalContext(
        was=args.was,
        is_now=args.is_now,
        can_be=tuple(args.can_be),
        speaker=args.speaker,
        listener=args.listener,
        intent=args.intent,
        domain=args.domain,
        surrounding_text=args.surrounding,
    )


def _request(args: argparse.Namespace) -> TranslationRequest:
    return TranslationRequest(
        args.source_language,
        args.target_language,
        args.text,
        _context(args),
    )


def _add_context_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--was", required=True, help="State before the expression")
    parser.add_argument("--is", dest="is_now", required=True, help="State established now")
    parser.add_argument(
        "--can-be",
        action="append",
        default=[],
        help="A presently allowed continuation; repeat as needed",
    )
    parser.add_argument("--speaker", default="unknown")
    parser.add_argument("--listener", default="unknown")
    parser.add_argument("--intent", default="unknown")
    parser.add_argument("--domain", default="general")
    parser.add_argument("--surrounding", default="")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="whytranslate",
        description="Different language, same WHY.",
    )
    parser.add_argument(
        "--ledger",
        type=Path,
        default=Path(".whytranslate") / "ledger.sqlite3",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    translate = commands.add_parser("translate")
    translate.add_argument("--from", dest="source_language", required=True)
    translate.add_argument("--to", dest="target_language", required=True)
    translate.add_argument("--text", required=True)
    translate.add_argument(
        "--ai",
        action="store_true",
        help="Explicitly send this request and context to the configured AI provider",
    )
    translate.add_argument("--model", default=None)
    _add_context_arguments(translate)

    add = commands.add_parser("add", help="Add a given translation to the local ledger")
    add.add_argument("--from", dest="source_language", required=True)
    add.add_argument("--to", dest="target_language", required=True)
    add.add_argument("--text", required=True)
    add.add_argument("--translation", required=True)
    add.add_argument("--privacy", choices=("private", "public"), default="private")
    _add_context_arguments(add)

    export = commands.add_parser("export-public")
    export.add_argument("--output", type=Path, required=True)

    webpage = commands.add_parser("web", help="Translate a public webpage as one document")
    webpage.add_argument("--url", required=True)
    webpage.add_argument("--from", dest="source_language", default="auto")
    webpage.add_argument("--to", dest="target_language", required=True)
    webpage.add_argument("--output", type=Path, required=True)
    webpage.add_argument("--report", type=Path, default=None)
    webpage.add_argument("--model", default=None)
    webpage.add_argument(
        "--ai",
        action="store_true",
        required=True,
        help="Explicit consent to send the public page text to the AI provider",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "web":
        provider = OpenAIProvider(model=args.model)
        translated_html, result = translate_webpage(
            args.url,
            source_language=args.source_language,
            target_language=args.target_language,
            provider=provider,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(translated_html, encoding="utf-8")
        report_path = args.report or args.output.with_suffix(args.output.suffix + ".why.json")
        report_path.write_text(
            json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return 0 if result.status != "unknown" else 2

    with TranslationLedger(args.ledger) as ledger:
        if args.command == "translate":
            provider = OpenAIProvider(model=args.model) if args.ai else None
            result = Translator(ledger, provider).translate(_request(args))
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
            return 0 if result.status != "unknown" else 2

        if args.command == "add":
            request = _request(args)
            candidate = TranslationCandidate(
                target_text=args.translation,
                reconstructed_was=request.context.was,
                reconstructed_is=request.context.is_now,
                reconstructed_can_be=request.context.can_be,
                reconstructed_intent=request.context.intent,
                provider="given",
                evidence=(request.cid,),
            )
            identity = ledger.add(
                request,
                candidate,
                provenance="given",
                privacy=args.privacy,
            )
            print(json.dumps({"status": "stored", "candidate_id": identity}, indent=2))
            return 0

        if args.command == "export-public":
            records = list(ledger.export_public())
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(
                json.dumps(records, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            print(json.dumps({"status": "exported", "records": len(records)}, indent=2))
            return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
