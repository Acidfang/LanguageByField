# Security and privacy

Translation text and context may be sensitive.

- The local ledger marks new records `private` by default.
- Public export includes only records explicitly marked `public`.
- No text is sent to an AI service unless the user supplies `--ai`.
- API keys are read from `OPENAI_API_KEY`; never commit them.
- AI responses remain unverified candidates and are not stored automatically.
- Webpage acquisition accepts public HTTP/HTTPS addresses only, rejects
  non-public resolved addresses and redirects, restricts ports, and limits
  response size.

Report vulnerabilities privately to the repository maintainer rather than
opening a public issue containing sensitive data.
