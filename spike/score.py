"""Score saved extraction results against the hand-written expected answers.

Usage: python score.py results/<model>__<prompt_version>

What is measured (per letter, then summed):
  * doc_type: exact match.
  * fields: every entry in expected["fields"] plus letter_date and sender. Dates/enums/years exact,
    EUR amounts within half a cent, rates compared as number+unit, line items as an unordered set,
    sender as case-insensitive substring.
  * deadlines: compared as sets of ISO dates.
        correct = in both        missed = expected, not extracted
        SEVERE  = extracted, not expected. A wrong date arms a reminder for the wrong day, which is
                  worse than a missing one, so it is counted separately and never averaged away.
  * deadline pages: the page the model reports vs the expected page (diagnostic).
  * quote check: does the printed quote actually contain the value (in German notation)? A mismatch means
    a misread or invented value even when the JSON is well formed (diagnostic).
"""
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
LETTERS_DIR = HERE / "letters"
AMOUNT_TOLERANCE = 0.005  # half a cent


# ---------------------------------------------------------------- value access -------------------
def get_node(extraction: dict, path: str):
    node = extraction
    for part in path.split("."):
        if not isinstance(node, dict) or node.get(part) is None:
            return None
        node = node[part]
    return node


def get_value(extraction: dict, path: str):
    """Value at a dotted path; unwraps Sourced objects ({value, quote, page}) to their value."""
    node = get_node(extraction, path)
    if isinstance(node, dict) and "value" in node:
        return node["value"]
    return node


# ---------------------------------------------------------------- field comparison ---------------
def parse_de_number(s: str) -> float | None:
    m = re.search(r"\d[\d.,]*", s)
    if not m:
        return None
    t = m.group().rstrip(".,")
    if "," in t:                       # German: 1.234,56 -> dots are thousands, comma is decimal
        t = t.replace(".", "").replace(",", ".")
    return float(t)


def norm_rate(s: str):
    """'1,70 %' and '1.70%' are equal; '412,80 €' and '412.80 EUR' are equal; % never equals EUR."""
    num = parse_de_number(s)
    unit = "%" if "%" in s else ("eur" if ("€" in s or "eur" in s.lower()) else "")
    return None if num is None else (round(num, 4), unit)


def compare_field(path: str, expected, got) -> bool:
    if got is None:
        return False
    leaf = path.split(".")[-1]
    try:
        if leaf == "line_item_amounts":
            return sorted(round(float(x), 2) for x in got) == sorted(round(float(x), 2) for x in expected)
        if leaf.endswith("_eur"):
            return abs(float(got) - float(expected)) < AMOUNT_TOLERANCE
        if leaf in ("old_rate", "new_rate"):
            return norm_rate(str(got)) == norm_rate(str(expected))
        if leaf == "sender":
            return str(expected).casefold() in str(got).casefold()
    except (TypeError, ValueError):
        return False
    return got == expected          # dates (ISO strings), enums, tax year


# ---------------------------------------------------------------- deadlines ----------------------
@dataclass
class DeadlineResult:
    correct: list[str]
    missed: list[str]
    severe: list[str]


def compare_deadlines(expected: list[str], extracted: list[str]) -> DeadlineResult:
    e, x = set(expected), set(extracted)
    return DeadlineResult(sorted(e & x), sorted(e - x), sorted(x - e))


def deadline_page_errors(expected_pages: dict, extracted: list[dict]) -> list[str]:
    errs = []
    for d in extracted:
        want = expected_pages.get(d.get("date"))
        if want is not None and d.get("page") != want:
            errs.append(f"{d['date']}: page {d.get('page')} (expected {want})")
    return errs


# ---------------------------------------------------------------- quote check --------------------
def amount_forms(v: float) -> set[str]:
    s = f"{abs(v):,.2f}"                                   # 5,021.75
    de = s.replace(",", "X").replace(".", ",").replace("X", ".")   # 5.021,75
    return {de, de.replace(".", "")}


def date_forms(iso: str) -> set[str]:
    d = date.fromisoformat(iso)
    return {f"{d.day:02d}.{d.month:02d}.{d.year}", f"{d.day}.{d.month}.{d.year}"}


def quote_supports(value, quote: str | None) -> bool:
    """True if the quote contains the value in German notation. Only numbers and ISO dates are checked."""
    if quote is None:
        return False
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return any(f in quote for f in amount_forms(float(value)))
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        try:
            return any(f in quote for f in date_forms(value))
        except ValueError:
            return False
    return True


def quote_issues(extraction: dict) -> list[str]:
    issues = []

    def walk(node, path):
        if isinstance(node, dict):
            if "value" in node and "quote" in node:
                if node["value"] is not None and not quote_supports(node["value"], node["quote"]):
                    issues.append(f"{path}: value {node['value']!r} not in quote {node['quote']!r}")
                return
            for k, v in node.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                if isinstance(v, dict) and "date" in v and "quote" in v:
                    if not quote_supports(v["date"], v["quote"]):
                        issues.append(f"{path}[{i}]: date {v['date']} not in quote {v['quote']!r}")
                else:
                    walk(v, f"{path}[{i}]")

    walk(extraction, "")
    return issues


# ---------------------------------------------------------------- one letter ---------------------
@dataclass
class FieldResult:
    name: str
    ok: bool
    expected: object
    got: object


@dataclass
class LetterScore:
    letter_id: str
    doc_type_ok: bool
    fields: list[FieldResult]
    deadlines: DeadlineResult
    page_errors: list[str]
    quote_issues: list[str]
    meta: dict = field(default_factory=dict)


def score_letter(letter_id: str, extraction: dict, expected: dict, meta: dict | None = None) -> LetterScore:
    checks = {"letter_date": expected["letter_date"], "sender": expected["sender"], **expected.get("fields", {})}
    fields = []
    for path, want in checks.items():
        got = get_value(extraction, path)
        fields.append(FieldResult(path, compare_field(path, want, got), want, got))
    got_deadlines = extraction.get("deadlines") or []
    return LetterScore(
        letter_id=letter_id,
        doc_type_ok=extraction.get("doc_type") == expected["doc_type"],
        fields=fields,
        deadlines=compare_deadlines(expected["deadlines"], [d["date"] for d in got_deadlines]),
        page_errors=deadline_page_errors(expected.get("deadline_pages", {}), got_deadlines),
        quote_issues=quote_issues(extraction),
        meta=meta or {},
    )


# ---------------------------------------------------------------- summary + CLI ------------------
def ratio(a: int, b: int) -> str:
    return "n/a" if b == 0 else f"{a}/{b} ({100 * a / b:.0f}%)"


def summarize(scores: list[LetterScore]) -> dict:
    c = sum(len(s.deadlines.correct) for s in scores)
    m = sum(len(s.deadlines.missed) for s in scores)
    v = sum(len(s.deadlines.severe) for s in scores)
    return dict(
        letters=len(scores),
        doc_type=(sum(s.doc_type_ok for s in scores), len(scores)),
        fields=(sum(f.ok for s in scores for f in s.fields), sum(len(s.fields) for s in scores)),
        dl_correct=c, dl_missed=m, dl_severe=v,
        precision=(c, c + v), recall=(c, c + m),
        page_errors=sum(len(s.page_errors) for s in scores),
        quote_issues=sum(len(s.quote_issues) for s in scores),
        input_tokens=sum(s.meta.get("input_tokens") or 0 for s in scores),
        output_tokens=sum(s.meta.get("output_tokens") or 0 for s in scores),
        mean_latency=(sum(s.meta.get("latency_s") or 0 for s in scores) / len(scores)) if scores else 0,
    )


def print_report(scores: list[LetterScore], missing: list[str]) -> None:
    print(f"{'letter':36} {'type':4} {'fields':7} {'dl ok/miss/SEVERE':18} {'pages':5} {'quotes':6} {'tok in/out':11} {'sec':>4}")
    for s in scores:
        nf = sum(f.ok for f in s.fields)
        d = s.deadlines
        print(f"{s.letter_id[:36]:36} {'ok' if s.doc_type_ok else 'FAIL':4} {nf}/{len(s.fields):<5} "
              f"{len(d.correct)}/{len(d.missed)}/{len(d.severe):<14} {'ok' if not s.page_errors else 'ERR':5} "
              f"{'ok' if not s.quote_issues else len(s.quote_issues):<6} "
              f"{s.meta.get('input_tokens', '?')}/{s.meta.get('output_tokens', '?'):<7} {s.meta.get('latency_s', 0):4.1f}")
    for mid in missing:
        print(f"{mid[:36]:36} NO RESULT")
    print("\nFailures:")
    any_fail = False
    for s in scores:
        lines = []
        if not s.doc_type_ok:
            lines.append("doc_type wrong")
        lines += [f"field {f.name}: expected {f.expected!r}, got {f.got!r}" for f in s.fields if not f.ok]
        lines += [f"MISSED deadline {d}" for d in s.deadlines.missed]
        lines += [f"SEVERE wrong/invented deadline {d}" for d in s.deadlines.severe]
        lines += [f"page: {e}" for e in s.page_errors]
        lines += [f"quote: {q}" for q in s.quote_issues]
        if lines:
            any_fail = True
            print(f"  {s.letter_id}")
            for ln in lines:
                print(f"     - {ln}")
    if not any_fail:
        print("  none")
    t = summarize(scores)
    print("\nSummary")
    print(f"  letters scored        : {t['letters']}  (missing results: {len(missing)})")
    print(f"  classification        : {ratio(*t['doc_type'])}")
    print(f"  fields                : {ratio(*t['fields'])}")
    print(f"  deadline precision    : {ratio(*t['precision'])}")
    print(f"  deadline recall       : {ratio(*t['recall'])}")
    print(f"  SEVERE deadline errors: {t['dl_severe']}   (target: 0)")
    print(f"  deadline page errors  : {t['page_errors']}")
    print(f"  quote mismatches      : {t['quote_issues']}")
    print(f"  tokens in/out         : {t['input_tokens']}/{t['output_tokens']}, mean latency {t['mean_latency']:.1f}s")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    results_dir = Path(argv[1])
    holdout = results_dir.name.endswith("__holdout")   # hold-out runs only cover the H* letters, the others only L*
    expected_ids = sorted(p.name.removesuffix(".expected.json") for p in LETTERS_DIR.glob("*.expected.json")
                          if p.name.startswith("H") == holdout)
    scores, missing = [], []
    for lid in expected_ids:
        f = results_dir / f"{lid}.json"
        if not f.exists():
            missing.append(lid)
            continue
        res = json.loads(f.read_text(encoding="utf-8"))
        expected = json.loads((LETTERS_DIR / f"{lid}.expected.json").read_text(encoding="utf-8"))
        scores.append(score_letter(lid, res["extraction"], expected, res.get("meta")))
    print(f"results: {results_dir}\n")
    print_report(scores, missing)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
