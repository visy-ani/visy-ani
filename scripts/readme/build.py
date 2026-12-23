#!/usr/bin/env python3
"""
Builds the profile README from the "Loki Codex" design.

  python3 scripts/readme/build.py             # rebuild images + README.md (uses cached stats.json)
  python3 scripts/readme/build.py --refresh   # also re-fetch contribution stats via `gh`

How it works
  * src/*.svg        the design, one block per file (text is still live <text> here)
  * this script      stitches blocks into section images, then converts every glyph to a vector
                     path (positions come from Chrome's own text layout, outlines from the fonts in
                     fonts/), so the SVGs look identical anywhere - GitHub strips web fonts from images.
  * assets/readme/   the generated images the README points at
  * config.json      handle + every link

Needs: Python 3 with fontTools + brotli, Google Chrome (macOS path below, or set CHROME), and `gh` for --refresh.
"""
import base64, hashlib, html, json, os, re, subprocess, sys, tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SRC, FONTS, OUT = HERE / "src", HERE / "fonts", ROOT / "assets" / "readme"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")   # CI sets CHROME
NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)

W, GAP = 880, 14                      # design canvas width / vertical gap between sections
ROW_PAD, GRID_PAD = 8, 2          # transparent bottom pad per image (see build_images.add)
CFG = json.loads((HERE / "config.json").read_text())
FILE = {}                      # image name -> content-hashed file stem (filled in main); busts GitHub's image cache
sys.path.insert(0, str(HERE))
import blocks
import compact

# ---------------------------------------------------------------- measured HTML layout (nav + footer links)
# The design draws these two rows as HTML, so they were measured in Chrome (x relative to the 880px column).
NAV_ITEMS = [("now", "now"), ("work", "work"), ("arsenal", "arsenal"), ("writing", "writing"),
             ("opensource", "open source"), ("proof", "proof")]          # (anchor, shown)
_NAV_W = [8.2 * len(t) for _, t in NAV_ITEMS]
_NAV_SPAN = sum(_NAV_W) + (len(NAV_ITEMS) - 1) * (18 + 11.828 + 18)
NAV, NAV_SEPS, _x = [], [], (880 - _NAV_SPAN) / 2
for (a, t), w in zip(NAV_ITEMS, _NAV_W):
    NAV.append((a, t, _x, w)); _x += w
    if len(NAV) < len(NAV_ITEMS):
        NAV_SEPS.append(_x + 18); _x += 18 + 11.828 + 18
NAV_SEP_W, NAV_BASELINE, NAV_H = 11.828, 22, 36
FOOT = [("maximem", 283.984, 82.0), ("linkedin", 387.984, 65.609),
        ("medium", 475.594, 49.203), ("devto", 546.797, 49.203)]
FOOT_BASELINE, FOOT_H = 12, 22


# ================================================================ helpers
def read_src(name):
    return (SRC / f"{name}.svg").read_text(encoding="utf8").strip()


def head_attrs(svg):
    m = re.match(r"<svg([^>]*)>", svg)
    return dict(re.findall(r'([\w:-]+)="([^"]*)"', m.group(1))), m.end()


def nested(name, x, y, text_fn=None):
    """A source block placed at (x, y) inside a bigger svg."""
    svg = read_src(name)
    if text_fn:
        svg = text_fn(svg)
    a, end = head_attrs(svg)
    inner = svg[end:-len("</svg>")]
    return f'<svg x="{x}" y="{y}" width="{a["width"]}" height="{a["height"]}" viewBox="{a["viewBox"]}">{inner}</svg>', \
           float(a["width"]), float(a["height"])


DEFS = (SRC / "defs.svg.part").read_text(encoding="utf8").strip()


def wrap(w, h, body, label):
    return (f'<svg xmlns="{NS}" width="{w:g}" height="{h:g}" viewBox="0 0 {w:g} {h:g}" role="img" '
            f'aria-label="{html.escape(label, quote=True)}">{DEFS}{body}</svg>')


def set_handle(svg):
    return svg.replace("[handle]", CFG["handle"])


# ================================================================ real-data proof section
def gh_graphql(query, **vars):
    cmd = ["gh", "api", "graphql", "-f", f"query={query}"]
    for k, v in vars.items():
        cmd += ["-F", f"{k}={v}"]
    return json.loads(subprocess.check_output(cmd))


def fetch_stats(handle):
    q = """query($login:String!){user(login:$login){
      contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{date contributionCount contributionLevel}}}}
      repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC){nodes{languages(first:8, orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}"""
    u = gh_graphql(q, login=handle)["data"]["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    top = sorted(langs.items(), key=lambda kv: -kv[1])[:3]
    return {"fetched": date.today().isoformat(), "total": cal["totalContributions"],
            "days": [d for w in cal["weeks"] for d in w["contributionDays"]],
            "languages": top}


CONTRIB_Q = """query($q:String!){search(query:$q, type:ISSUE, first:100){nodes{
  ... on PullRequest{number title url mergedAt repository{nameWithOwner isPrivate stargazerCount}}
  ... on Issue{number title url closedAt stateReason repository{nameWithOwner isPrivate stargazerCount}}}}}"""


def fetch_contribs(handle):
    """Merged PRs and issues closed as fixed, in public repos that the handle does not own."""
    prs = gh_graphql(CONTRIB_Q, q=f"author:{handle} is:pr is:merged -user:{handle}")["data"]["search"]["nodes"]
    iss = gh_graphql(CONTRIB_Q, q=f"author:{handle} is:issue is:closed reason:completed -user:{handle}")["data"]["search"]["nodes"]
    repos = {}
    for kind, nodes in (("prs", prs), ("issue_list", iss)):
        for n in nodes:
            r = n.get("repository")
            if not r or r["isPrivate"] or (kind == "issue_list" and n.get("stateReason") != "COMPLETED"):
                continue
            e = repos.setdefault(r["nameWithOwner"], {"repo": r["nameWithOwner"], "stars": r["stargazerCount"], "prs": [], "issue_list": []})
            e[kind].append({"number": n["number"], "title": n["title"], "url": n["url"],
                            "date": (n.get("mergedAt") or n.get("closedAt") or "")[:10]})
    for e in repos.values():
        for k in ("prs", "issue_list"):
            e[k].sort(key=lambda x: x["date"], reverse=True)
        e["issues"] = len(e["issue_list"])
    return sorted(repos.values(), key=lambda e: (-e["stars"], -len(e["prs"]), e["repo"].lower()))


def os_view(stats):
    """Split fetched repos into the ones shown as cards and the 'home' org that only gets a count."""
    oc = CFG.get("open_source", {})
    home = {o.lower() for o in oc.get("home_owners", [])}
    hide = {r.lower() for r in oc.get("hide_repos", [])}
    shown, home_prs = [], 0
    for e in stats.get("contributions", []):
        owner = e["repo"].split("/")[0].lower()
        if owner in home:
            home_prs += len(e["prs"])
        elif e["repo"].lower() not in hide and (e["prs"] or e["issues"]):
            shown.append(e)
    return shown, home_prs, oc.get("home_label", "my company's repos")


def os_link(e):
    if len(e["prs"]) == 1 and not e["issues"]:
        return e["prs"][0]["url"]
    if not e["prs"]:
        return e["issue_list"][0]["url"] if e["issues"] == 1 else f"https://github.com/{e['repo']}/issues?q=is%3Aissue+author%3A{CFG['handle']}+reason%3Acompleted"
    return f"https://github.com/{e['repo']}/pulls?q=is%3Apr+author%3A{CFG['handle']}+is%3Amerged"


ALL_MERGED = "https://github.com/pulls?q=is%3Apr+is%3Amerged+author%3A{h}+-user%3A{h}"


LEVEL_COLOR = {"NONE": "#151D19", "FIRST_QUARTILE": "#1E5B40", "SECOND_QUARTILE": "#5C9A4C",
               "THIRD_QUARTILE": "#B6F36A", "FOURTH_QUARTILE": "#B6F36A"}
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def streak(days):
    by = {d["date"]: d["contributionCount"] for d in days}
    cur = max(by)                                   # calendar's last day = today
    d = datetime.strptime(cur, "%Y-%m-%d").date()
    if by[cur] == 0:
        d -= timedelta(days=1)
    n = 0
    while by.get(d.isoformat(), 0) > 0:
        n += 1
        d -= timedelta(days=1)
    return n


def proof_block(stats):
    """The design's proof panel, with the placeholder pattern / [ N ] slots filled from real data."""
    svg = read_src("proof")
    days = sorted(stats["days"], key=lambda d: d["date"])
    # group into Sunday-first weeks, keep the last 53 (the design's 53 columns)
    weeks, cur, last_key = [], {}, None
    for d in days:
        dt = datetime.strptime(d["date"], "%Y-%m-%d").date()
        sunday = dt - timedelta(days=(dt.weekday() + 1) % 7)
        if sunday != last_key:
            if cur:
                weeks.append(cur)
            cur, last_key = {"sunday": sunday, "cells": {}}, sunday
        cur["cells"][(dt.weekday() + 1) % 7] = d
    weeks.append(cur)
    weeks = weeks[-53:]
    cells, labels, prev_label_col = [], [], -99
    for c, wk in enumerate(weeks):
        for r, d in wk["cells"].items():
            cells.append(f'<rect x="{24 + 15 * c}" y="{40 + 15 * r}" width="12" height="12" fill="{LEVEL_COLOR[d["contributionLevel"]]}"/>')
        first = wk["sunday"] + timedelta(days=min(wk["cells"]))
        if c == 0 or first.month != (weeks[c - 1]["sunday"] + timedelta(days=min(weeks[c - 1]["cells"]))).month:
            if c - prev_label_col >= 4 and c <= len(weeks) - 3:   # skip a label for a month that has barely started
                labels.append(f'<text x="{24 + 15 * c}" y="28">{MONTHS[first.month - 1]}</text>')
                prev_label_col = c
    svg = re.sub(r'(<g class="jb" font-size="10" fill="#858D88" letter-spacing="1">)<text x="24" y="28">NOV.*?</g>',
                 lambda m: m.group(1) + "".join(labels) + "</g>", svg, count=1, flags=re.S)
    svg = re.sub(r'<g fill="none" stroke-width="12">.*?</g>\s*</g>\s*(?=<g class="jb")',
                 "<g>" + "".join(cells) + "</g>\n", svg, count=1, flags=re.S)
    assert "stroke-dasharray" not in svg, "contribution grid replacement failed"
    # stat cards
    svg = svg.replace('>[ N ]</text><text class="jb" x="24" y="112" font-size="10" fill="#858D88">auto-generated · 12 months',
                      f'>{stats["total"]:,}</text><text class="jb" x="24" y="112" font-size="10" fill="#858D88">auto-generated · 12 months')
    active = sum(1 for d in stats["days"][-365:] if d["contributionCount"] > 0)
    svg = svg.replace(">CURRENT STREAK<", ">ACTIVE DAYS<")
    svg = svg.replace('>[ N ]<tspan font-size="20" fill="#858D88"> days</tspan>',
                      f'>{active}<tspan font-size="20" fill="#858D88"> / 365</tspan>')
    # language bars: same 220px track the design uses, split by share of the top three
    top = stats["languages"]
    tot = sum(s for _, s in top) or 1
    widths = [round(220 * s / tot) for _, s in top]
    widths[0] += 220 - sum(widths)
    xs = [24, 24 + widths[0] + 4, 24 + widths[0] + widths[1] + 8]
    bars = "".join(f'<rect x="{x}" y="56" width="{max(w - (4 if i < 2 else 0), 0)}" height="10" rx="2" fill="{c}"/>'
                   for i, (x, w, c) in enumerate(zip(xs, widths, ["#B6F36A", "#5C9A4C", "#1E5B40"])))
    svg = re.sub(r'<rect x="24" y="56" width="110".*?<rect x="256" y="56" width="0" height="10" fill="#D5AE62"></rect>',
                 bars, svg, count=1, flags=re.S)
    names = [n.upper() for n, _ in top] + ["", "", ""]
    svg = re.sub(r'● LANG 1   <tspan fill="#5C9A4C">● LANG 2</tspan>   <tspan fill="#1E5B40">● LANG 3</tspan>',
                 f'● {names[0]}   <tspan fill="#5C9A4C">● {names[1]}</tspan>   <tspan fill="#1E5B40">● {names[2]}</tspan>', svg)
    return svg


# ================================================================ compose the section images
def build_images(stats):
    """Returns {name: (svg_with_live_text, label)}. Half-length layout: one image per row or tile."""
    imgs = {}

    def add(name, w, h, body, label, pad=ROW_PAD):
        # GitHub lays images out on text lines, which leaves ~6px below each one; a transparent pad
        # brings the gap to the design's 14px (8px between rows of a grid).
        imgs[name] = (wrap(w, h + pad, body, label), label)

    def put(name, svg, x=0):
        a, end = head_attrs(svg)
        return f'<svg x="{x}" y="0" width="{a["width"]}" height="{a["height"]}" viewBox="{a["viewBox"]}">{svg[end:-6]}</svg>', float(a["width"]), float(a["height"])

    s, w, h = nested("hero", 0, 0)
    add("hero", w, h, s, "Anish Yadav. Designer by instinct. Engineer by curiosity. Founding Engineer at Maximem AI, designer, builder.")

    bounds = [0.0] + [sx + NAV_SEP_W + 9 for sx in NAV_SEPS] + [float(W)]
    for i, (a, t, x, tw) in enumerate(NAV):
        x0, x1 = bounds[i], bounds[i + 1]
        body = (f'<rect x="0" y="0" width="{x1 - x0:g}" height="1" fill="#29332D"/>'
                f'<rect x="0" y="{NAV_H - 1}" width="{x1 - x0:g}" height="1" fill="#29332D"/>'
                f'<text class="jb" x="{x - x0:g}" y="{NAV_BASELINE}" font-size="12" letter-spacing="1" fill="#B6F36A">{t}</text>')
        if i < len(NAV_SEPS):
            body += f'<text class="jb" x="{NAV_SEPS[i] - x0:g}" y="{NAV_BASELINE}" font-size="12" letter-spacing="1" fill="#D5AE62">ᛜ</text>'
        add(f"nav-{a}", x1 - x0, NAV_H, body, t)

    # identity: the three aspect cards, straight under the hero
    def plain(svg):                       # cards without the illustration and the green top edge
        svg = re.sub(r'<rect x="24" y="0" width="\d+" height="2" fill="#B6F36A"></rect>', "", svg)
        cut = svg.rindex("</text>") + len("</text>")
        return svg[:cut] + "</svg>"
    parts = []
    for i, x in enumerate((0, 296, 592)):
        s, w, h = nested(f"aspect-{i + 1}", x, 0, plain); parts.append(s)
    add("identity", W, 200, "".join(parts), "Designer, Engineer, Experimenter.")

    # now: Maximem
    s, h = compact.maximem_card(read_src("maximem"), measure)
    b, _, _ = put("m", s)
    add("maximem", W, h, b, "Now building: Maximem AI. Founding Engineer. AI infrastructure and memory systems for AI agents. maximem.ai")

    # 01 work: six tiles, three per row
    s, w, h = nested("banner-work", 0, 0); add("work", W, h, s, "01 Selected work")
    tiles = compact.work_tiles(CFG["links"]["projects"], CFG["handle"], measure)
    for i, (svg, h) in enumerate(tiles):
        b, w, _ = put("t", svg, (0, 4, 4)[i % 3])
        add(f"work-{i + 1}", (292, 296, 292)[i % 3], h, b, CFG["links"]["projects"][i]["title"], pad=GRID_PAD if i < 3 else ROW_PAD)

    # 02 arsenal
    s1, _, _ = nested("banner-arsenal", 0, 0)
    svg, h2 = compact.arsenal_panel(CFG["arsenal"], measure)
    a, end = head_attrs(svg)
    s2 = f'<svg x="0" y="{48 + GAP}" width="880" height="{h2}" viewBox="0 0 880 {h2}">{svg[end:-6]}</svg>'
    add("arsenal", W, 48 + GAP + h2, s1 + s2, "02 Engineering arsenal. " + "; ".join(g["label"].title() for g in CFG["arsenal"]))

    # 03 writing: one slim row per article (avatars embedded as data URIs)
    s, w, h = nested("banner-writing", 0, 0); add("writing", W, h, s, "03 Writing")
    for i, a in enumerate(CFG["articles"]):
        art = json.loads(json.dumps(a))
        for v in art["voices"]:
            f = HERE / "avatars" / f"{v['person'].get('avatar', '')}.jpg"
            v["person"]["avatar"] = base64.b64encode(f.read_bytes()).decode() if f.exists() else None
        svg, h = compact.article_slim(i + 1, art, measure)
        b, _, _ = put("a", svg)
        add(f"article-{i + 1}", W, h, b, a["title"])

    # 04 open source: stats strip + three tiles per row, padded with an "every merged PR" tile
    shown, home_prs, home_label = os_view(stats)
    s, w, h = nested("banner-opensource", 0, 0); add("opensource", W, h, s, "04 Open source")
    svg, h = compact.os_strip(sum(len(e["prs"]) for e in shown), len(shown), sum(e["stars"] for e in shown),
                              home_prs, home_label, sum(e["issues"] for e in shown))
    b, _, _ = put("o", svg)
    add("os-summary", W, h, b, "Merged pull requests, projects and combined stars")
    tiles = [compact.os_tile(e, measure) for e in shown]
    if len(tiles) % 3:
        tiles.append(compact.os_all_tile(CFG["handle"]))
    last = (len(tiles) - 1) // 3 * 3
    for i, (svg, h) in enumerate(tiles):
        b, _, _ = put("t", svg, (0, 4, 4)[i % 3])
        add(f"os-{i + 1}", (292, 296, 292)[i % 3], h, b, shown[i]["repo"] if i < len(shown) else "Every merged PR",
            pad=GRID_PAD if i < last else ROW_PAD)

    # 05 proof + footer
    s1, _, _ = nested("banner-proof", 0, 0)
    p = re.sub(r'<rect x="24" y="0" width="40" height="2" fill="#[0-9A-F]{6}"></rect>', "", proof_block(stats))
    a, end = head_attrs(p)
    s2 = f'<svg x="0" y="{48 + GAP}" width="{a["width"]}" height="{a["height"]}" viewBox="{a["viewBox"]}">{p[end:-6]}</svg>'
    fsvg, h3 = compact.footer_slim()
    a, end = head_attrs(fsvg)
    s3 = f'<svg x="0" y="{48 + GAP + 330 + GAP}" width="880" height="{h3}" viewBox="0 0 880 {h3}">{fsvg[end:-6]}</svg>'
    add("proof", W, 48 + GAP + 330 + GAP + h3, s1 + s2 + s3, "05 Proof of work. Contribution graph, contributions, active days, top languages. Anish Yadav, Bengaluru.")

    # footer links: four slices
    ends = [x + w for _, x, w in FOOT]
    fb = [FOOT[0][1] - 11] + [(ends[i] + FOOT[i + 1][1]) / 2 for i in range(3)] + [ends[-1] + 11]
    for i, (name, x, tw) in enumerate(FOOT):
        x0, x1 = fb[i], fb[i + 1]
        shown_ = {"maximem": "maximem.ai", "devto": "dev.to"}.get(name, name)
        body = (f'<text class="jb" x="{x - x0:g}" y="{FOOT_BASELINE}" font-size="12" letter-spacing="1" fill="#B6F36A">{shown_}</text>')
        add(f"foot-{name}", x1 - x0, FOOT_H, body, name, pad=0)
    return imgs


# ================================================================ glyph outlining
FAMILY_FILES = {"Space Grotesk": ["space-grotesk.woff2"],
                "Cormorant Garamond": ["cormorant-garamond-italic.woff2"],
                "JetBrains Mono": ["jetbrains-mono.woff2"],
                "Noto Sans Runic": ["noto-sans-runic-runic.woff2", "noto-sans-runic-latin.woff2"]}
FALLBACK = json.loads((FONTS / "fallback-glyphs.json").read_text(encoding="utf8"))
_font_cache = {}


def font_instance(fname, weight):
    key = (fname, weight)
    if key not in _font_cache:
        f = TTFont(FONTS / fname)
        if "fvar" in f:
            axis = f["fvar"].axes[0]
            f = instancer.instantiateVariableFont(f, {"wght": max(axis.minValue, min(axis.maxValue, weight))}, inplace=False)
        _font_cache[key] = (f, f.getBestCmap(), f.getGlyphSet(), f["head"].unitsPerEm)
    return _font_cache[key]


def measure(kind, size, weight, text):
    fname = {"sg": "space-grotesk.woff2", "cg": "cormorant-garamond-italic.woff2"}[kind]
    f, cmap, _, upm = font_instance(fname, weight)
    return sum(f["hmtx"][cmap.get(ord(c), "space")][0] for c in text) / upm * size


def glyph(family, weight, ch):
    """-> (cache-key, path data, units-per-em)"""
    for fname in FAMILY_FILES[family]:
        f, cmap, gs, upm = font_instance(fname, weight)
        if ord(ch) in cmap:
            name = cmap[ord(ch)]
            pen = SVGPathPen(gs, ntos=lambda v: ("%.1f" % v).rstrip("0").rstrip("."))
            gs[name].draw(pen)
            return f"{fname}:{weight}:{name}", pen.getCommands(), upm
    if ch in FALLBACK:
        g = FALLBACK[ch]
        return f"fallback:{ch}", g["d"], g["upm"]
    raise SystemExit(f"no glyph for {ch!r} (U+{ord(ch):04X}) in {family}")


MEASURE_JS = r"""
(async()=>{
 await Promise.all([...document.fonts].map(f=>f.load().catch(()=>0)));
 await document.fonts.ready;
 const hex=c=>{const m=c.match(/[\d.]+/g).map(Number);return '#'+m.slice(0,3).map(v=>Math.round(v).toString(16).padStart(2,'0')).join('')};
 const out={};
 document.querySelectorAll('[data-img]').forEach(box=>{
  const res=[];
  box.querySelectorAll('text').forEach(t=>{
   const items=[];
   (function walk(n){for(const c of n.childNodes){
     if(c.nodeType===3){for(const ch of c.data)items.push({el:n,ch})}
     else if(c.nodeType===1&&(c.tagName==='tspan'||c.tagName==='textPath'))walk(c)}})(t);
   const proc=[];let prevSp=true;
   for(const it of items){let ch=it.ch;if(/\s/.test(ch)){ch=' ';if(prevSp)continue;prevSp=true}else prevSp=false;proc.push({el:it.el,ch})}
   while(proc.length&&proc[proc.length-1].ch===' ')proc.pop();
   const n=t.getNumberOfChars();
   if(n!==proc.length){res.push({error:'count mismatch '+n+' vs '+proc.length+' in '+t.textContent});return}
   const chars=[];
   proc.forEach((it,i)=>{ if(it.ch===' ')return;
     const p=t.getStartPositionOfChar(i),cs=getComputedStyle(it.el);
     chars.push({ch:it.ch,x:p.x,y:p.y,rot:t.getRotationOfChar(i),fs:parseFloat(cs.fontSize),
       fam:cs.fontFamily.split(',')[0].replace(/["']/g,'').trim(),w:parseInt(cs.fontWeight),
       fill:hex(cs.fill),fo:parseFloat(cs.fillOpacity)})});
   res.push({chars});
  });
  out[box.dataset.img]=res;
 });
 document.getElementById('__m').textContent=JSON.stringify(out);
})();
"""
PAGE_CSS = (""".sg{font-family:'Space Grotesk',system-ui,sans-serif}.cg{font-family:'Cormorant Garamond',Georgia,serif;font-style:italic}
.jb{font-family:'JetBrains Mono',ui-monospace,monospace}.rn{font-family:'Noto Sans Runic','Segoe UI Historic',sans-serif}
body{margin:0}""")


def font_faces():
    r = []
    for fam, fname, style, rng in [("Space Grotesk", "space-grotesk.woff2", "normal", "300 700"),
                                   ("Cormorant Garamond", "cormorant-garamond-italic.woff2", "italic", "300 700"),
                                   ("JetBrains Mono", "jetbrains-mono.woff2", "normal", "400 800"),
                                   ("Noto Sans Runic", "noto-sans-runic-runic.woff2", "normal", "400"),
                                   ("Noto Sans Runic", "noto-sans-runic-latin.woff2", "normal", "400")]:
        ur = "U+16A0-16F8" if "runic.woff2" in fname else "U+0000-00FF,U+2000-206F"
        r.append(f"@font-face{{font-family:'{fam}';font-style:{style};font-weight:{rng};src:url(file://{FONTS / fname}) format('woff2');unicode-range:{ur}}}")
    return "".join(r)


def outline_all(imgs):
    """Replace every <text> in every image with glyph <path>/<use> elements."""
    boxes = "".join(f'<div data-img="{n}">{svg}</div>' for n, (svg, _) in imgs.items())
    page = (f"<!doctype html><meta charset=utf-8><style>{font_faces()}{PAGE_CSS}</style>"
            f'<pre id="__m"></pre>{boxes}<script>{MEASURE_JS}</script>')
    with tempfile.TemporaryDirectory() as td:
        pf = Path(td) / "measure.html"
        pf.write_text(page, encoding="utf8")
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--no-first-run", "--virtual-time-budget=20000",
                              "--dump-dom", f"file://{pf}"], capture_output=True, text=True).stdout
    m = re.search(r'<pre id="__m">(.*?)</pre>', dom, re.S)
    if not m or not m.group(1).strip():
        raise SystemExit("Chrome measurement produced no output")
    data = json.loads(html.unescape(m.group(1)))

    result = {}
    for name, (svg, label) in imgs.items():
        root = ET.fromstring(svg)
        parent = {c: p for p in root.iter() for c in p}
        texts = list(root.iter(f"{{{NS}}}text"))
        measured = data[name]
        assert len(texts) == len(measured), f"{name}: text count mismatch"
        defs, defmap = [], {}
        for t, mres in zip(texts, measured):
            if "error" in mres:
                raise SystemExit(f"{name}: {mres['error']}")
            g = ET.Element(f"{{{NS}}}g")
            for c in mres["chars"]:
                key, d, upm = glyph(c["fam"], c["w"], c["ch"])
                if key not in defmap:
                    defmap[key] = f"g{len(defmap)}"
                    p = ET.Element(f"{{{NS}}}path", {"id": defmap[key], "d": d})
                    defs.append(p)
                s = c["fs"] / upm
                tr = f'translate({c["x"]:.2f} {c["y"]:.2f})' + (f' rotate({c["rot"]:.2f})' if abs(c["rot"]) > 0.005 else "") + f" scale({s:.5f} {-s:.5f})"
                attrs = {"href": f"#{defmap[key]}", "transform": tr, "fill": c["fill"]}
                if c["fo"] < 1:
                    attrs["fill-opacity"] = f'{c["fo"]:g}'
                ET.SubElement(g, f"{{{NS}}}use", attrs)
            par = parent[t]
            par[list(par).index(t)] = g
        # drop leftover textPath carriers (the ring path stays harmless; remove if unused)
        gdefs = ET.Element(f"{{{NS}}}defs")
        gdefs.extend(defs)
        root.insert(0, gdefs)
        out = ET.tostring(root, encoding="unicode")
        out = re.sub(r"\sclass=\"[^\"]*\"", "", out)
        result[name] = out
    return result


# ================================================================ README
def readme():
    L = CFG["links"]
    pct = lambda w: f"{w / W * 100 * 0.998:.3f}".rstrip("0").rstrip(".")   # tiny safety margin so rows never wrap

    def img(name, w=W, alt=""):
        return f'<img src="assets/readme/{FILE.get(name, name)}.svg" width="{pct(w) if w < W else "100"}%" alt="{html.escape(alt, quote=True)}">'

    def link(href, tag):
        return f'<a href="{href}">{tag}</a>'

    bounds = [0.0] + [sx + NAV_SEP_W + 9 for sx in NAV_SEPS] + [float(W)]
    nav = "".join(link(f"#{a}", img(f"nav-{a}", bounds[i + 1] - bounds[i], t)) for i, (a, t, _, _) in enumerate(NAV))
    ends = [x + w for _, x, w in FOOT]
    fb = [FOOT[0][1] - 11] + [(ends[i] + FOOT[i + 1][1]) / 2 for i in range(3)] + [ends[-1] + 11]
    tw = (292, 296, 292)

    def project(i):
        p = L["projects"][i]
        tag = img(f"work-{i + 1}", tw[i % 3], p["title"] + (" (private)" if p.get("private") else ""))
        return tag if p.get("private") else link(f"https://github.com/{CFG['handle']}/{p['repo']}", tag)

    work = [project(i) for i in range(len(L["projects"]))]
    work_rows = ["".join(work[i:i + 3]) for i in range(0, len(work), 3)]
    art = [link(CFG["articles"][i]["url"], img(f"article-{i + 1}", W, CFG["articles"][i]["title"])) for i in range(len(CFG["articles"]))]
    shown, _, _ = os_view(STATS)
    os_t = [link(os_link(e), img(f"os-{i + 1}", tw[i % 3], e["repo"])) for i, e in enumerate(shown)]
    if len(os_t) % 3:
        os_t.append(link(ALL_MERGED.format(h=CFG["handle"]), img(f"os-{len(os_t) + 1}", tw[len(os_t) % 3], "Every merged PR")))
    os_rows = ["".join(os_t[i:i + 3]) for i in range(0, len(os_t), 3)]
    foot = "".join(link(L[n], img(f"foot-{n}", fb[i + 1] - fb[i], n)) for i, (n, *_) in enumerate(FOOT))
    lines = [
        img("hero", alt="Anish Yadav. Designer by instinct. Engineer by curiosity. Founding Engineer at Maximem AI."),
        nav,
        img("identity", alt="Designer, Engineer, Experimenter."),
        '<a name="now"></a>' + link(L["maximem"], img("maximem", alt="Now building: Maximem AI. Founding Engineer. maximem.ai")),
        '<a name="work"></a>' + img("work", alt="01 Selected work"),
        *work_rows,
        '<a name="arsenal"></a>' + img("arsenal", alt="02 Engineering arsenal"),
        '<a name="writing"></a>' + img("writing", alt="03 Writing"),
        *art,
        '<a name="opensource"></a>' + img("opensource", alt="04 Open source"),
        link(ALL_MERGED.format(h=CFG["handle"]), img("os-summary", alt="Merged pull requests in other codebases")),
        *os_rows,
        '<a name="proof"></a>' + img("proof", alt="05 Proof of work"),
        foot,
    ]
    return '<p align="center">\n  ' + "<br>\n  ".join(lines) + "\n</p>\n"


# ================================================================ main
def write_blocks():
    for num, label, rune, name in (("01", "SELECTED WORK", "ᚦ", "work"), ("02", "ENGINEERING ARSENAL", "ᚱ", "arsenal"),
                                   ("03", "WRITING", "ᚹ", "writing"), ("04", "OPEN SOURCE", "ᚷ", "opensource"),
                                   ("05", "PROOF OF WORK", "ᛞ", "proof")):
        txt = f"{num} · {label}"
        (SRC / f"banner-{name}.svg").write_text(blocks.banner_svg(num, label, rune, 36 + len(txt) * 11.8 + 1.4), encoding="utf8")


def main():
    write_blocks()
    stats_path = HERE / "stats.json"
    if "--refresh" in sys.argv or not stats_path.exists():
        st = fetch_stats(CFG["handle"])
        st["contributions"] = fetch_contribs(CFG["handle"])
        stats_path.write_text(json.dumps(st, indent=1))
        print(f"fetched contribution stats and {len(st['contributions'])} repos of merged work")
    stats = json.loads(stats_path.read_text())
    if "contributions" not in stats:
        stats["contributions"] = fetch_contribs(CFG["handle"])
        stats_path.write_text(json.dumps(stats, indent=1))
    global STATS
    STATS = stats

    imgs = build_images(stats)
    done = outline_all(imgs)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.svg"):
        old.unlink()
    for name, svg in done.items():
        FILE[name] = f"{name}.{hashlib.sha1(svg.encode('utf8')).hexdigest()[:8]}"
        (OUT / f"{FILE[name]}.svg").write_text(svg, encoding="utf8")
    (ROOT / "README.md").write_text(readme(), encoding="utf8")
    total = sum(len(s) for s in done.values())
    print(f"wrote {len(done)} images ({total / 1024:.0f} KB) to {OUT.relative_to(ROOT)} and README.md")


if __name__ == "__main__":
    main()
