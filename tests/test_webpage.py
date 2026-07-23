import unittest
from unittest.mock import patch

from whytranslate.webpage import (
    PageTranslation,
    WebPageError,
    parse_page,
    translate_webpage,
    validate_public_url,
)


class FakePageProvider:
    name = "fake-page-ai"

    def __init__(self):
        self.seen = ()

    def translate_page(
        self,
        *,
        source_url,
        source_language,
        target_language,
        blocks,
    ):
        self.seen = blocks
        return tuple(
            PageTranslation(block.identity, f"[FR]{block.source_text}")
            for block in blocks
        )


class WebPageTests(unittest.TestCase):
    def test_local_and_file_urls_are_rejected(self):
        with self.assertRaises(WebPageError):
            validate_public_url("http://127.0.0.1/private")
        with self.assertRaises(WebPageError):
            validate_public_url("file:///etc/passwd")

    def test_parser_preserves_structure_and_nonvisible_code(self):
        source = (
            "<!doctype html><html><head><title>Hello</title>"
            '<script>window.message = "Hello";</script></head>'
            "<body><p>Hello <strong>world</strong>.</p></body></html>"
        )
        page = parse_page(source)
        translations = tuple(
            PageTranslation(block.identity, f"X:{block.source_text}")
            for block in page.blocks
        )
        rebuilt, unresolved = page.reconstruct(translations)
        self.assertIn("<title>X:Hello</title>", rebuilt)
        self.assertIn("<p>X:Hello <strong>X:world</strong>.</p>", rebuilt)
        self.assertIn('window.message = "Hello";', rebuilt)
        self.assertEqual(unresolved, ())

    def test_whole_page_is_sent_in_one_provider_call(self):
        source = "<html><body><h1>Heading</h1><p>First.</p><p>Second.</p></body></html>"
        provider = FakePageProvider()
        with patch(
            "whytranslate.webpage.fetch_public_html",
            return_value=("https://example.com/page", source),
        ):
            rebuilt, result = translate_webpage(
                "https://example.com/page",
                source_language="en",
                target_language="fr",
                provider=provider,
            )
        self.assertEqual(
            tuple(block.source_text for block in provider.seen),
            ("Heading", "First.", "Second."),
        )
        self.assertIn("[FR]Heading", rebuilt)
        self.assertEqual(result.translated_blocks, 3)
        self.assertEqual(result.total_blocks, 3)
        self.assertEqual(result.status, "candidate")

    def test_missing_translation_is_retained_and_reported(self):
        page = parse_page("<p>First</p><p>Second</p>")
        rebuilt, unresolved = page.reconstruct((PageTranslation(0, "Premier"),))
        self.assertEqual(rebuilt, "<p>Premier</p><p>Second</p>")
        self.assertEqual(unresolved, ("block:1:missing",))

    def test_duplicate_or_unknown_block_ids_are_rejected(self):
        page = parse_page("<p>One</p>")
        with self.assertRaises(WebPageError):
            page.reconstruct(
                (PageTranslation(0, "Un"), PageTranslation(0, "Encore"))
            )
        with self.assertRaises(WebPageError):
            page.reconstruct((PageTranslation(99, "Unknown"),))


if __name__ == "__main__":
    unittest.main()
