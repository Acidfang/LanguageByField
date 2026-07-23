import json
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from whytranslate.cli import main as cli_main
from whytranslate.engine import Translator
from whytranslate.ledger import TranslationLedger
from whytranslate.models import (
    CausalContext,
    TranslationCandidate,
    TranslationRequest,
)


class FakeProvider:
    name = "fake-ai"

    def propose(self, request):
        return (
            TranslationCandidate(
                "Bonjour",
                request.context.was,
                request.context.is_now,
                request.context.can_be,
                request.context.intent,
                provider=self.name,
                evidence=(request.cid,),
            ),
        )


class TranslatorTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.path = Path(self.temporary.name) / "ledger.sqlite3"
        self.context = CausalContext(
            was="no greeting exchanged",
            is_now="a greeting has been offered",
            can_be=("listener responds", "conversation begins"),
            speaker="person-a",
            listener="person-b",
            intent="greet",
            surrounding_text="A person arrives.",
        )
        self.request = TranslationRequest("en", "fr", "Hello", self.context)

    def tearDown(self):
        self.temporary.cleanup()

    def test_unknown_without_exact_record_or_assistance(self):
        with TranslationLedger(self.path) as ledger:
            result = Translator(ledger).translate(self.request)
        self.assertEqual(result.status, "unknown")
        self.assertEqual(result.boundary, ("MISSING_TRANSLATION_DERIVATION",))

    def test_ai_output_remains_candidate(self):
        with TranslationLedger(self.path) as ledger:
            result = Translator(ledger, FakeProvider()).translate(self.request)
        self.assertEqual(result.status, "candidate")
        self.assertFalse(result.exact)
        self.assertEqual(result.boundary, ("UNVERIFIED_CAUSAL_EQUIVALENCE",))

    def test_exact_context_record_is_determined(self):
        candidate = FakeProvider().propose(self.request)[0]
        with TranslationLedger(self.path) as ledger:
            ledger.add(self.request, candidate)
            result = Translator(ledger).translate(self.request)
        self.assertEqual(result.status, "determined")
        self.assertTrue(result.exact)
        self.assertEqual(result.candidates[0].target_text, "Bonjour")

    def test_context_change_prevents_false_reuse(self):
        candidate = FakeProvider().propose(self.request)[0]
        different = TranslationRequest(
            "en",
            "fr",
            "Hello",
            CausalContext(
                was="telephone connection established",
                is_now="speaker checks whether listener is present",
                intent="check connection",
            ),
        )
        with TranslationLedger(self.path) as ledger:
            ledger.add(self.request, candidate)
            result = Translator(ledger).translate(different)
        self.assertEqual(result.status, "unknown")

    def test_private_records_never_enter_public_export(self):
        candidate = FakeProvider().propose(self.request)[0]
        with TranslationLedger(self.path) as ledger:
            ledger.add(self.request, candidate, privacy="private")
            self.assertEqual(list(ledger.export_public()), [])
            ledger.add(
                TranslationRequest("en", "es", "Hello", self.context),
                TranslationCandidate(
                    "Hola",
                    self.context.was,
                    self.context.is_now,
                    self.context.can_be,
                    self.context.intent,
                ),
                privacy="public",
            )
            records = list(ledger.export_public())
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["candidate"]["target_text"], "Hola")

    def test_content_identity_is_deterministic(self):
        clone = TranslationRequest("en", "fr", "Hello", self.context)
        self.assertEqual(self.request.cid, clone.cid)

    def test_cli_add_translate_and_public_export(self):
        public_path = Path(self.temporary.name) / "public.json"
        common = [
            "--from", "en",
            "--to", "fr",
            "--text", "Hello",
            "--was", "no greeting exchanged",
            "--is", "a greeting has been offered",
            "--can-be", "listener responds",
            "--speaker", "person-a",
            "--listener", "person-b",
            "--intent", "greet",
        ]
        output = StringIO()
        with redirect_stdout(output):
            add_code = cli_main(
                ["--ledger", str(self.path), "add"]
                + common
                + ["--translation", "Bonjour", "--privacy", "public"]
            )
            translate_code = cli_main(
                ["--ledger", str(self.path), "translate"] + common
            )
            export_code = cli_main(
                [
                    "--ledger",
                    str(self.path),
                    "export-public",
                    "--output",
                    str(public_path),
                ]
            )
        self.assertEqual((add_code, translate_code, export_code), (0, 0, 0))
        exported = json.loads(public_path.read_text(encoding="utf-8"))
        self.assertEqual(exported[0]["candidate"]["target_text"], "Bonjour")


if __name__ == "__main__":
    unittest.main()
