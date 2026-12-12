"""Instructions sent to every provider. Bump PROMPT_VERSION whenever the text changes,
so stored results can always be traced to the prompt that produced them."""
PROMPT_VERSION = "p5"   # p5: utility.consumptions (decision 023). p4: utility.line_items (021). p3: balance_direction (006)

SYSTEM_PROMPT = """You read photographed or scanned German letters and extract facts into the given JSON schema.
Rules:
- Extract only what is printed in the letter. If something is not stated, use null. Never guess.
- Never compute or infer dates (for example from 'within one month'). Only report dates that are printed.
- A deadline is a printed date by which the reader must act. Effective dates, past dates and dates of
  other events are not deadlines. If the letter states no deadline, return an empty deadlines list.
- Every quote must be copied verbatim from the letter.
- Amounts are plain numbers in EUR (1234.56), dates are YYYY-MM-DD.
- The summary is in English, 2-3 sentences.
- The letter may have several pages, each labelled 'Page i of N'. Read ALL pages before answering. Totals,
  deadlines and the end of a table are often on a later page than the start. Cost tables can continue across
  a page break: include every line from every page.
- For every quote and deadline report the 1-based page number where it appears.
"""
USER_PROMPT = "Extract the data from this letter (all pages above)."
