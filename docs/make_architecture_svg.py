"""Draws docs/architecture.svg: the agent's flow as an animated GitHub Actions-style run graph.

    python3 docs/make_architecture_svg.py

Standard library only. The SVG animates with CSS and SMIL (no scripts), so it plays inside the README on GitHub.
One loop lasts CYCLE seconds: the CI run fails, the triage job runs its steps, Claude investigates with read-only tools,
the diagnosis is posted to Slack and the on-call engineer decides.
"""
from pathlib import Path

OUT = Path(__file__).resolve().parent / "architecture.svg"
W, H = 1100, 540
CYCLE = 14.0

BG, CARD, BORDER, TEXT, MUTED = "#0d1117", "#161b22", "#30363d", "#e6edf3", "#7d8590"
GREEN, RED, YELLOW, BLUE, PURPLE, GRAY = "#3fb950", "#f85149", "#d29922", "#2f81f7", "#a371f7", "#8b949e"
KIND = {"auto": BLUE, "rules": GRAY, "ai": PURPLE, "human": GREEN, "fail": RED}

# 16x16 stroke icons, drawn for this diagram
ICON = {
    "workflow": '<circle cx="8" cy="8" r="6.5"/><path d="M6.5 5.5 10.5 8l-4 2.5z" fill="currentColor"/>',
    "file": '<path d="M4 1.5h5l3 3v10H4z"/><path d="M9 1.5v3h3M6 8h4M6 11h4"/>',
    "shield": '<path d="M8 1.5 2.8 3.5v4c0 3.2 2.2 5.6 5.2 6.5 3-.9 5.2-3.3 5.2-6.5v-4z"/><path d="m5.8 8 1.6 1.6 3-3"/>',
    "filter": '<path d="M2 3h12l-4.6 5.4V13L6.6 14V8.4z"/>',
    "spark": '<path d="M8 1.5c.6 3.4 1.7 4.5 5.2 5.1-3.5.6-4.6 1.7-5.2 5.1-.6-3.4-1.7-4.5-5.2-5.1 3.5-.6 4.6-1.7 5.2-5.1z"/>',
    "search": '<circle cx="7" cy="7" r="4.5"/><path d="m10.5 10.5 3.5 3.5"/>',
    "compare": '<circle cx="4" cy="4" r="1.8"/><circle cx="12" cy="12" r="1.8"/><path d="M4 6v3.5a2.5 2.5 0 0 0 2.5 2.5H10M12 10V6.5A2.5 2.5 0 0 0 9.5 4H6"/>',
    "diff": '<path d="M3 2h10v12H3z"/><path d="M8 4.5v4M6 6.5h4M6 11h4"/>',
    "key": '<circle cx="5" cy="10" r="3"/><path d="m7.2 7.8 6-6M11.2 3.8l1.8 1.8M9.6 5.4l1.6 1.6"/>',
    "comment": '<path d="M2 3h12v8H7l-3.5 3v-3H2z"/>',
    "person": '<circle cx="8" cy="5" r="2.8"/><path d="M2.5 14.5c0-3 2.4-5 5.5-5s5.5 2 5.5 5"/>',
    "lock": '<rect x="3" y="7" width="10" height="7.5" rx="1.5"/><path d="M5 7V5a3 3 0 0 1 6 0v2"/>',
    "check": '<path d="m4 8.3 2.6 2.6L12 5.5"/>',
}


def icon(name, x, y, color, size=16):
    s = size / 16
    return (f'<g transform="translate({x},{y}) scale({s})" fill="none" stroke="{color}" stroke-width="1.5" '
            f'stroke-linecap="round" stroke-linejoin="round" color="{color}">{ICON[name]}</g>')


def pct(t):
    return round(100 * t / CYCLE, 2)


css = []
body = []


def card(cid, x, y, w, h, title, sub, kind, start, ico, done="check", big=False):
    """A job card with a status icon that goes queued -> running -> done at `start` seconds."""
    color = KIND[kind]
    a, b, end = pct(start), pct(start + 0.6), 96
    css.append(f"@keyframes b{cid}{{0%,{a}%{{stroke:{BORDER}}}{min(a + 1, b)}%,{end}%{{stroke:{color}}}100%{{stroke:{BORDER}}}}}"
               f"#c{cid} .frame{{animation:b{cid} {CYCLE}s linear infinite}}")
    css.append(f"@keyframes q{cid}{{0%,{a}%{{opacity:1}}{a + 0.01}%,99.9%{{opacity:0}}100%{{opacity:1}}}}"
               f"@keyframes r{cid}{{0%,{a}%{{opacity:0}}{a + 0.01}%,{b}%{{opacity:1}}{b + 0.01}%,100%{{opacity:0}}}}"
               f"@keyframes d{cid}{{0%,{b}%{{opacity:0}}{b + 0.01}%,{end}%{{opacity:1}}100%{{opacity:0}}}}"
               f"#c{cid} .q{{animation:q{cid} {CYCLE}s linear infinite}}#c{cid} .r{{animation:r{cid} {CYCLE}s linear infinite}}"
               f"#c{cid} .d{{animation:d{cid} {CYCLE}s linear infinite}}")
    cy = y + h / 2
    sx = x + 22
    status_done = (f'<circle cx="{sx}" cy="{cy}" r="9" fill="{RED}"/><path d="M{sx - 3.5},{cy - 3.5} l7,7 M{sx + 3.5},{cy - 3.5} l-7,7" '
                   f'stroke="#fff" stroke-width="2" stroke-linecap="round"/>' if done == "fail" else
                   f'<circle cx="{sx}" cy="{cy}" r="9" fill="{GREEN}"/><path d="M{sx - 4},{cy} l2.8,2.8 l5,-5.2" stroke="#fff" '
                   f'stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>')
    tsize, ssize = (17, 13) if big else (15, 12.5)
    ty = cy - 4 if sub else cy + 5
    body.append(
        f'<g id="c{cid}">'
        f'<rect class="frame" x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{CARD}" stroke="{BORDER}" stroke-width="1.5"/>'
        f'<rect x="{x}" y="{y + 10}" width="3" height="{h - 20}" rx="1.5" fill="{color}"/>'
        f'<g class="q"><circle cx="{sx}" cy="{cy}" r="8" fill="none" stroke="{MUTED}" stroke-width="1.6"/></g>'
        f'<g class="r"><g class="spin" style="transform-origin:{sx}px {cy}px"><circle cx="{sx}" cy="{cy}" r="8" fill="none" '
        f'stroke="{YELLOW}" stroke-width="2.2" stroke-dasharray="32 18" stroke-linecap="round"/></g></g>'
        f'<g class="d">{status_done}</g>'
        f'{icon(ico, x + 40, cy - 8 - (8 if sub else 0) + (3 if sub else 0), color)}'
        f'<text x="{x + 62}" y="{ty}" fill="{TEXT}" font-size="{tsize}" font-weight="600">{title}</text>'
        + (f'<text x="{x + 40}" y="{cy + 15}" fill="{MUTED}" font-size="{ssize}">{sub}</text>' if sub else "")
        + '</g>')


def chip(cid, x, y, w, label, ico, start):
    """A tool the model calls: lights up purple at `start`."""
    a, b = pct(start), pct(start + 0.9)
    css.append(f"@keyframes t{cid}{{0%,{a}%{{fill:{CARD};stroke:{BORDER}}}{a + 1}%,{b}%{{fill:#2a1f4a;stroke:{PURPLE}}}"
               f"{b + 3}%,100%{{fill:{CARD};stroke:#4b3a7a}}}}#t{cid}{{animation:t{cid} {CYCLE}s linear infinite}}")
    body.append(f'<rect id="t{cid}" x="{x}" y="{y}" width="{w}" height="34" rx="17" fill="{CARD}" stroke="{BORDER}" stroke-width="1.5"/>'
                f'{icon(ico, x + 12, y + 9, PURPLE)}<text x="{x + 34}" y="{y + 22}" fill="{TEXT}" font-size="12.5" '
                f'font-family="ui-monospace,SFMono-Regular,Menlo,monospace">{label}</text>')


def wire(pts, color, start, dur=0.6, dashed=False, dot=True):
    """A connector, with a dot that travels along it between `start` and `start + dur`."""
    d = "M" + " L".join(f"{x},{y}" for x, y in pts)
    dash = ' stroke-dasharray="6 6"' if dashed else ""
    body.append(f'<path d="{d}" fill="none" stroke="{BORDER}" stroke-width="2"{dash}/>')
    if not dot:
        return
    s, e = round(start / CYCLE, 4), round((start + dur) / CYCLE, 4)
    body.append(
        f'<circle r="5" fill="{color}" opacity="0">'
        f'<animateMotion dur="{CYCLE}s" repeatCount="indefinite" path="{d}" keyPoints="0;0;1;1" keyTimes="0;{s};{e};1" calcMode="linear"/>'
        f'<animate attributeName="opacity" dur="{CYCLE}s" repeatCount="indefinite" values="0;0;1;1;0;0" '
        f'keyTimes="0;{s};{round(s + 0.002, 4)};{e};{round(e + 0.002, 4)};1"/></circle>')


# ---------------------------------------------------------------- header
body.append(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="12" fill="{BG}" stroke="{BORDER}"/>')
body.append(icon("workflow", 30, 26, TEXT, 20))
body.append(f'<text x="60" y="42" fill="{TEXT}" font-size="18" font-weight="600">triage.yml</text>'
            f'<text x="160" y="42" fill="{MUTED}" font-size="14">on: workflow_run · runs when your pipeline fails</text>')
body.append(f'<rect x="770" y="22" width="300" height="28" rx="14" fill="{CARD}" stroke="{BORDER}"/>'
            f'{icon("lock", 784, 28, GREEN)}<text x="808" y="41" fill="{TEXT}" font-size="12.5">permissions: actions read · contents read</text>')
body.append(f'<line x1="20" y1="70" x2="{W - 20}" y2="70" stroke="{BORDER}"/>')

# ---------------------------------------------------------------- row 1: the deterministic part
Y1, CH = 100, 62
cols = [30, 245, 460, 675, 890]
card(1, cols[0], Y1, 180, CH, "ci.yml", "your pipeline fails", "fail", 0.2, "workflow", done="fail")
card(2, cols[1], Y1, 190, CH, "triage", "job starts", "auto", 1.4, "workflow")
card(3, cols[2], Y1, 190, CH, "Fetch logs", "read-only token", "auto", 2.6, "file")
card(4, cols[3], Y1, 190, CH, "Redact secrets", "before anything reads it", "rules", 3.8, "shield")
card(5, cols[4], Y1, 180, CH, "Rules", "clear-cut failures", "rules", 5.0, "filter")
mid = Y1 + CH / 2
wire([(210, mid), (245, mid)], BLUE, 0.8)
wire([(435, mid), (460, mid)], BLUE, 2.0)
wire([(650, mid), (675, mid)], GRAY, 3.2)
wire([(865, mid), (890, mid)], GRAY, 4.4)

# ---------------------------------------------------------------- row 2: the model, the output, the human
Y2 = 270
card(6, 30, Y2, 420, 88, "Claude investigates", "read-only tools · at most 6 turns · then one diagnosis", "ai", 6.6, "spark", big=True)
chip(1, 30, 382, 190, "search_logs", "search", 7.2)
chip(2, 230, 382, 220, "compare_with_last_green", "compare", 7.8)
chip(3, 30, 426, 190, "get_commit_diff", "diff", 8.4)
chip(4, 230, 426, 220, "search_cloudtrail", "key", 9.0)
wire([(125, Y2 + 88), (125, 382)], PURPLE, 7.0, 0.2, dashed=True, dot=False)
wire([(340, Y2 + 88), (340, 382)], PURPLE, 7.0, 0.2, dashed=True, dot=False)

card(7, 520, Y2 + 13, 175, CH, "Diagnosis", "fixed JSON schema", "rules", 10.0, "check")
card(8, 720, Y2 + 13, 165, CH, "Slack", "evidence + next step", "auto", 11.2, "comment")
card(9, 910, Y2 + 13, 160, CH, "On-call", "checks and decides", "human", 12.4, "person")
mid2 = Y2 + 13 + CH / 2
wire([(985, Y1 + CH), (985, 215), (240, 215), (240, Y2)], PURPLE, 5.6, 1.0)
wire([(1040, Y1 + CH), (1040, 240), (607, 240), (607, Y2 + 13)], GRAY, 0, dashed=True, dot=False)
body.append(f'<text x="612" y="210" fill="{PURPLE}" font-size="12.5">unclear → Claude</text>'
            f'<text x="805" y="258" fill="{MUTED}" font-size="12.5">clear case: no AI</text>')
wire([(450, Y2 + 44), (520, mid2)], PURPLE, 9.6, 0.4)
wire([(695, mid2), (720, mid2)], BLUE, 10.8)
wire([(885, mid2), (910, mid2)], GREEN, 12.0)

# ---------------------------------------------------------------- legend
lx, ly = 520, 392
for i, (name, color) in enumerate([("Automation", BLUE), ("Rules", GRAY), ("AI", PURPLE), ("Human", GREEN)]):
    x = lx + [0, 128, 222, 290][i]
    body.append(f'<circle cx="{x + 7}" cy="{ly}" r="6" fill="{color}"/><text x="{x + 19}" y="{ly + 5}" fill="{TEXT}" font-size="13.5">{name}</text>')
body.append(f'<text x="{lx + 375}" y="{ly + 6}" fill="{PURPLE}" font-size="15" font-weight="700">3 of 11 steps use AI</text>')
body.append(f'<rect x="{lx}" y="422" width="550" height="38" rx="8" fill="#0f2a1a" stroke="#238636"/>'
            f'{icon("lock", lx + 14, 433, GREEN)}<text x="{lx + 40}" y="446" fill="{TEXT}" font-size="14">'
            f'Read-only: never reruns, fixes or deploys. A human decides.</text>')
body.append(f'<text x="30" y="{H - 22}" fill="{MUTED}" font-size="12.5">Rules decide the clear cases with no model call. '
            f'Everything the model reads is redacted and treated as untrusted data.</text>')

svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
       f'font-family="-apple-system,BlinkMacSystemFont,\'Segoe UI\',Helvetica,Arial,sans-serif">'
       f'<title>CI Triage Agent: how a failed run becomes a diagnosis in Slack</title>'
       f'<style>@keyframes spin{{to{{transform:rotate(360deg)}}}}.spin{{animation:spin 0.9s linear infinite}}{"".join(css)}</style>'
       + "".join(body) + "</svg>")
OUT.write_text(svg)
print(f"wrote {OUT.name}: {len(svg) // 1024} KB")
