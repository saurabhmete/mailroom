# Mailroom: working rules

Project idea and design: `docs/idea.md` (read it first). Learning backend engineering (Python/FastAPI) is the primary goal.

## How to work
- Explain the concept and trade-offs before implementing anything non-trivial.
- After every step, explain what was done and how it works: technically meaningful (mechanism, design choice, how it connects to the rest), plain language, not line by line and not a one-liner. Learning is the point of this project.
- Small steps. After each step stop so the author can read, run and understand the code.
- The author writes core logic (pipeline states, deadline rules, schema validation); Claude reviews. Claude writes boilerplate, tests and config.
- Every design decision gets a short entry in `docs/decisions.md` (context, options, choice, consequences).
- Write tests alongside the code, especially the deadline engine and schema validation.
- Never commit secrets, real letters or personal data. Only synthetic or redacted samples in the repo.
- Never send real letters to any service unless the author has explicitly said so for that run.
- Keep the README honest about limitations and accuracy.

## Environment
- Python venv at `.venv` (activate with `. .venv/bin/activate`). No uv installed.
- API keys never go in the repo, in chat or in commands typed with `!`. They live in `~/.config/mailroom/env` (outside the repo, mode 600),
  loaded per command with `set -a; . ~/.config/mailroom/env; set +a`. Variable names: `GEMINI_API_KEY`, later `ANTHROPIC_API_KEY`.
- The current Gemini key is a free-tier key: synthetic letters only (the provider config enforces this with `allows_real_letters=False`).
- This Pi's IPv6 route is broken: the Gemini adapter forces IPv4 (`force_ipv4=True`).
