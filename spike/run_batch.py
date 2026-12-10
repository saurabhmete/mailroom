"""Run every synthetic letter through a provider and save one JSON result per letter. Resumable.

Usage: set -a; . ~/.config/mailroom/env; set +a; python run_batch.py [--holdout] [--force]
--holdout runs the H* hold-out letters (results/<model>__<version>__holdout); default runs the L* letters.
Results: results/<model>__<prompt_version>/<letter_id>.json  ({extraction, meta, ...}). Existing results are
skipped unless --force, so a run interrupted by rate limits simply continues where it stopped.
Only spike/letters/ (synthetic) is read; the provider config also refuses anything else."""
import json
import sys
import time
from dataclasses import asdict

from letters_io import LETTERS_DIR, page_paths
from prompt import PROMPT_VERSION
from providers import GEMINI_CHEAPEST, GeminiProvider

RESULTS = LETTERS_DIR.parent / "results"


def main(argv: list[str]) -> int:
    force = "--force" in argv
    cfg = GEMINI_CHEAPEST
    holdout = "--holdout" in argv
    out = RESULTS / f"{cfg.model}__{PROMPT_VERSION}{'__holdout' if holdout else ''}"
    out.mkdir(parents=True, exist_ok=True)
    ids = sorted(p.name.removesuffix(".expected.json") for p in LETTERS_DIR.glob("*.expected.json") if p.name.startswith("H") == holdout)
    provider = GeminiProvider(cfg)
    failed = []
    for lid in ids:
        target = out / f"{lid}.json"
        if target.exists() and not force:
            print(f"skip   {lid} (already done)")
            continue
        try:
            extraction, meta = provider.extract(page_paths(lid))
        except Exception as e:                       # keep going; one bad letter must not stop the batch
            print(f"FAILED {lid}: {type(e).__name__}: {str(e)[:200]}")
            failed.append(lid)
            continue
        target.write_text(json.dumps(dict(
            letter_id=lid, provider=cfg.provider, model=cfg.model, prompt_version=PROMPT_VERSION,
            extraction=extraction.model_dump(), meta=asdict(meta)), ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"ok     {lid}  {meta.latency_s:.1f}s  tokens {meta.input_tokens}/{meta.output_tokens}")
    print(f"\nresults in {out}\nfailed: {failed or 'none'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
