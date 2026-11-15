# Briefkasten: working rules

Project idea and design: `docs/idea.md` (read it first). Learning backend engineering (Python/FastAPI) is the primary goal.

## How to work
- Explain the concept and trade-offs before implementing anything non-trivial.
- Small steps. After each step stop so the author can read, run and understand the code.
- The author writes core logic (pipeline states, deadline rules, schema validation); Claude reviews. Claude writes boilerplate, tests and config.
- Every design decision gets a short entry in `docs/decisions.md` (context, options, choice, consequences).
- Write tests alongside the code, especially the deadline engine and schema validation.
- Never commit secrets, real letters or personal data. Only synthetic or redacted samples in the repo.
- Never send real letters to any service unless the author has explicitly said so for that run.
- Keep the README honest about limitations and accuracy.

## Environment
- Python venv at `.venv` (activate with `. .venv/bin/activate`). No uv installed.
- API keys come from environment variables only (`ANTHROPIC_API_KEY`), never files.
