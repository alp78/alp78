# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools", "brotli", "uharfbuzz"]
# ///
"""Draws the images of the profile README into assets/.

Run with: uv run build/build_profile.py

Text is written as outlines, because an SVG shown by GitHub cannot load a font.
Every image has a light and a dark version, and the wide ones have a version
for phones. The README chooses between them with <picture>.
"""
import base64
import io
import json
from pathlib import Path
from xml.sax.saxutils import escape

import uharfbuzz as hb
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont

HERE = Path(__file__).parent
OUT = HERE.parent / "assets"
WORDMARKS = json.loads((HERE / "marks/wordmarks.json").read_text())

# The colours of peringer.ch, light and dark.
THEMES = {
    "light": dict(ink="#213140", muted="#5e6a75", accent="#12648a", on_accent="#fbfcfd", panel="#e9edf1", line="#909ba5", nuit="#213140"),
    "dark": dict(ink="#dde5ec", muted="#9dabb8", accent="#6fb9dc", on_accent="#121a22", panel="#1c2833", line="#7f8c98", nuit="#283b4d"),
}
PAPER = "#fbfcfd"
NODE = "#6fb9dc"  # the blue of the mark on a dark ground


# Text

def load(name):
    font = TTFont(HERE / f"fonts/{name}.woff2")
    font.flavor = None
    data = io.BytesIO()
    font.save(data)
    return hb.Face(data.getvalue())


FACES = {"display": load("inter-tight"), "body": load("schibsted-grotesk")}
_fonts = {}


def font_for(face, weight):
    if (face, weight) not in _fonts:
        font = hb.Font(FACES[face])
        font.set_variations({"wght": weight})
        _fonts[face, weight] = font
    return _fonts[face, weight]


def shape(value, size, face, weight, tracking):
    font = font_for(face, weight)
    buffer = hb.Buffer()
    buffer.add_str(value)
    buffer.guess_segment_properties()
    hb.shape(font, buffer, {"kern": True, "liga": True})
    scale = size / FACES[face].upem
    x, glyphs = 0.0, []
    for info, pos in zip(buffer.glyph_infos, buffer.glyph_positions):
        if info.codepoint == 0:
            raise ValueError(f"no glyph in {face} for a character of {value!r}")
        glyphs.append((info.codepoint, x + pos.x_offset * scale))
        x += pos.x_advance * scale + tracking * size
    return font, scale, glyphs, x - tracking * size


def measure(value, size, face="display", weight=600, tracking=0.0):
    return shape(value, size, face, weight, tracking)[3]


def text(value, x, y, size, fill, face="display", weight=600, tracking=0.0, opacity=None):
    from fontTools.pens.transformPen import TransformPen

    font, scale, glyphs, _ = shape(value, size, face, weight, tracking)
    pen = SVGPathPen(None, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for glyph, offset in glyphs:
        font.draw_glyph_with_pen(glyph, TransformPen(pen, (scale, 0, 0, -scale, x + offset, y)))
    alpha = f' fill-opacity="{opacity}"' if opacity else ""
    return f'<path fill="{fill}"{alpha} d="{pen.getCommands()}"/>'


def wrap(value, width, size, **style):
    lines, line = [], ""
    for word in value.split():
        trial = f"{line} {word}".strip()
        if line and measure(trial, size, **style) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return [*lines, line]


# Shapes

def rect(x, y, w, h, r, fill, extra=""):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" fill="{fill}"{" " + extra if extra else ""}/>'


def outline(w, h, r, stroke, opacity=1.0):
    return f'<rect x=".5" y=".5" width="{w - 1:g}" height="{h - 1:g}" rx="{r - .5:g}" fill="none" stroke="{stroke}" stroke-opacity="{opacity}"/>'


def picture(path, x, y, w, h, extra=""):
    kind = {".svg": "svg+xml", ".png": "png", ".webp": "webp"}[path.suffix]
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<image x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}"{" " + extra if extra else ""} href="data:image/{kind};base64,{data}"/>'


def mark(x, y, size, ink, node):
    """The P of PERINGER: six blocks and a node on a 100-unit box."""
    blocks = [(8, 8, 22, 6), (8, 39, 22, 6), (8, 70, 22, 6), (37, 8, 55, 11), (70, 39, 22, 6), (37, 70, 22, 6)]
    body = "".join(rect(bx, by, bw, 22, r, ink) for bx, by, bw, r in blocks)
    return f'<g transform="translate({x:g} {y:g}) scale({size / 100:g})">{body}<circle cx="48" cy="50" r="10" fill="{node}"/></g>'


def flag(x, y, size):
    u = size / 32
    return (rect(x, y, size, size, size * .16, "#da291c")
            + f'<path fill="#fff" d="M{x + 13 * u:g} {y + 6 * u:g}h{6 * u:g}v{7 * u:g}h{7 * u:g}v{6 * u:g}h{-7 * u:g}v{7 * u:g}h{-6 * u:g}v{-7 * u:g}h{-7 * u:g}v{-6 * u:g}h{7 * u:g}z"/>')


def save(name, w, h, label, body, defs="", side=0, below=0):
    """`side` and `below` are transparent margins: GitHub leaves no other way to space images."""
    OUT.mkdir(exist_ok=True)
    head = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-side:g} 0 {w + 2 * side:g} {h + below:g}" width="{w + 2 * side:g}" height="{h + below:g}" role="img" aria-label="{escape(label, {chr(34): "&quot;"})}">'
    (OUT / f"{name}.svg").write_text(f"{head}{'<defs>' + defs + '</defs>' if defs else ''}{body}</svg>\n")


# Banner

def banner(theme, narrow):
    c = THEMES[theme]
    w, h = (400, 330) if narrow else (846, 268)
    pad = 28 if narrow else 44
    # The cells of the mark as a texture, fading from the top as on the site.
    defs = (f'<pattern id="cells" width="31" height="31" patternUnits="userSpaceOnUse">{rect(4.5, 4.5, 22, 22, 6, PAPER, "fill-opacity=" + chr(34) + ".05" + chr(34))}</pattern>'
            '<radialGradient id="fade" cx=".5" cy="0" r="1"><stop offset=".3" stop-color="#fff"/><stop offset=".95" stop-color="#fff" stop-opacity="0"/></radialGradient>'
            f'<mask id="top"><rect width="{w}" height="{h}" fill="url(#fade)"/></mask>')
    body = rect(0, 0, w, h, 24, c["nuit"]) + f'<rect width="{w}" height="{h}" rx="24" fill="url(#cells)" mask="url(#top)"/>'

    region = "French-speaking Switzerland"
    top = pad - 4
    label = measure(region, 14, weight=500)
    body += rect(pad, top, 12 + 14 + 9 + label + 15, 32, 16, PAPER, 'fill-opacity=".1"') + flag(pad + 12, top + 9, 14)
    body += text(region, pad + 35, top + 21, 14, PAPER, weight=500)

    size, step = (39, 43) if narrow else (47, 52)
    lines = ["Data,", "applications,", "cloud and AI"] if narrow else ["Data, applications,", "cloud and AI"]
    y = top + 32 + (52 if narrow else 58)
    for i, line in enumerate(lines):
        body += text(line, pad - 2, y + i * step, size, PAPER, tracking=-.02)

    cap = 15
    scale = cap / 58  # the capitals of the drawn wordmark are 58 units high
    word = f'<path fill="{PAPER}" fill-rule="evenodd" transform="translate({{x:.2f}} {{y:.2f}}) scale({scale:.4f})" d="{WORDMARKS["peringer"]["d"]}"/>'
    base = h - pad + 2
    body += word.format(x=pad - 26 * scale, y=base - 97 * scale)
    if narrow:
        body += mark(w - pad - 82, h - pad - 78, 88, PAPER, NODE)
    else:
        body += mark(w - pad - 172, (h - 184) / 2, 184, PAPER, NODE)
    save(f"banner{'-narrow' if narrow else ''}-{theme}", w, h, "PERINGER, data, applications, cloud and AI in French-speaking Switzerland", body, defs, side=3)


# Buttons

def button(theme, name, label, filled=False):
    c = THEMES[theme]
    w, h = round(measure(label, 15) + 40), 40
    if filled:
        body = rect(0, 0, w, h, 20, c["accent"])
    else:
        body = outline(w, h, 20, c["line"])
    body += text(label, 20, 25.4, 15, c["on_accent"] if filled else c["ink"])
    save(f"button-{name}-{theme}", w, h, label, body)


# Application cards

CARD_W, CARD_H, PAD = 415, 336, 24
SHOT_Y, SHOT_W = 178, CARD_W - 2 * PAD
SHOT_H = CARD_H - SHOT_Y

APPS = {
    "quantx": dict(ground="#0b0c10", ink="#f5f6f8", accent="#8f7bff", inset=3, name="QuantX",
                   line="AI-powered automated trading system for the US stock market", systems="Windows, macOS and Linux"),
    "corpusdock": dict(ground="#0e3a43", ink="#f2f6f5", accent="#ffc83d", inset=5, name="CorpusDock",
                       line="Your documents, consulted by AI that cites its sources", systems="Windows, macOS and Linux"),
    "arpenteur": dict(ground="#6e1c1c", ink="#f6f1e8", accent="#d9a441", inset=8, name="Arpenteur",
                      line="Prospecting and client management for the Swiss market", systems="Windows, macOS and Linux"),
    "limen": dict(ground="#22334f", ink="#f0ede6", accent="#a68a64", name="Limen",
                  line="Handover records for homes in Switzerland, signed on one phone", systems="Android and iPhone, in closed testing"),
}


def app_mark(app, ink, accent):
    if app == "arpenteur":
        return (f'<path d="M60 8v14" stroke="{ink}" stroke-width="11" stroke-linecap="round"/><path d="M55 27 66 31 33 104 22 112 24 99Z" fill="{ink}"/>'
                f'<path d="M65 27 54 31 87 104 98 112 96 99Z" fill="{ink}"/><path d="M43 74Q60 84 77 74" fill="none" stroke="{ink}" stroke-width="8"/><circle cx="60" cy="28" r="9.5" fill="{accent}"/>', "")
    if app == "corpusdock":
        return (f'<path d="M46 14H20V106H46M74 14H100V45M100 75V106H74" fill="none" stroke="{ink}" stroke-width="13"/>'
                f'<path d="M40 38H80M40 82H64" stroke="{ink}" stroke-width="9"/><path d="M40 60H118" stroke="{accent}" stroke-width="15"/>', "")
    gap = ('<mask id="gap" maskUnits="userSpaceOnUse" x="0" y="0" width="64" height="64"><rect width="64" height="64" fill="#fff"/>'
           '<path d="M33 51H45V39H59" fill="none" stroke="#000" stroke-width="15.5" stroke-linecap="round" stroke-linejoin="round"/></mask>')
    return (f'<g transform="scale(1.875)" fill="none" stroke-linecap="round" stroke-linejoin="round"><circle cx="28" cy="32" r="19" stroke="{ink}" stroke-width="9" mask="url(#gap)"/>'
            f'<path d="M33 51H45V39H57" stroke="{accent}" stroke-width="8"/></g>', gap)


def card_picture(app, a):
    clip = f'<clipPath id="shot"><path d="M{PAD} {CARD_H}V{SHOT_Y + 12}a12 12 0 0 1 12-12h{SHOT_W - 24}a12 12 0 0 1 12 12V{CARD_H}z"/></clipPath>'
    if app == "corpusdock":
        paper, ink = "#f2f6f5", "#0c2a31"
        question = "How often is the backup tested?"
        qw = measure(question, 14, "body", 500) + 32
        body = rect(PAD + SHOT_W - qw, SHOT_Y - 4, qw, 36, 14, "#1d5562") + text(question, PAD + SHOT_W - qw + 16, SHOT_Y + 19, 14, a["ink"], "body", 500)
        y = SHOT_Y + 44
        body += f'<path fill="{paper}" d="M{PAD} {CARD_H}V{y + 14}a14 14 0 0 1 14-14h{SHOT_W - 28}a14 14 0 0 1 14 14V{CARD_H}z"/>'
        body += text("The procedure applies to every site.", PAD + 18, y + 29, 14, ink, "body", 450)
        cited = "The backup is tested every quarter."
        body += rect(PAD + 13, y + 38, measure(cited, 14, "body", 600) + 10, 22, 3, a["accent"]) + text(cited, PAD + 18, y + 54, 14, ink, "body", 600)
        body += f'<path d="M{PAD + 18} {y + 72}H{PAD + SHOT_W - 18}" stroke="#c5d3d2"/>'
        body += text("[1] backup.txt, lines 1 to 3", PAD + 18, y + 95, 13, ink, "body", 600)
        return body, ""
    if app == "limen":
        gap = 11
        w = (SHOT_W - 2 * gap) / 3
        defs, body = "", ""
        for i in range(3):
            x = PAD + i * (w + gap)
            defs += f'<clipPath id="phone{i}"><path d="M{x:g} {CARD_H}V{SHOT_Y + 12}a12 12 0 0 1 12-12h{w - 24:g}a12 12 0 0 1 12 12V{CARD_H}z"/></clipPath>'
            body += picture(HERE / f"screenshots/limen-{i + 1}.webp", x, SHOT_Y, w, w * 500 / 360, f'clip-path="url(#phone{i})"')
            body += f'<path fill="none" stroke="{a["ink"]}" stroke-opacity=".3" d="M{x:g} {CARD_H}V{SHOT_Y + 12}a12 12 0 0 1 12-12h{w - 24:g}a12 12 0 0 1 12 12V{CARD_H}"/>'
        return body, defs
    body = picture(HERE / f"screenshots/{app}.webp", PAD, SHOT_Y, SHOT_W, SHOT_H, 'preserveAspectRatio="xMidYMin slice" clip-path="url(#shot)"')
    body += f'<path fill="none" stroke="{a["ink"]}" stroke-opacity=".22" d="M{PAD} {CARD_H}V{SHOT_Y + 12}a12 12 0 0 1 12-12h{SHOT_W - 24}a12 12 0 0 1 12 12V{CARD_H}"/>'
    return body, clip


def card(app):
    a = APPS[app]
    defs = f'<clipPath id="card"><rect width="{CARD_W}" height="{CARD_H}" rx="22"/></clipPath>'
    body = rect(0, 0, CARD_W, CARD_H, 0, a["ground"])
    if app == "limen":
        body += picture(HERE / "marks/limen.webp", PAD, 22, 44, 44) + text("Limen", PAD + 56, 53, 25, a["ink"], weight=700)
    else:
        drawing, extra = app_mark(app, a["ink"], a["accent"])
        defs += extra
        word = WORDMARKS[app]
        s = 46 / word["cap"]
        body += f'<g transform="translate({PAD - a["inset"]} 22) scale(.3667)">{drawing}<path fill="{a["ink"]}" transform="translate(144 83) scale({s:.4f})" d="{word["d"]}"/>'
        if word["accent"]:
            body += f'<path fill="{a["accent"]}" transform="translate(144 83) scale({s:.4f})" d="{word["accent"]}"/>'
        body += "</g>"
    ax, ay = CARD_W - PAD - 15, 44
    body += f'<circle cx="{ax}" cy="{ay}" r="15" fill="{a["ink"]}" fill-opacity=".12"/><path d="M{ax - 4.5} {ay + 4.5}l9-9m-7 0h7v7" fill="none" stroke="{a["ink"]}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'
    for i, line in enumerate(wrap(a["line"], SHOT_W, 18, weight=600)):
        body += text(line, PAD, 97 + i * 23, 18, a["ink"])
    body += text(a["systems"], PAD, 153, 14, a["ink"], "body", 450, opacity=.78)
    shot, extra = card_picture(app, a)
    save(f"app-{app}", CARD_W, CARD_H, f'{a["name"]}: {a["line"]}', f'<g clip-path="url(#card)">{body}{shot}</g>' + outline(CARD_W, CARD_H, 22, a["ink"], .16), defs + extra, side=3, below=4)


# Technologies

STACK = [
    ("Cloud and infrastructure", [("azure.svg", "Azure"), ("gcp.svg", "GCP"), ("terraform.svg", "Terraform"), ("docker.svg", "Docker")]),
    ("Data", [("sql-server.svg", "SQL Server"), ("postgresql.svg", "PostgreSQL"), ("bigquery.svg", "BigQuery"), ("dbt.png", "dbt")]),
    ("Programming", [("dotnet.svg", ".NET"), ("python.svg", "Python"), ("kotlin.svg", "Kotlin"), ("swift.svg", "Swift")]),
    ("AI", [("claude-code.svg", "Claude Code"), ("mcp.svg", "MCP"), ("langchain.svg", "LangChain"), ("vertex-ai.svg", "Vertex AI")]),
]


def stack(theme, narrow):
    c = THEMES[theme]
    columns, w, gap = (2, 400, 10) if narrow else (4, 846, 14)
    pw = (w - gap * (columns - 1)) / columns
    ph = 238
    rows = len(STACK) // columns
    h = rows * ph + (rows - 1) * gap
    pad = 18
    body = ""
    for i, (title, items) in enumerate(STACK):
        x, y = (i % columns) * (pw + gap), (i // columns) * (ph + gap)
        body += rect(x, y, pw, ph, 22, c["panel"]) + text(title, x + pad, y + 32, 14.5, c["accent"])
        for j, (logo, name) in enumerate(items):
            ty = y + 48 + j * 44
            body += rect(x + pad, ty, 34, 34, 34 * 6 / 22, "#fff", f'stroke="{c["line"]}" stroke-opacity=".4"')
            body += picture(HERE / "logos" / logo, x + pad + 6, ty + 6, 22, 22)
            body += text(name, x + pad + 45, ty + 22.5, 16, c["ink"], weight=500)
    names = "; ".join(f"{title}: {', '.join(n for _, n in items)}" for title, items in STACK)
    save(f"technologies{'-narrow' if narrow else ''}-{theme}", w, h, names, body, side=3)


if __name__ == "__main__":
    for theme in THEMES:
        for narrow in (False, True):
            banner(theme, narrow)
            stack(theme, narrow)
        button(theme, "site", "peringer.ch", filled=True)
        button(theme, "apps", "Applications")
        button(theme, "lab", "AI lab")
        button(theme, "contact", "Ask for a first conversation")
    for app in APPS:
        card(app)
    for file in sorted(OUT.glob("*.svg")):
        print(f"{file.stat().st_size / 1024:7.1f} KB  {file.name}")
