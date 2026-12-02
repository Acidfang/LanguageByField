# WHY Translate

**Different language, same WHY.**

WHY Translate is a local-first universal translation foundation. It treats
translation as causal reconstruction rather than word replacement.

For every expression it retains:

```text
WAS — what was true before the expression
IS — what the expression establishes now
CAN BE — what continuations the present expression allows
```

Speaker, listener, intent, domain, and surrounding text are part of the address.
The same words in a different address are not silently treated as the same
meaning.

## Status

This is an alpha foundation, not a claim of solved universal translation.

Implemented:

- content-addressed translation requests and candidates;
- exact source-and-context translation memory;
- local SQLite ledger with private-by-default records;
- public-only export;
- explicit ambiguity through multiple candidates;
- `unknown` when no exact derivation exists;
- optional AI-assisted candidate generation;
- CLI and dependency-free Python library.

Not yet implemented:

- independent mechanical proof that two natural-language expressions have the
  same causal effect;
- automatic acquisition of speaker intent;
- audio, image, gesture, and signed-language adapters;
- community ledger synchronization and signatures.

## Truth boundary

The statuses are deliberate:

- `determined` — an exact request identity matched a stored given or derived
  translation.
- `candidate` — AI proposed one or more reconstructions; causal equivalence is
  not yet verified.
- `unknown` — no admissible translation derivation exists.

Fluency, popularity, similarity, and model confidence never change these
statuses.

## Install

Python 3.11 or newer:

```bash
python -m venv .venv
python -m pip install -e .
```

No runtime dependency is required.

## Add an exact translation

```bash
whytranslate add \
  --from en \
  --to fr \
  --text "Hello" \
  --translation "Bonjour" \
  --was "no greeting exchanged" \
  --is "a greeting has been offered" \
  --can-be "listener responds" \
  --can-be "conversation begins" \
  --speaker "person-a" \
  --listener "person-b" \
  --intent "greet"
```

Records are private unless `--privacy public` is supplied.

## Translate from the local ledger

Use the same causal address:

```bash
whytranslate translate \
  --from en \
  --to fr \
  --text "Hello" \
  --was "no greeting exchanged" \
  --is "a greeting has been offered" \
  --can-be "listener responds" \
  --can-be "conversation begins" \
  --speaker "person-a" \
  --listener "person-b" \
  --intent "greet"
```

Changing the intent to `check telephone connection` creates a different request
identity. The greeting translation will not be reused automatically.

## Optional AI assistance

AI use is explicit:

```bash
set OPENAI_API_KEY=your_key_here
whytranslate translate ... --ai
```

PowerShell:

```powershell
$env:OPENAI_API_KEY = "your_key_here"
whytranslate translate ... --ai
```

The provider uses the OpenAI
[Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
with a strict JSON schema. The default model can be changed with
`OPENAI_MODEL` or `--model`.

AI receives the source text and supplied context only after `--ai`. Its result
is not written to the ledger automatically.

## Translate a webpage as one document

```bash
whytranslate web \
  --url "https://example.com/article" \
  --from en \
  --to fr \
  --output translated-article.html \
  --ai
```

The translator:

1. accepts only public HTTP/HTTPS destinations;
2. rejects local, private-network, credential-bearing, and nonstandard-port
   URLs;
3. downloads at most 10 MiB of HTML;
4. extracts every visible text node in document order;
5. sends all blocks together so the provider sees the whole page;
6. reconstructs the HTML with translated nodes in their original positions;
7. leaves scripts and styles unchanged;
8. writes a sidecar `translated-article.html.why.json` report.

Missing or unresolved blocks remain visible in the source language and are
listed in the report. The source page is never modified.

## Public export

```bash
whytranslate export-public --output public-translations.json
```

Private records are excluded by the database query, not filtered afterward.

## Library example

```python
from whytranslate import (
    CausalContext,
    TranslationLedger,
    TranslationRequest,
    Translator,
)

context = CausalContext(
    was="no greeting exchanged",
    is_now="a greeting has been offered",
    can_be=("listener responds",),
    speaker="person-a",
    listener="person-b",
    intent="greet",
)
request = TranslationRequest("en", "fr", "Hello", context)

with TranslationLedger("translations.sqlite3") as ledger:
    result = Translator(ledger).translate(request)
    print(result.status)
```

## Architecture

```text
input bytes + causal context
          |
          v
 content-addressed request
          |
     exact lookup
       /      \
   found      absent
     |           |
determined   AI explicitly enabled?
                /       \
              no         yes
              |           |
           unknown     candidates
                          |
                 unverified boundary
```

The deterministic ledger is authoritative. Providers are replaceable proposal
engines.

## Development

```bash
python -m unittest discover -s tests -v
python -m compileall -q src tests
```

See [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md).

## Reconstruction-first public drafts

The DCA sister documents are published as complete-document reconstruction
examples rather than sentence-by-sentence substitution samples. Their retained
method is documented in
[Reconstruction-First Translation](docs/RECONSTRUCTION-FIRST-TRANSLATION.md).

The release carriers include the Te Reo Maori and Lao public drafts, their PDF
renders, and the verification records used to preserve source structure,
identity, evidence addresses, and recurring effect signatures.

The complete published DCA document set, every file byte-identical to its Zenodo
record, is indexed in [publications/dca](publications/dca/README.md). All
versions: https://doi.org/10.5281/zenodo.21865660

## License

MIT
