# Contributing

Contributions must preserve the core invariant:

> Different language, same WHY.

A model-generated translation is a candidate, never an established record.
Changes must not:

- promote similarity or fluency to truth;
- reuse a translation across different causal contexts silently;
- transmit private ledger records;
- replace no match with a nearest match;
- discard ambiguity.

Run:

```bash
python -m unittest discover -s tests -v
```

Include tests for changed truth, privacy, identity, or provider behaviour.
