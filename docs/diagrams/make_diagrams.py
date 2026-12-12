"""Draws the architecture diagrams as plain SVG (so they render on GitHub, stay crisp and diff as text).
    python docs/diagrams/make_diagrams.py   ->  docs/img/architecture.svg, docs/img/letter-path.svg
Edit the data below, rerun, commit both."""
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "img"
PAPER, SURFACE, SUNKEN, LINE, STRONG = "#f3f1eb", "#fbfaf6", "#eae7de", "#d9d4c6", "#b9b3a1"
INK, INK2, INK3 = "#1c1b18", "#4a473f", "#6e6a5e"
ACCENT, ACCENT_SOFT, WARN, DANGER = "#25418f", "#e3e7f3", "#85560a", "#a8321a"
# The same two typefaces as the app (Atkinson Hyperlegible Next, Newsreader), embedded as small subsets so the diagrams look
# the same everywhere, including on GitHub, where an SVG shown as an image cannot load web fonts.
SANS = "'Mailroom Sans', sans-serif"
SERIF = "'Mailroom Serif', serif"
FONTS = Path(__file__).resolve().parent / "fonts"


def font_face():
    import base64
    faces = []
    for family, file, weight in [("Mailroom Sans", "atkinson-hyperlegible-next-subset.woff2", "200 800"), ("Mailroom Serif", "newsreader-subset.woff2", "500")]:
        data = base64.b64encode((FONTS / file).read_bytes()).decode()
        faces.append(f"@font-face{{font-family:'{family}';font-weight:{weight};src:url(data:font/woff2;base64,{data}) format('woff2');}}")
    return "".join(faces)


class Svg:
    def __init__(self, w, h, title, desc):
        self.w, self.h, self.parts = w, h, []
        self.title, self.desc = title, desc

    def add(self, s):
        self.parts.append(s)

    def rect(self, x, y, w, h, fill=SURFACE, stroke=STRONG, r=10, dash=None, sw=1.2):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def text(self, x, y, s, size=13, fill=INK2, weight=400, anchor="start", family=SANS, italic=False):
        st = ' font-style="italic"' if italic else ""
        self.add(f'<text x="{x}" y="{y}" font-family="{family}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{st}>{escape(s)}</text>')

    def lines(self, x, y, items, size=12.5, gap=19, fill=INK2, anchor="start"):
        for i, s in enumerate(items):
            self.text(x, y + i * gap, s, size, fill, anchor=anchor)

    def arrow(self, x1, y1, x2, y2, color=INK2, dash=None, both=False):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        end = 'marker-end="url(#a)"'
        start = 'marker-start="url(#a)"' if both else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="1.6"{d} {end} {start}/>')

    def save(self, name):
        body = "\n  ".join(self.parts)
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-labelledby="t d">
  <title id="t">{escape(self.title)}</title>
  <desc id="d">{escape(self.desc)}</desc>
  <defs><style>{font_face()}</style><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 1 L9 5 L0 9 Z" fill="{INK2}"/></marker></defs>
  <rect width="{self.w}" height="{self.h}" rx="14" fill="{PAPER}"/>
  {body}
</svg>
'''
        (OUT / name).write_text(svg, encoding="utf-8")
        print("wrote", OUT / name)


# ------------------------------------------------------------------------------------------------ 1. system overview
s = Svg(1200, 700, "Mailroom system overview",
        "A phone or browser reaches the API through Tailscale over HTTPS. The API and a background worker share a Postgres database, "
        "which also holds the job queue. Page images sit encrypted on disk. Only the worker calls the vision model.")
s.text(40, 52, "System overview", 28, INK, 500, family=SERIF)
s.text(40, 76, "Everything runs on one Raspberry Pi with Docker Compose. The only thing that leaves it is the page images the worker sends to the model.", 13.5, INK3)

# client + edge
s.rect(40, 200, 170, 170, fill=SURFACE)
s.text(125, 230, "Phone or browser", 15, INK, 600, "middle")
s.lines(125, 256, ["React single-page app", "installable (PWA)", "camera upload, review,", "deadlines, cost history"], 12.5, 19, INK2, "middle")
s.rect(268, 255, 105, 70, fill=ACCENT_SOFT, stroke=ACCENT)
s.text(320, 283, "Tailscale", 14, ACCENT, 600, "middle")
s.text(320, 302, "HTTPS in front", 12, ACCENT, 400, "middle")
s.arrow(210, 290, 268, 290)
s.text(239, 280, "HTTPS", 11, INK3, anchor="middle")

# the Pi
s.rect(395, 105, 615, 520, fill="none", stroke=STRONG, dash="6 5", r=14)
s.text(415, 132, "Raspberry Pi  ·  Docker Compose", 13, INK3, 600)
s.arrow(373, 290, 415, 290)

# api / db / worker  (415..995)
cols = [(415, 190, "API", "FastAPI", ["login, sessions, audit", "upload validation", "review and confirm", "deadline + cost engines", "serves the web app", "never sees the model key"]),
        (633, 170, "PostgreSQL", "data and job queue", ["users, sessions, audit", "letters and pages", "deadlines, reminders", "cost + usage records", "job queue (Procrastinate)"]),
        (831, 164, "Worker", "Procrastinate", ["reads the pages", "asks the vision model", "validates the answer", "reminders, every 5 min", "recovers lost jobs", "holds the model key"])]
for x, w, title, sub, items in cols:
    s.rect(x, 150, w, 230, fill=SURFACE)
    s.text(x + 16, 178, title, 16, INK, 600)
    s.text(x + 16, 197, sub, 12, INK3)
    s.lines(x + 16, 226, items, 12, 21, INK2)
s.arrow(605, 265, 633, 265, both=True)
s.arrow(803, 265, 831, 265, both=True)

# storage and backups
s.rect(415, 420, 580, 70, fill=SURFACE)
s.text(431, 447, "Page images on disk", 14, INK, 600)
s.text(431, 467, "AES-256-GCM per file, key outside the database. The API writes them, the worker reads them.", 12, INK2)
s.arrow(510, 380, 510, 420)
s.arrow(913, 380, 913, 420)

s.rect(415, 520, 580, 70, fill=SURFACE)
s.text(431, 547, "Backups (cron)", 14, INK, 600)
s.text(431, 567, "nightly encrypted dump + page files with checksums; weekly restore into a throwaway database", 12, INK2)

# LLM
s.rect(1045, 190, 130, 170, fill="none", stroke=DANGER, dash="5 4", r=12)
s.text(1110, 214, "Third party", 11.5, DANGER, 600, "middle")
s.rect(1057, 228, 106, 100, fill=SURFACE, stroke=STRONG)
s.text(1110, 256, "Vision", 14, INK, 600, "middle")
s.text(1110, 274, "model API", 14, INK, 600, "middle")
s.text(1110, 298, "Gemini", 12, INK3, anchor="middle")
s.text(1110, 316, "(pluggable)", 12, INK3, anchor="middle")
s.arrow(995, 250, 1057, 250)
s.text(1019, 242, "pages", 11, INK3, anchor="middle")
s.add(f'<line x1="995" y1="285" x2="1057" y2="285" stroke="{INK2}" stroke-width="1.6" marker-start="url(#a)"/>')
s.text(1019, 302, "JSON", 11, INK3, anchor="middle")
s.text(1110, 384, "Real letters go here only", 11.5, DANGER, anchor="middle")
s.text(1110, 400, "if the provider is cleared", 11.5, DANGER, anchor="middle")
s.text(1110, 416, "for them (off by default).", 11.5, DANGER, anchor="middle")

# captions
s.text(40, 646, "The API and the worker never talk to each other. The API writes the letter and its job in one transaction and the worker picks the job up:", 12.5, INK2)
s.text(40, 664, "if the commit fails there is no job, and there is never a job without a letter.", 12.5, INK2)
s.text(40, 688, "Solid line: network call.   Dashed box: trust boundary.", 12, INK3)
s.save("architecture.svg")

# ------------------------------------------------------------------------------------------------ 2. letter path
p = Svg(1200, 556, "From photo to reminder",
        "Five steps. The API stores the pages and queues a job, the worker has a vision model read them, a person reviews and "
        "confirms, deterministic code derives deadlines, costs and usage, and the worker delivers reminders as in-app notifications.")
p.text(40, 52, "From photo to reminder", 28, INK, 500, family=SERIF)
p.text(40, 76, "The model reads. A person confirms. Plain, tested code decides what it means.", 13.5, INK3)

# zones
p.rect(266, 104, 430, 28, fill=ACCENT_SOFT, stroke=ACCENT, r=8)
p.text(481, 123, "Model output may be wrong: every value has a quote", 12.5, ACCENT, 600, "middle")
p.rect(718, 104, 430, 28, fill=SUNKEN, stroke=STRONG, r=8)
p.text(933, 123, "Deterministic code: unit-tested, no model involved", 12.5, INK, 600, "middle")

steps = [
    ("1", "Upload", "API", ["JPEG or PNG only, checked", "by content, not file name", "Pages hashed (duplicates", "are refused), then encrypted", "Row and job written in one", "transaction"]),
    ("2", "Read", "Worker + model", ["All pages in ONE call, so", "totals on page 2 are seen", "Answer must match a strict", "schema, or it is rejected", "Amounts unsigned; code", "decides the sign"]),
    ("3", "Review", "You", ["Page beside the values;", "each shows its quote", "You edit a copy; the model's", "answer is kept untouched", "Nothing is final until", "you confirm"]),
    ("4", "Confirm", "Code: three engines", ["Only printed dates count;", "'will be debited' is flagged", "Costs: positive = you pay,", "negative = money back", "kWh and m³ kept apart", "from euros"]),
    ("5", "Remind", "Worker, every 5 min", ["Reminders become in-app", "notifications", "A missed tick is caught up,", "never skipped", "No push or e-mail, by design:", "the app is the only surface"]),
]
x0, w, gap = 40, 204, 22
for i, (n, name, who, items) in enumerate(steps):
    x = x0 + i * (w + gap)
    p.rect(x, 158, w, 262, fill=SURFACE)
    p.text(x + 16, 192, n, 26, ACCENT, 500, family=SERIF)
    p.text(x + 44, 191, name, 17, INK, 600)
    p.text(x + 16, 214, who, 12, INK3)
    p.add(f'<line x1="{x + 16}" y1="228" x2="{x + w - 16}" y2="228" stroke="{LINE}" stroke-width="1"/>')
    for k, line in enumerate(items):
        p.text(x + 16, 254 + k * 20 + (k // 2) * 10, line, 12.2, INK2)   # facts come in pairs of lines; a gap between pairs
    if i < 4:
        p.arrow(x + w + 2, 289, x + w + gap - 2, 289)

# states
p.text(40, 456, "Status of a letter", 13, INK, 600)
chips = [("uploaded", 40, INK3), ("processing", 150, INK3), ("needs_review", 268, WARN), ("confirmed", 410, INK)]
for label, x, col in chips:
    wd = 22 + len(label) * 8
    p.rect(x, 468, wd, 28, fill=SURFACE, stroke=STRONG, r=14)
    p.text(x + wd / 2, 487, label, 12.5, col, 500, "middle")
p.add(f'<text x="520" y="487" font-family="{SANS}" font-size="12.5" fill="{INK3}">→  confirmed is reversible: reopening removes the derived deadlines and records</text>')
p.rect(150, 508, 116, 28, fill=SURFACE, stroke=DANGER, r=14)
p.text(208, 527, "failed", 12.5, DANGER, 500, "middle")
p.add(f'<text x="282" y="527" font-family="{SANS}" font-size="12.5" fill="{INK3}">retried 3 times; a job lost in a crash is re-queued after 20 minutes, then the letter is marked failed with a reason</text>')
p.save("letter-path.svg")
