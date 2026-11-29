"""Architecture diagram of the CI triage agent, drawn from code (reportlab).

Usage:  python docs/architecture_diagram.py
Writes docs/architecture-diagram.pdf (vector) and, if pypdfium2 is installed, docs/architecture-diagram.png.
Needs only `pip install reportlab`. The assessment document imports `architecture_diagram()` from this file,
so what the document shows is exactly what this code draws.
"""
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing, Group, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.units import mm

WIDTH = 170 * mm
ACCENT = colors.HexColor("#1F3A5F")
GREY = colors.HexColor("#5B6573")


def architecture_diagram():
    W, H = WIDTH, 414
    d = Drawing(W, H)
    ink, ARROW = colors.HexColor("#1F2A37"), colors.HexColor("#33415C")
    people_f, people_l = colors.HexColor("#E8F4EC"), colors.HexColor("#5E9E73")
    gh_f, gh_l = colors.HexColor("#F3F5F8"), colors.HexColor("#9AA5B4")
    tri_f, tri_l = colors.HexColor("#FFF7E6"), colors.HexColor("#D9A441")
    ant_f, ant_l = colors.HexColor("#FBEDE6"), colors.HexColor("#C46A45")
    slk_f, slk_l = colors.HexColor("#F1EAF6"), colors.HexColor("#7B4F9A")
    aws_f, aws_l = colors.HexColor("#FFF1E0"), colors.HexColor("#ED7100")

    def box(x, y, w, h, head, lines, fill=colors.white, line=colors.HexColor("#8C99AA"), dashed=False):
        r = Rect(x, y, w, h, rx=5, ry=5, fillColor=fill, strokeColor=line, strokeWidth=1)
        if dashed:
            r.strokeDashArray = [3, 2]
        d.add(r)
        d.add(String(x + 6, y + h - 12, head, fontName="Helvetica-Bold", fontSize=8, fillColor=ink))
        for i, text in enumerate(lines):
            d.add(String(x + 6, y + h - 23 - i * 8.6, text, fontName="Helvetica", fontSize=6.8, fillColor=ink))

    def head(p, size=6.0):
        x1, y1 = p[-1]
        x0, y0 = p[-2]
        dx, dy = x1 - x0, y1 - y0
        n = (dx * dx + dy * dy) ** 0.5 or 1
        ux, uy = dx / n, dy / n
        d.add(Polygon([x1, y1, x1 - size * ux + 0.38 * size * -uy, y1 - size * uy + 0.38 * size * ux,
                       x1 - size * ux - 0.38 * size * -uy, y1 - size * uy - 0.38 * size * ux],
                      fillColor=ARROW, strokeColor=ARROW))

    def arrow(points, dashed=False, both=False):
        for a, b in zip(points, points[1:]):
            ln = Line(a[0], a[1], b[0], b[1], strokeColor=ARROW, strokeWidth=1.2)
            if dashed:
                ln.strokeDashArray = [3, 2]
            d.add(ln)
        head(points)
        if both:
            head(list(reversed(points)))

    def note(x, y, text, anchor="start"):
        d.add(String(x, y, text, fontName="Helvetica-Oblique", fontSize=6.6, fillColor=GREY, textAnchor=anchor))

    def badge(n, x, y):
        d.add(Rect(x - 6, y - 6, 12, 12, rx=6, ry=6, fillColor=ACCENT, strokeColor=ACCENT))
        d.add(String(x, y - 2.4, str(n), fontName="Helvetica-Bold", fontSize=7.4, fillColor=colors.white, textAnchor="middle"))

    def chip(x, y, w, h, l1, l2):
        d.add(Rect(x, y, w, h, rx=4, ry=4, fillColor=colors.white, strokeColor=ant_l, strokeWidth=0.9))
        d.add(String(x + w / 2, y + h / 2 + 1.5, l1, fontName="Helvetica", fontSize=6.3, fillColor=ink, textAnchor="middle"))
        d.add(String(x + w / 2, y + h / 2 - 7, l2, fontName="Helvetica", fontSize=6.3, fillColor=ink, textAnchor="middle"))

    # row 1: the watched pipeline
    box(0, 364, 96, 46, "Developer", ["pushes a commit"], people_f, people_l)
    box(124, 364, 130, 46, "Watched pipeline", ["GitHub Actions workflow", "unchanged; result: failure"], gh_f, gh_l)
    box(282, 364, 150, 46, "Trigger", ["workflow_run event,", "only when the run failed"], gh_f, gh_l)
    arrow([(96, 387), (124, 387)])
    arrow([(254, 387), (282, 387)])
    note(268, 392, "fails", "middle")

    # the triage job
    d.add(Rect(136, 112, 346, 236, rx=7, ry=7, fillColor=tri_f, strokeColor=tri_l, strokeWidth=1.3))
    d.add(String(144, 335, "Triage job on a GitHub runner: read-only token, never runs the failed code",
                 fontName="Helvetica-Bold", fontSize=7.4, fillColor=colors.HexColor("#7A4B00")))
    arrow([(352, 364), (352, 350)])
    badge(1, 340, 357)
    box(146, 262, 100, 58, "Fetch logs", ["GitHub REST API,", "failed jobs only"])
    box(254, 262, 100, 58, "Clean + redact", ["timestamps removed,", "secret-shaped text", "blanked"])
    box(362, 262, 100, 58, "Rules", ["clear-cut failures:", "network, disk, rate", "limit, bad package", "= no model call"])
    arrow([(246, 291), (254, 291)])
    arrow([(354, 291), (362, 291)])
    badge(2, 237, 311)
    badge(3, 345, 311)
    badge(4, 453, 311)

    # the investigation loop (agent mode)
    arrow([(412, 262), (412, 248)])
    note(418, 252, "else")
    d.add(Rect(146, 122, 316, 124, rx=5, ry=5, fillColor=ant_f, strokeColor=ant_l, strokeWidth=1))
    d.add(String(154, 233, "Investigation loop (agent mode)", fontName="Helvetica-Bold", fontSize=8, fillColor=ink))
    d.add(String(154, 222, "Claude chooses what to check, up to 6 turns. Every tool is read-only:",
                 fontName="Helvetica", fontSize=6.8, fillColor=ink))
    for x, l1, l2 in ((154, "search_logs,", "read_log_lines"), (230, "compare_with_", "last_green"),
                      (306, "get_commit_diff,", "recent_commits"), (382, "search_", "cloudtrail")):
        chip(x, 172, 68, 36, l1, l2)
    d.add(String(154, 158, "Tool results are redacted and capped at 6,000 characters.",
                 fontName="Helvetica", fontSize=6.8, fillColor=ink))
    d.add(String(154, 147, "It ends by calling submit_diagnosis. No answer in 6 turns = needs human review.",
                 fontName="Helvetica", fontSize=6.8, fillColor=ink))
    badge(5, 453, 238)

    # outside services the loop talks to
    box(0, 212, 124, 34, "Anthropic API", ["Claude Sonnet 5.5"], ant_f, ant_l)
    box(0, 167, 124, 34, "GitHub API", ["logs, commits, diffs"], gh_f, gh_l)
    box(0, 122, 124, 34, "AWS (optional)", ["read-only role, CloudTrail"], aws_f, aws_l)
    arrow([(146, 229), (124, 229)], both=True)
    arrow([(146, 184), (124, 184)], both=True)
    arrow([(146, 139), (124, 139)], both=True, dashed=True)

    # the result
    box(372, 38, 104, 56, "Diagnosis", ["category, confidence,", "evidence, next step"])
    box(248, 38, 108, 56, "Save record", ["JSON run artifact:", "model, token counts"])
    box(124, 38, 108, 56, "Post to Slack", ["incoming webhook,", "text escaped"], slk_f, slk_l)
    box(0, 38, 108, 56, "On-call engineer", ["checks the evidence,", "decides and acts"], people_f, people_l)
    arrow([(412, 122), (412, 96)])
    arrow([(462, 291), (472, 291), (472, 96)])
    arrow([(372, 66), (356, 66)])
    arrow([(248, 66), (232, 66)])
    arrow([(124, 66), (108, 66)])
    badge(6, 467, 85)
    badge(7, 99, 85)

    # not built
    box(0, 0, 108, 30, "Verdict button", ["not built"], colors.white, colors.HexColor("#8C99AA"), dashed=True)
    arrow([(54, 38), (54, 30)], dashed=True)
    note(116, 11, "records correct / wrong, which the KPIs in section 8 need")
    return d


def main():
    out = Path(__file__).resolve().parent
    pdf = out / "architecture-diagram.pdf"
    inner = architecture_diagram()
    pad = 4
    padded = Drawing(inner.width + 2 * pad, inner.height + 2 * pad)
    group = Group(*inner.contents)
    group.translate(pad, pad)
    padded.add(group)
    renderPDF.drawToFile(padded, str(pdf))
    print(f"wrote {pdf.name}")
    try:
        import pypdfium2
    except ImportError:
        return
    pypdfium2.PdfDocument(str(pdf))[0].render(scale=3).to_pil().save(out / "architecture-diagram.png")
    print("wrote architecture-diagram.png")


if __name__ == "__main__":
    main()
