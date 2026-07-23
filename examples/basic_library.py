from pathlib import Path

from whytranslate import (
    CausalContext,
    TranslationCandidate,
    TranslationLedger,
    TranslationRequest,
    Translator,
)


ledger_path = Path(__file__).with_name("example.sqlite3")
context = CausalContext(
    was="no greeting exchanged",
    is_now="a greeting has been offered",
    can_be=("listener responds", "conversation begins"),
    speaker="person-a",
    listener="person-b",
    intent="greet",
)
request = TranslationRequest("en", "fr", "Hello", context)
candidate = TranslationCandidate(
    target_text="Bonjour",
    reconstructed_was=context.was,
    reconstructed_is=context.is_now,
    reconstructed_can_be=context.can_be,
    reconstructed_intent=context.intent,
    provider="given",
    evidence=(request.cid,),
)

with TranslationLedger(ledger_path) as ledger:
    ledger.add(request, candidate)
    print(Translator(ledger).translate(request).to_dict())
