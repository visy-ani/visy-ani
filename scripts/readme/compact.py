"""Compact blocks for the half-length README. Same palette, fonts and frames as the Loki Codex design.

Every function returns (svg_with_live_text, height). Text is outlined later by build.py.
"""
import math, re

from blocks import esc, wrap_text, short_num, initials, GREEN, GOLD

INK, MUTED, LINE, PANEL, CHIP = "#E8ECE7", "#858D88", "#29332D", "#101715", "#151D19"
NS = 'xmlns="http://www.w3.org/2000/svg"'


def mono_w(text, size, ls=0):
    return len(text) * (0.6 * size + ls)


def clip(measure, kind, size, weight, text, width):
    if measure(kind, size, weight, text) <= width:
        return text
    while text and measure(kind, size, weight, text + "\u2026") > width:
        text = text[:-1]
    return text.rstrip(" ,.:;-") + "\u2026"


def fit_size(measure, kind, size, weight, text, width, floor):
    while size > floor and measure(kind, size, weight, text) > width:
        size -= 0.5
    return size


def arrow(cx, cy, r=13, color=GREEN):
    d = r * 0.4
    return (f'<circle cx="{cx:g}" cy="{cy:g}" r="{r}" fill="{CHIP}" stroke="{color}"></circle>'
            f'<path d="M{cx - d:g} {cy + d:g} L{cx + d:g} {cy - d:g} M{cx - d + 4:g} {cy - d:g} H{cx + d:g} V{cy - d + 4:g}" '
            f'fill="none" stroke="{color}" stroke-width="1.5" stroke-linecap="round"></path>')


# ---------------------------------------------------------------- now: Maximem, one compact card
def maximem_card(src_svg, measure):
    """Keeps the source card's tree graphic, scaled into the right side; text tightened on the left."""
    H = 188
    line2 = "The layer that lets agents remember."
    x2 = 40 + measure("sg", 15, 400, line2) + 14
    body = (f'<rect x=".5" y=".5" width="879" height="{H - 1}" rx="16" fill="{PANEL}" stroke="{LINE}"></rect>'
            f'<circle cx="46" cy="38" r="4" fill="{GREEN}" filter="url(#fGlow)"></circle>'
            f'<text class="jb" x="60" y="42" font-size="12" letter-spacing="4" fill="{GREEN}">NOW · BUILDING</text>'
            f'<text class="sg" x="40" y="92" font-size="44" font-weight="700" fill="{INK}" letter-spacing="-1">Maximem <tspan fill="{GREEN}">AI</tspan></text>'
            f'<text class="cg" x="40" y="126" font-size="26" font-weight="600" fill="{GOLD}">Founding Engineer</text>'
            f'<text class="sg" x="40" y="154" font-size="15" fill="{INK}">AI infrastructure and memory systems for AI agents.</text>'
            f'<text class="sg" x="40" y="174" font-size="15" fill="{MUTED}">{line2}</text>'
            f'<text class="jb" x="{x2:g}" y="174" font-size="13" fill="{GREEN}">maximem.ai ↗</text>')
    return (f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" '
            f'aria-label="Now building: Maximem AI, Founding Engineer. AI infrastructure and memory systems for AI agents.">{body}</svg>'), H


# ---------------------------------------------------------------- work: three tiles per row
def work_tiles(projects, handle, measure):
    """Six 288-wide tiles, one height for all. Returns [(svg, height)]."""
    inner = 244
    built = []
    for n, p in enumerate(projects, 1):
        size = fit_size(measure, "sg", 19, 700, p["title"], 200, 15)
        lines = wrap_text(" ".join(p["lines"]), inner, measure, "sg", 12.5)
        tags, x = [], 22
        for t in p["tags"]:
            w = math.ceil(mono_w(t, 9.5, 1) + 14)
            if x + w > 22 + inner:
                break
            tags.append((x, w, t)); x += w + 6
        built.append((n, p, size, lines, tags))
    H = max(86 + 18 * len(l) + 34 for _, _, _, l, _ in built)
    out = []
    for n, p, size, lines, tags in built:
        private = p.get("private", False)
        ty = H - 34
        body = (f'<rect x=".5" y=".5" width="287" height="{H - 1}" rx="14" fill="{PANEL}" stroke="{LINE}"></rect>'
                f'<text class="jb" x="22" y="32" font-size="11" letter-spacing="2" fill="{GOLD}">{n:02d}{"  ·  PRIVATE" if private else ""}</text>'
                + ("" if private else arrow(260, 30))
                + f'<text class="sg" x="22" y="64" font-size="{size:g}" font-weight="700" fill="{INK}">{esc(p["title"])}</text>'
                + "".join(f'<text class="sg" x="22" y="{88 + 18 * i}" font-size="12.5" fill="{MUTED}">{esc(l)}</text>' for i, l in enumerate(lines))
                + '<g class="jb" font-size="9.5" letter-spacing="1" fill="' + GREEN + '">'
                + "".join(f'<rect x="{x}" y="{ty}" width="{w}" height="20" rx="5" fill="none" stroke="#1E5B40"></rect><text x="{x + 7}" y="{ty + 14}">{esc(t)}</text>' for x, w, t in tags)
                + "</g>")
        label = f'{p["title"]}. {" ".join(p["lines"])} {", ".join(p["tags"]).title()}.'
        out.append((f'<svg {NS} width="288" height="{H}" viewBox="0 0 288 {H}" role="img" aria-label="{esc(label)}">{body}</svg>', H))
    return out


# ---------------------------------------------------------------- arsenal: two columns of labelled lines
def arsenal_panel(groups, measure):
    colw, top_pad, gap = 392, 30, 16
    blocks_ = []
    for g in groups:
        color = GOLD if g.get("accent") == "gold" else GREEN
        lines = wrap_text("  ·  ".join(n for _, n in g["items"]), colw, measure, "sg", 13.5)
        blocks_.append((g["label"], color, lines, 20 + 20 * len(lines)))
    cols, heights = [[], []], [0, 0]
    for b in blocks_:                                   # keep config order, fill the shorter column
        i = 0 if heights[0] <= heights[1] else 1
        cols[i].append(b); heights[i] += b[3] + gap
    H = max(heights) - gap + 2 * top_pad - 6
    body = f'<rect x=".5" y=".5" width="879" height="{H - 1}" rx="14" fill="{PANEL}" stroke="{LINE}"></rect>'
    body += f'<path d="M440 24 V{H - 24}" stroke="{LINE}" stroke-opacity=".7"></path>'
    for ci, col in enumerate(cols):
        x, y = (28, 468)[ci], top_pad
        for k, (label, color, lines, h) in enumerate(col):
            body += f'<text class="jb" x="{x}" y="{y + 6}" font-size="10.5" letter-spacing="3" fill="{color}">{esc(label)}</text>'
            body += "".join(f'<text class="sg" x="{x}" y="{y + 28 + 20 * i}" font-size="13.5" fill="{INK}">{esc(l)}</text>' for i, l in enumerate(lines))
            y += h + gap
            if k < len(col) - 1:
                body += f'<path d="M{x} {y - gap / 2 - 2:g} H{x + colw}" stroke="{LINE}" stroke-opacity=".7"></path>'
    names = "; ".join(f'{g["label"].title()}: {", ".join(n for _, n in g["items"])}' for g in groups)
    return f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" aria-label="{esc("Tech stack. " + names)}">{body}</svg>', H


# ---------------------------------------------------------------- writing: one slim row per article
def article_slim(n, a, measure):
    H, divx, rx = 118, 372, 396
    title = wrap_text(a["title"], 312, measure, "sg", 18, 700)[:2]
    claps = f'{a["claps"]} CLAPS' if a.get("claps") is not None else ""
    body = (f'<rect x=".5" y=".5" width="879" height="{H - 1}" rx="14" fill="{PANEL}" stroke="{LINE}"></rect>'
            f'<text class="jb" x="24" y="34" font-size="11" letter-spacing="2" fill="{GOLD}">W·{n:02d}</text>')
    if claps:
        w = math.ceil(mono_w(claps, 9.5, 1) + 14)
        body += (f'<g class="jb" font-size="9.5" letter-spacing="1" fill="{GREEN}"><rect x="68" y="20" width="{w}" height="20" rx="5" fill="none" stroke="#1E5B40"></rect>'
                 f'<text x="75" y="34">{claps}</text></g>')
    body += "".join(f'<text class="sg" x="24" y="{66 + 23 * i}" font-size="18" font-weight="700" fill="{INK}">{esc(l)}</text>' for i, l in enumerate(title))
    body += f'<path d="M{divx} 22 V{H - 22}" stroke="{LINE}"></path>'
    defs = ""
    v = a["voices"][0]
    p = v["person"]
    kind = "COMMENT" if v["kind"] == "comment" else "CLAPPED BY"
    body += f'<text class="jb" x="{rx}" y="34" font-size="9" letter-spacing="2" fill="{GOLD}">{kind}</text>'
    if v["kind"] == "comment":
        q = "\u201c" + v["quote"] + "\u201d"
        qs = fit_size(measure, "cg", 21, 500, q, 820 - rx, 15)
        q = clip(measure, "cg", qs, 500, q, 820 - rx)
        body += f'<text class="cg" x="{rx}" y="62" font-size="{qs:g}" font-weight="500" fill="{INK}">{esc(q)}</text>'
        R, cy = 13, 88
    else:
        R, cy = 17, 72
    cx = rx + R
    ring = GOLD if v["kind"] == "clapped" else GREEN
    if p.get("avatar"):
        defs = f'<clipPath id="as{n}"><circle cx="{cx}" cy="{cy}" r="{R}"></circle></clipPath>'
        body += (f'<image x="{cx - R}" y="{cy - R}" width="{2 * R}" height="{2 * R}" preserveAspectRatio="xMidYMid slice" clip-path="url(#as{n})" href="data:image/jpeg;base64,{p["avatar"]}"></image>'
                 f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{ring}" stroke-width="1.5"></circle>')
    else:
        body += (f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{CHIP}" stroke="{ring}"></circle>'
                 f'<text class="jb" x="{cx}" y="{cy + 4}" font-size="10" font-weight="700" fill="{ring}" text-anchor="middle">{esc(initials(p["name"]))}</text>')
    nx = cx + R + 10
    stats = [s.lstrip("*") for s in p.get("stats", [])]
    gold = any(s.startswith("*") for s in p.get("stats", []))
    if v["kind"] == "comment":
        body += f'<text class="sg" x="{nx}" y="{cy - 2}" font-size="13.5" font-weight="600" fill="{INK}">{esc(p["name"])}</text>'
        st = clip(measure, "sg", 11.5, 400, "  ·  ".join(stats), 850 - nx)
        body += f'<text class="sg" x="{nx}" y="{cy + 14}" font-size="11.5" fill="{GOLD if gold else MUTED}">{esc(st)}</text>'
    else:
        body += f'<text class="sg" x="{nx}" y="{cy - 2}" font-size="14.5" font-weight="600" fill="{INK}">{esc(p["name"])}</text>'
        body += f'<text class="sg" x="{nx}" y="{cy + 15}" font-size="12" fill="{GOLD if gold else MUTED}">{esc("  ·  ".join(stats))}</text>'
    body += arrow(840, 32)
    said = f'Comment from {p["name"]}: {v["quote"]}.' if v["kind"] == "comment" else f'Clapped by {p["name"]}.'
    label = f'{a["title"]}. ' + (f'{a["claps"]} claps. ' if claps else "") + said
    return f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" aria-label="{esc(label)}"><defs>{defs}</defs>{body}</svg>', H


# ---------------------------------------------------------------- open source: one stats strip + three tiles per row
def os_strip(prs, repos, stars, home_prs, home_label, issues):
    H = 72
    cells = [(str(prs), "MERGED PRS", GREEN), (str(repos), "PROJECTS", GOLD)]
    cw = 880 / len(cells)
    body = f'<rect x=".5" y=".5" width="879" height="{H - 1}" rx="14" fill="{PANEL}" stroke="{LINE}"></rect>'
    for i, (num, label, color) in enumerate(cells):
        x = cw * i + cw / 2
        if i:
            body += f'<path d="M{cw * i:g} 18 V{H - 18}" stroke="{LINE}"></path>'
        body += (f'<text class="sg" x="{x:g}" y="38" font-size="28" font-weight="700" fill="{color}" text-anchor="middle">{esc(num)}</text>'
                 f'<text class="jb" x="{x:g}" y="56" font-size="9.5" letter-spacing="2" fill="{MUTED}" text-anchor="middle">{esc(label)}</text>')
    label = f"{prs} pull requests merged into {repos} public projects with {short_num(stars)} combined stars."
    return f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" aria-label="{esc(label)}">{body}</svg>', H


def os_tile(r, measure):
    H = 72
    owner, name = r["repo"].split("/", 1)
    if name.lower() in ("docs", "documentation", "website", "site", "examples", "cookbook", "awesome"):
        name = f"{owner}/{name}"
    stars = f'{short_num(r["stars"])} STARS' if r["stars"] else ""
    sw = mono_w(stars, 9.5, 1)
    size = fit_size(measure, "sg", 15, 700, name, 244 - sw - 10, 11)
    first = (r["prs"] or r["issue_list"])[0]
    count = (f'{len(r["prs"])} MERGED' if len(r["prs"]) > 1 else "MERGED") if r["prs"] else "ISSUE FIXED"
    if r["prs"] and r["issues"]:
        count += f' +{r["issues"]} ISSUE' + ("S" if r["issues"] > 1 else "")
    cwid = mono_w(count, 9.5, 1)
    title = clip(measure, "sg", 12, 400, f'#{first["number"]} {first["title"]}', 248 - cwid - 8)
    body = (f'<rect x=".5" y=".5" width="287" height="{H - 1}" rx="12" fill="{PANEL}" stroke="{LINE}"></rect>'
            f'<text class="sg" x="18" y="31" font-size="{size:g}" font-weight="700" fill="{INK}">{esc(name)}</text>'
            f'<text class="jb" x="270" y="30" font-size="9.5" letter-spacing="1" fill="{GOLD}" text-anchor="end">{stars}</text>'
            f'<text class="jb" x="18" y="53" font-size="9.5" letter-spacing="1" fill="{GREEN}">{count}</text>'
            f'<text class="sg" x="{18 + cwid + 8:g}" y="53" font-size="12" fill="{MUTED}">{esc(title)}</text>')
    label = f'{r["repo"]}. {count.title()}. {first["title"]}.'
    return f'<svg {NS} width="288" height="{H}" viewBox="0 0 288 {H}" role="img" aria-label="{esc(label)}">{body}</svg>', H


def os_all_tile(handle):
    H = 72
    body = (f'<rect x=".5" y=".5" width="287" height="{H - 1}" rx="12" fill="#0D1311" stroke="{LINE}" stroke-dasharray="4 4"></rect>'
            f'<text class="sg" x="18" y="31" font-size="15" font-weight="700" fill="{INK}">Every merged PR</text>'
            f'<text class="jb" x="18" y="53" font-size="9.5" letter-spacing="1" fill="{MUTED}">LIVE LIST ON GITHUB</text>' + arrow(256, 36, 12, GOLD))
    return f'<svg {NS} width="288" height="{H}" viewBox="0 0 288 {H}" role="img" aria-label="Every merged pull request, live on GitHub.">{body}</svg>', H


# ---------------------------------------------------------------- footer, shorter
def footer_slim():
    H = 74
    body = (f'<rect x="0" y="14" width="880" height="2" fill="url(#gBif)"></rect>'
            f'<path d="M440 6 l9 9 l-9 9 l-9 -9 z" fill="#080B0D" stroke="{GOLD}" stroke-width="1.5"></path>'
            f'<text class="rn" x="440" y="52" font-size="24" letter-spacing="12" text-anchor="middle" fill="{GOLD}">ᛚᛟᚲᛁ</text>'
            f'<text class="jb" x="440" y="70" font-size="10.5" letter-spacing="4" text-anchor="middle" fill="{MUTED}">CHAOS / CREATION  ·  ANISH YADAV  ·  BENGALURU</text>')
    return f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" aria-label="Chaos slash creation. Anish Yadav, Bengaluru.">{body}</svg>', H


# ---------------------------------------------------------------- hero: text only, centred
def hero_text(measure):
    """Every run is placed at an explicit x so the line centres the same in every renderer."""
    C = 440

    def run_w(kind, size, weight, text, ls=0):
        if kind == "jb":
            return mono_w(text, size, ls)
        return measure(kind, size, weight, text) + ls * len(text)

    def centred(y, runs, gap=0):
        """runs: [(kind, size, weight, fill, text, ls, dx_before)]"""
        total = sum(run_w(k, sz, w, t, ls) + dx for k, sz, w, _, t, ls, dx in runs)
        x, out = C - total / 2, ""
        for k, sz, w, fill, t, ls, dx in runs:
            x += dx
            wt = f' font-weight="{w}"' if w != 400 else ""
            lsa = f' letter-spacing="{ls:g}"' if ls else ""
            out += f'<text class="{k}" x="{x:.2f}" y="{y}" font-size="{sz:g}"{wt}{lsa} fill="{fill}">{esc(t)}</text>'
            x += run_w(k, sz, w, t, ls)
        return out

    body = centred(50, [("jb", 11, 400, MUTED, "// FILE: ", 3, 0), ("jb", 11, 400, GOLD, "anish.codex", 3, 0)])
    body += centred(114, [("sg", 50, 700, INK, "ANISH", 2, 0), ("sg", 50, 700, GREEN, "YADAV", 2, 22)])
    tag = [("cg", 62, 600, GOLD, "designer", 0, 0), ("sg", 20, 400, MUTED, "by instinct.", 0, 12),
           ("sg", 46, 700, GREEN, "engineer", -1, 40), ("sg", 20, 400, MUTED, "by curiosity.", 0, 12)]
    if sum(run_w(k, sz, w, t, ls) + dx for k, sz, w, _, t, ls, dx in tag) <= 780:
        body += centred(190, tag); y = 222
    else:
        body += centred(176, tag[:2]) + centred(228, [tag[2][:6] + (0,), tag[3]]); y = 250
    body += f'<rect x="{C - 220}" y="{y}" width="440" height="2" fill="url(#gBif)"></rect>'
    body += centred(y + 32, [("jb", 12, 400, INK, "FOUNDING ENGINEER @ ", 2, 0), ("jb", 12, 400, GREEN, "MAXIMEM AI", 2, 0),
                             ("jb", 12, 400, INK, "· DESIGNER · BUILDER", 2, mono_w(" ", 12, 2))])
    H = y + 56
    head = (f'<rect width="880" height="{H}" rx="14" fill="url(#gPanel)" stroke="{LINE}"></rect>'
            f'<ellipse cx="440" cy="{H / 2:g}" rx="420" ry="{H / 2:g}" fill="url(#rEm)" opacity=".55"></ellipse>')
    return (f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" '
            f'aria-label="Anish Yadav. Designer by instinct. Engineer by curiosity. Founding Engineer at Maximem AI, designer, builder.">{head}{body}</svg>'), H


# ---------------------------------------------------------------- identity: aspect cards, tightened
def aspect_tight(src):
    """Source aspect card without its illustration or top edge, moved up so the text fills the card."""
    src = re.sub(r'<rect x="24" y="0" width="\d+" height="2" fill="#B6F36A"></rect>', "", src)
    src = src[:src.rindex("</text>") + len("</text>")] + "</svg>"
    ymap = {"44": "40", "42": "38", "94": "86", "128": "116", "148": "135", "166": "153"}
    src = re.sub(r'(<text[^>]*? y=")(\d+)(")', lambda m: m.group(1) + ymap.get(m.group(2), m.group(2)) + m.group(3), src)
    H = 176
    src = src.replace('height="200" viewBox="0 0 288 200"', f'height="{H}" viewBox="0 0 288 {H}"').replace('height="199" rx="14"', f'height="{H - 1}" rx="14"')
    return src, H


# ---------------------------------------------------------------- now: Maximem, two balanced columns
def maximem_split():
    H = 168
    body = (f'<rect x=".5" y=".5" width="879" height="{H - 1}" rx="16" fill="{PANEL}" stroke="{LINE}"></rect>'
            f'<ellipse cx="660" cy="{H / 2:g}" rx="300" ry="{H:g}" fill="url(#rEm)" opacity=".5"></ellipse>'
            f'<circle cx="46" cy="42" r="4" fill="{GREEN}" filter="url(#fGlow)"></circle>'
            f'<text class="jb" x="60" y="46" font-size="12" letter-spacing="4" fill="{GREEN}">NOW · BUILDING</text>'
            f'<text class="sg" x="40" y="100" font-size="46" font-weight="700" fill="{INK}" letter-spacing="-1">Maximem <tspan fill="{GREEN}">AI</tspan></text>'
            f'<text class="cg" x="40" y="136" font-size="27" font-weight="600" fill="{GOLD}">Founding Engineer</text>'
            f'<path d="M452 30 V{H - 30}" stroke="{LINE}"></path>'
            f'<text class="sg" x="484" y="62" font-size="18" fill="{INK}">AI infrastructure and memory</text>'
            f'<text class="sg" x="484" y="88" font-size="18" fill="{INK}">systems for AI agents.</text>'
            f'<text class="sg" x="484" y="116" font-size="15" fill="{MUTED}">The layer that lets agents remember.</text>'
            f'<text class="jb" x="484" y="142" font-size="13" fill="{GREEN}">maximem.ai ↗</text>')
    return (f'<svg {NS} width="880" height="{H}" viewBox="0 0 880 {H}" role="img" '
            f'aria-label="Now building: Maximem AI, Founding Engineer. AI infrastructure and memory systems for AI agents.">{body}</svg>'), H
