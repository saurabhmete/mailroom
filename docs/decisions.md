# Decision log

## 001: Vision LLM first, OCR only as fallback (2026-11-15)
- **Context:** Letters arrive as phone photos. Two read paths exist: page images straight to a vision LLM, or local OCR then a text LLM.
- **Options:** (A) vision only, (B) OCR then text LLM, (C) hybrid.
- **Choice:** A by default. B is built only if the evals show A failing (bad photos, no-cloud setups). Research found no independent German phone-photo benchmark, so our own eval decides.
- **Consequences:** Fewer moving parts and no OCR container on the Pi. Page images leave the machine, so the README and UI must disclose which provider receives them. Misread digits are a known risk, mitigated by source quotes and user confirmation.

## 002: M0 spike uses synthetic letters (2026-11-15)
- **Context:** M0 needs German letters with known answers. Real letters are private.
- **Choice:** Generate synthetic letters with Pillow, degrade them to look like phone photos, keep hand-written expected JSON. Real letters are tested later, only on the author's go-ahead.
- **Consequences:** A pass proves little (synthetic is easier); a fail is informative. The generator, extractor and scorer seed the M6 eval harness.

## 003: Project name "Mailroom", German-first scope (2026-11-15)
- **Context:** The working title "Briefkasten" is German and implies German letters only; users may receive letters in any language.
- **Options:** keep Briefkasten, Mailroom, Mailroom-ai, Letterbox, Dossier.
- **Choice:** "Mailroom". No "-ai" suffix: the LLM is one replaceable component, the design is "LLM extracts, code decides". v1 stays German-first (Nebenkostenabrechnung, Steuerbescheid, Einspruch); other countries come later as locale packs (document-type schemas plus rules per country).
- **Consequences:** The name promises less than the v1 scope, so the README states the German-first scope honestly. Repo: github.com/saurabhmete/mailroom.
