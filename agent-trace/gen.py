"""Generates agent-trace.html: the Agent Trace profile preview (desktop + phone layouts), with exact per-element timings.

    python agent-trace/gen.py
"""
import html
import math
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "agent-trace.html"
SVG_DIR = HERE / "svg"
DATA = HERE.parent / "frontier" / "data.json"
import json, os, sys, base64, datetime as dt
data = json.loads(DATA.read_text())
if os.environ.get("GITHUB_TOKEN"):
    sys.path.insert(0, str(HERE.parent / "frontier"))
    import build as frontier_build  # same GitHub queries as the frontier profile
    data = frontier_build.fetch()
    DATA.write_text(json.dumps(data, indent=2) + "\n")
_ls, _le = dt.date.fromisoformat(data["longest_start"]), dt.date.fromisoformat(data["longest_end"])
STREAK_SUB = f"longest, {_ls:%b}–{_le:%b} {_le.year}" if _ls.month != _le.month else f"longest, {_le:%b} {_le.year}"
esc = lambda s: html.escape(s, quote=True)
T = 14.0  # banner loop, seconds
CSS = []
_k = [0]


def _name():
    _k[0] += 1
    return f"w{_k[0]}"


def window(start, end, loop=T):
    """Visible only between start and end (end=None: until just before the loop restarts)."""
    n = _name()
    a, b = start / loop * 100, (end if end is not None else loop - 0.5) / loop * 100
    CSS.append(f".{n}{{opacity:0;animation:{n} {loop}s linear infinite}}"
               f"@keyframes {n}{{0%,{a:.3f}%{{opacity:0}}{a + .01:.3f}%,{b:.3f}%{{opacity:1}}{b + .01:.3f}%,100%{{opacity:0}}}}")
    return n


def typed(start, dur, loop=T):
    """Types in left to right from start over dur, holds, clears before the loop restarts."""
    n = _name()
    a, b, c = start / loop * 100, (start + dur) / loop * 100, (loop - 0.5) / loop * 100
    CSS.append(f".{n}{{clip-path:inset(0 100% 0 0);animation:{n} {loop}s linear infinite}}"
               f"@keyframes {n}{{0%,{a:.3f}%{{clip-path:inset(0 100% 0 0)}}{b:.3f}%,{c:.3f}%{{clip-path:inset(0 0 0 0)}}{c + .01:.3f}%,100%{{clip-path:inset(0 100% 0 0)}}}}")
    return n


# ------------------------------------------------------------------ JavaScript syntax colouring
JS_KW = {"await", "const", "return", "new", "async"}


def js(code):
    """Colour one line of JavaScript as SVG tspans: keywords, members, calls, strings, numbers, literals, comments."""
    out = []
    tok = re.compile(r'(//.*$)|("(?:[^"\\]|\\.)*")|(\b\d[\d.]*\b)|([A-Za-z_$][\w$]*)|(\s+)|(.)')
    prev = ""
    for m in tok.finditer(code):
        com, s, num, ident, ws, p = m.groups()
        if com:
            out.append(f'<tspan class="j-com">{esc(com)}</tspan>')
        elif s:
            out.append(f'<tspan class="j-str">{esc(s)}</tspan>')
        elif num:
            out.append(f'<tspan class="j-num">{esc(num)}</tspan>')
        elif ident:
            nxt = code[m.end():m.end() + 1]
            cls = ("j-kw" if ident in JS_KW else "j-lit" if ident in ("true", "false", "null") else
                   "j-fn" if nxt == "(" else "j-key" if nxt == ":" else "j-prop" if prev == "." else "j-id")
            out.append(f'<tspan class="{cls}">{esc(ident)}</tspan>')
        elif ws:
            out.append(ws)
        else:
            out.append(f'<tspan class="j-p">{esc(p)}</tspan>')
        if not ws:
            prev = m.group(0)
    return "".join(out)


# ------------------------------------------------------------------ shared drawing bits
ICON = {
    "plan": '<path d="M-7 -5H7M-7 0H7M-7 5H3"/><circle cx="-10" cy="-5" r=".8"/><circle cx="-10" cy="0" r=".8"/><circle cx="-10" cy="5" r=".8"/>',
    "search": '<circle cx="-2" cy="-2" r="5.5"/><path d="M2 2L7 7"/>',
    "read": '<path d="M-6 -8H3L7 -4V8H-6Z"/><path d="M-3 -2H4M-3 1.5H4M-3 5H2"/>',
    "compare": '<path d="M0 -8V7M-8 -5H8M-8 -5L-11 2H-5ZM8 -5L5 2H11Z"/><path d="M-4 8H4"/>',
    "answer": '<path d="M-8 -7H8V4H-1L-5 8V4H-8Z"/><path d="M-3.5 -1.5L-1 1L4 -4"/>',
    "book": '<path d="M-9 -6L0 -3L9 -6V7L0 10L-9 7Z"/><path d="M0 -3V10"/>',
    "paw": '<circle cx="0" cy="3" r="4"/><circle cx="-6" cy="-3" r="1.8"/><circle cx="-2" cy="-7" r="1.8"/><circle cx="2" cy="-7" r="1.8"/><circle cx="6" cy="-3" r="1.8"/>',
    "house": '<path d="M-8 0L0 -7L8 0M-6 -1V8H6V-1M-2 8V3H2V8"/>',
    "ship": '<path d="M-9 3H9L6 8H-6Z"/><path d="M0 3V-8L6 -3L0 -1"/>',
}


def block(x, y, icon=None, cls="", s=1.0):
    # icons sit on the block's top face, squashed to match the isometric angle
    ic = (f'<g transform="scale(1 .55)" fill="none" stroke="#e6faff" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{ICON[icon]}</g>'
          if icon else "")
    return (f'<g transform="translate({x} {y}) scale({s})"><g class="{cls}"><path class="at-top" d="M-34 0L0 -19L34 0L0 19Z"/>'
            f'<path class="at-lf" d="M-34 0L0 19V34L-34 15Z"/><path class="at-rt" d="M0 19L34 0V15L0 34Z"/>'
            f'<path d="M-34 0L0 -19L34 0" fill="none" stroke="#67e8f9" stroke-opacity=".4"/>{ic}</g></g>')


def corners(w, h, col="#67e8f9"):
    return f'<path d="M20 52V20H52M{w - 52} 20H{w - 20}V52M{w - 20} {h - 52}V{h - 20}H{w - 52}M52 {h - 20}H20V{h - 52}" fill="none" stroke="{col}" stroke-width="2" stroke-opacity=".8"/>'


# ------------------------------------------------------------------ banner
STEPS = [  # label, start, done, JS call, result, icon
    ("PLAN", 1.2, 2.4, 'plan("should I hire mufeed?")', "→ check skills · shipped work · results", "plan"),
    ("SEARCH", 3.0, 4.2, 'search(["resume", "portfolio"])', "→ 11 projects · 32 tools · Nutz Technovation", "search"),
    ("READ", 4.8, 6.0, 'read("vetsline")', "→ API 8 s → 650 ms · 400+ users · 150+ payments", "read"),
    ("COMPARE", 6.6, 7.8, "compare(projects)", "→ 4 live sites · 5 company · 4 freelance", "compare"),
    ("ANSWER", 8.4, 9.6, "answer({ withSources: true })", "→ 3 sources cited", "answer"),
]
DESK = dict(W=1000, H=480, name=(42, 64, 31), sub_y=88, pill=(820, 40), term=(40, 104, 482, 334), gap=42, call=13, res=11.5,
            ring=(770, 236, 122), ticks=(575, 440, 94), floor=True)
PHONE = dict(W=420, H=768, name=(34, 62, 25), sub_y=82, pill=(34, 94), term=(14, 400, 392, 350), gap=40, call=12, res=10.5,
             ring=(210, 262, 98), ticks=None, floor=False)


def banner(L):
    W, H = L["W"], L["H"]
    tx, ty, tw, th = L["term"]
    CX, CY, R = L["ring"]
    nodes = [(round(CX + R * math.cos(math.radians(a))), round(CY + R * math.sin(math.radians(a)))) for a in (-90, -18, 54, 126, 198)]
    term, y = [], ty + 44
    term.append(f'<text class="at-mono" x="{tx + 22}" y="{y}" style="font-size:{L["call"]}px"><tspan class="at-dim">❯</tspan> gloss agent <tspan class="at-str">"should I hire mufeed?"</tspan></text>')
    y += 30
    sx = tx + 30  # spinner / check column
    for lab, s, d, call, res, _ in STEPS:
        show, spin, done = window(s, None), window(s, d), window(d, None)
        tc, tr = typed(s, 0.55), typed(s + 0.6, 0.5)
        term.append(
            f'<g class="{show}">'
            f'<g class="{spin}"><circle cx="{sx}" cy="{y - 4}" r="6" fill="none" stroke="#1f3b4a" stroke-width="2"/>'
            f'<path d="M{sx} {y - 10}A6 6 0 0 1 {sx + 6} {y - 4}" fill="none" stroke="#fdba74" stroke-width="2" class="at-spin" style="transform-origin:{sx}px {y - 4}px"/></g>'
            f'<g class="{done}"><circle cx="{sx}" cy="{y - 4}" r="7" fill="#0f3a2a"/><path d="M{sx - 3.5} {y - 4}l2.5 2.5l4.5 -5" fill="none" stroke="#86efac" stroke-width="2" stroke-linecap="round"/></g>'
            f'<text class="at-mono {tc}" x="{tx + 46}" y="{y}" style="font-size:{L["call"]}px">{js(call)}</text>'
            f'<text class="at-mono at-res {tr}" x="{tx + 46}" y="{y + 16}" style="font-size:{L["res"]}px">{esc(res)}</text></g>')
        y += L["gap"]
    ans = window(9.6, None)
    ta, tb = typed(9.7, 0.9), typed(10.6, 0.8)
    ax = tx + 14
    term.append(
        f'<g class="{ans}"><rect x="{ax}" y="{y - 10}" width="{tw - 28}" height="70" rx="8" fill="#0b2a1f" stroke="#1f6b4a"/>'
        f'<path class="{ta}" d="M{ax + 14} {y + 7}l3.5 3.5l6.5 -7.5" fill="none" stroke="#86efac" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
        f'<text class="at-mono at-ok {ta}" x="{ax + 30}" y="{y + 12}" style="font-weight:700;font-size:{L["call"]}px">Yes. Full-stack MERN developer who ships</text>'
        f'<text class="at-mono at-w {tb}" x="{ax + 14}" y="{y + 32}" style="font-size:{L["call"]}px">APIs, RBAC, payments, RAG &amp; AI agents.</text>'
        f'<g transform="translate({ax + 14} {y + 42})"><rect width="58" height="15" rx="4" fill="#123a2c"/><text class="at-mono at-ok" x="29" y="11" text-anchor="middle" style="font-size:9.5px">[1] resume</text>'
        f'<rect x="64" width="76" height="15" rx="4" fill="#123a2c"/><text class="at-mono at-ok" x="102" y="11" text-anchor="middle" style="font-size:9.5px">[2] portfolio</text>'
        f'<rect x="146" width="60" height="15" rx="4" fill="#123a2c"/><text class="at-mono at-ok" x="176" y="11" text-anchor="middle" style="font-size:9.5px">[3] github</text>'
        f'<text class="at-mono at-dim" x="216" y="11" style="font-size:9.5px">Dubai · open to work</text></g></g>')

    mods = []
    for (x, yy), (lab, s, d, _c, _r, icon) in zip(nodes, STEPS):
        act, ok = window(s, d), window(d, None)
        mods.append(f'<line class="{window(s, d)}" x1="{CX}" y1="{CY}" x2="{x}" y2="{yy + 8}" stroke="#67e8f9" stroke-width="2.5" stroke-linecap="round" style="filter:drop-shadow(0 0 4px #67e8f9)"/>')
        mods.append(block(x, yy, icon) +
                    f'<g class="{act}"><g transform="translate({x} {yy})"><ellipse cx="0" cy="8" rx="56" ry="32" fill="url(#atHalo)"/>'
                    f'<path d="M-34 0L0 -19L34 0L0 19Z" fill="#67e8f9" fill-opacity=".55"/><path d="M-34 0L0 19V34L-34 15ZM0 19L34 0V15L0 34Z" fill="#67e8f9" fill-opacity=".22"/>'
                    f'<g transform="scale(1 .55)" fill="none" stroke="#04202a" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICON[icon]}</g></g></g>'
                    f'<text class="at-ml" x="{x}" y="{yy + 50}">{lab}</text>'
                    f'<g class="{ok}"><circle cx="{x + 32}" cy="{yy - 16}" r="8" fill="#86efac"/><path d="M{x + 28} {yy - 16}l3 3l5 -6" fill="none" stroke="#06231a" stroke-width="2" stroke-linecap="round"/></g>')
    # packet: core → each module as its step starts → back to the core with the answer
    pts = [(CX, CY)] + nodes + [(CX, CY)]
    cum = [0.0]
    for i in range(len(pts) - 1):
        cum.append(cum[-1] + math.dist(pts[i], pts[i + 1]))
    kp = [c / cum[-1] for c in cum] + [1]
    kt = [0] + [st[1] / T for st in STEPS] + [9.6 / T, 1]
    assert len(kp) == len(kt) and kt == sorted(kt)
    rel = "M" + "L".join(f"{x - CX} {y - CY}" for x, y in pts)
    core_ok = window(9.6, None)
    ticks = floor = ""
    if L["ticks"]:
        x0, ty0, dx = L["ticks"]
        x1 = x0 + dx * (len(STEPS) - 1)
        prog = _name()
        CSS.append(f".{prog}{{transform-box:fill-box;transform-origin:left;animation:{prog} {T}s linear infinite}}"
                   f"@keyframes {prog}{{0%,{1.2 / T * 100:.2f}%{{transform:scaleX(0)}}{9.6 / T * 100:.2f}%,{(T - .5) / T * 100:.2f}%{{transform:scaleX(1)}}100%{{transform:scaleX(0)}}}}")
        ticks = (f'<line x1="{x0}" y1="{ty0}" x2="{x1}" y2="{ty0}" stroke="#16323e" stroke-width="3"/>'
                 f'<line x1="{x0}" y1="{ty0}" x2="{x1}" y2="{ty0}" stroke="#67e8f9" stroke-width="3" class="{prog}"/>'
                 + "".join(f'<circle cx="{x0 + i * dx}" cy="{ty0}" r="4" fill="#0b1d26" stroke="#67e8f9"/><text class="at-tick" x="{x0 + i * dx}" y="{ty0 + 20}">{lab}</text>' for i, (lab, *_r) in enumerate(STEPS)))
    if L["floor"]:
        floor = ('<g stroke="url(#atFloor)" fill="none">' + "".join(f'<path d="M{CX} 300L{CX + dx} {H}"/>' for dx in range(-320, 330, 64))
                 + "".join(f'<path d="M560 {fy}H980"/>' for fy in (392, 418, 452)) + "</g>")
    nx, ny, ns = L["name"]
    px, py = L["pill"]
    return f'''<svg viewBox="0 0 {W} {H}" role="img" aria-label="An AI agent decides whether to hire Mohamed Mufeed J. Plan, search, read, compare and answer steps type out in a terminal with real findings, while five 3D modules light up around the Gloss agent core. Answer: yes, a full-stack MERN developer who ships APIs, RBAC, payments, RAG and AI agents.">
  <defs>
    <radialGradient id="atBg{W}" cx="{CX}" cy="{CY}" r="{max(W, H) * .5}" gradientUnits="userSpaceOnUse"><stop offset="0" stop-color="#0c2a37"/><stop offset=".55" stop-color="#070e17"/><stop offset="1" stop-color="#04070d"/></radialGradient>
    <radialGradient id="atHalo"><stop offset="0" stop-color="#67e8f9" stop-opacity=".38"/><stop offset="1" stop-color="#67e8f9" stop-opacity="0"/></radialGradient>
    <linearGradient id="atName" x1="0" x2="1"><stop offset="0" stop-color="#ffffff"/><stop offset=".6" stop-color="#cffafe"/><stop offset="1" stop-color="#67e8f9"/></linearGradient>
    <pattern id="atDots" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#0f2c38"/></pattern>
    <linearGradient id="atScan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#67e8f9" stop-opacity="0"/><stop offset=".5" stop-color="#67e8f9" stop-opacity=".06"/><stop offset="1" stop-color="#67e8f9" stop-opacity="0"/></linearGradient>
    <linearGradient id="atFloor" gradientUnits="userSpaceOnUse" x1="0" y1="300" x2="0" y2="480"><stop offset="0" stop-color="#67e8f9" stop-opacity="0"/><stop offset="1" stop-color="#67e8f9" stop-opacity=".22"/></linearGradient>
  </defs>
  <rect width="{W}" height="{H}" rx="16" fill="url(#atBg{W})"/>
  <rect width="{W}" height="{H}" rx="16" fill="url(#atDots)"/>
  {floor}
  <rect class="at-scan" x="0" y="0" width="{W}" height="90" fill="url(#atScan)"/>
  {corners(W, H)}
  <text x="{nx}" y="{ny}" style="font:700 {ns}px 'Segoe UI',Helvetica,Arial,sans-serif;fill:url(#atName)">Mohamed Mufeed J</text>
  <text class="at-mono at-dim" x="{nx + 2}" y="{L["sub_y"]}" style="font-size:{11 if W < 600 else 12}px">full-stack MERN developer · RAG · AI agents · Dubai</text>
  <g transform="translate({px} {py})"><rect width="140" height="26" rx="13" fill="#0b2a1f" stroke="#1f6b4a"/><circle cx="16" cy="13" r="4" fill="#86efac" class="at-blink"/><text class="at-mono at-ok" x="28" y="17" style="font-size:11px">open to work</text></g>
  <g>
    <rect x="{tx}" y="{ty}" width="{tw}" height="{th}" rx="12" fill="#03090e" stroke="#16323e"/>
    <path d="M{tx} {ty + 12}Q{tx} {ty} {tx + 12} {ty}H{tx + tw - 12}Q{tx + tw} {ty} {tx + tw} {ty + 12}V{ty + 24}H{tx}Z" fill="#0a1820"/>
    <circle cx="{tx + 18}" cy="{ty + 12}" r="4.5" fill="#ff5f56"/><circle cx="{tx + 33}" cy="{ty + 12}" r="4.5" fill="#ffbd2e"/><circle cx="{tx + 48}" cy="{ty + 12}" r="4.5" fill="#27c93f"/>
    <text class="at-mono at-dim" x="{tx + tw / 2}" y="{ty + 16}" text-anchor="middle" style="font-size:11px">gloss — agent mode</text>
    <circle cx="{tx + tw - 50}" cy="{ty + 12}" r="3.5" fill="#86efac" class="at-blink"/><text class="at-mono at-ok" x="{tx + tw - 42}" y="{ty + 16}" style="font-size:10px">LIVE</text>
    {"".join(term)}
  </g>
  <circle cx="{CX}" cy="{CY}" r="{R + 38}" fill="none" stroke="#67e8f9" stroke-width="1.2" stroke-dasharray="2 9" class="at-ring" style="transform-origin:{CX}px {CY}px"/>
  <circle cx="{CX}" cy="{CY}" r="{R + 20}" fill="none" stroke="#67e8f9" stroke-opacity=".13"/>
  <path d="M{"L".join(f"{x} {y}" for x, y in nodes + nodes[:1])}" fill="none" stroke="#67e8f9" stroke-opacity=".2" stroke-dasharray="4 6"/>
  <g transform="translate({CX} {CY})">
    <circle r="54" fill="url(#atHalo)" class="at-breathe"/>
    <path d="M0 -36L31 -18V18L0 36L-31 18V-18Z" fill="#06171f" stroke="#67e8f9" stroke-width="1.6"/>
    <path d="M0 -28L24 -14V14L0 28L-24 14V-14Z" fill="none" stroke="#67e8f9" stroke-opacity=".3"/>
    <text class="at-ml" y="-2" style="font-size:9px">GLOSS</text><text class="at-ml" y="11" style="font-size:9px">AGENT</text>
    <g class="{core_ok}"><path d="M0 -36L31 -18V18L0 36L-31 18V-18Z" fill="#86efac" fill-opacity=".2" stroke="#86efac" stroke-width="2.2"/></g>
  </g>
  {"".join(mods)}
  <g transform="translate({CX} {CY})"><g><path d="M0 -7L7 0L0 7L-7 0Z" fill="#fdba74" style="filter:drop-shadow(0 0 5px #fdba74)"/><animateMotion dur="{T}s" repeatCount="indefinite" calcMode="linear" keyPoints="{';'.join(f'{p:.4f}' for p in kp)}" keyTimes="{';'.join(f'{t:.4f}' for t in kt)}" path="{rel}"/></g></g>
  {ticks}
</svg>'''.replace("atHalo", f"atHalo{W}").replace("atName", f"atName{W}").replace("atDots", f"atDots{W}").replace("atScan", f"atScan{W}").replace("atFloor", f"atFloor{W}")


# ------------------------------------------------------------------ section header (a real JavaScript statement)
def header(code, label, phone=False):
    if phone:
        fs, w, h = 12.5, 420, 52
        return f'''<svg viewBox="0 0 {w} {h}" role="img" aria-label="Section: {esc(label)}. {esc(code)}">
  <rect x="0" y="4" width="{w}" height="44" rx="10" fill="#050c12" stroke="#14303c"/><rect x="0" y="4" width="4" height="44" rx="2" fill="#67e8f9"/>
  <text class="at-mono" x="14" y="31" style="font-size:{fs}px">{js(code)}</text>
  <rect class="at-blink" x="{14 + len(code) * fs * .6 + 5:.0f}" y="18" width="7" height="16" fill="#86efac"/>
</svg>'''
    return f'''<svg viewBox="0 0 1000 60" role="img" aria-label="Section: {esc(label)}. {esc(code)}">
  <rect x="0" y="6" width="1000" height="48" rx="10" fill="#050c12" stroke="#14303c"/>
  <rect x="0" y="6" width="4" height="48" rx="2" fill="#67e8f9"/>
  <text class="at-mono" x="22" y="37" style="font-size:17px">{js(code)}</text>
  <rect class="at-blink" x="{22 + len(code) * 17 * .6 + 6:.0f}" y="22" width="9" height="18" fill="#86efac"/>
  <text class="at-mono at-dim" x="978" y="36" text-anchor="end" style="font-size:12px">{esc(label)}</text>
</svg>'''


# ------------------------------------------------------------------ metrics
METRICS = [(f"{data['contributions']:,}", "contributions", "since Mar 2023", .88, "contributions"), (str(data["longest_days"]), "day streak", STREAK_SUB, .62, "streak"),
           ("11", "projects", "4 live · 5 company", .74, "projects"), ("500+", "users", "on platforms I built", .8, "users")]
METRICS_ALT = f"Metrics: {data['contributions']:,} contributions since March 2023, {data['longest_days']}-day longest streak, 11 projects with 4 live, 500 plus users."


def tile(x, y, w, i, m):
    v, lab, sub, frac, key = m
    return f'''<g transform="translate({x} {y})">
    <rect width="{w}" height="116" rx="12" fill="#050c12" stroke="#14303c"/>
    <text class="at-mono" x="16" y="28" style="font-size:11px">{js(f"metrics.{key}")}</text>
    <text x="16" y="70" style="font:700 34px 'Segoe UI',Helvetica,Arial,sans-serif;fill:#ecfeff">{esc(v)}</text>
    <text class="at-mono at-key" x="{24 + len(v) * 19}" y="70" style="font-size:12px">{esc(lab)}</text>
    <text class="at-mono at-dim" x="16" y="92" style="font-size:11px">{esc(sub)}</text>
    <rect x="16" y="102" width="{w - 32}" height="3" rx="1.5" fill="#123040"/><rect class="at-fill" style="animation-delay:-{i * .7:.1f}s" x="16" y="102" width="{(w - 32) * frac:.0f}" height="3" rx="1.5" fill="#67e8f9"/>
  </g>'''


def metrics(phone=False):
    if phone:
        t = "".join(tile(4 + (i % 2) * 210, 4 + (i // 2) * 126, 202, i, m) for i, m in enumerate(METRICS))
        return f'<svg viewBox="0 0 420 256" role="img" aria-label="{METRICS_ALT}">{t}</svg>'
    t = "".join(tile(12 + i * 247, 12, 233, i, m) for i, m in enumerate(METRICS))
    return f'<svg viewBox="0 0 1000 140" role="img" aria-label="{METRICS_ALT}">{t}</svg>'


# ------------------------------------------------------------------ project cards (JSON tool results)
PROJECTS = [
    ("Gloss", "AI document Q&A · RAG + agent", "every answer cites its passages", ["React", "Node.js", "Atlas Vector"], "gloss-chat.vercel.app", "LIVE", "https://gloss-chat.vercel.app", "book"),
    ("Vetsline", "veterinary platform · 3 panels", "API 8 s → 650 ms · 400+ users", ["Node.js", "Express", "MySQL"], "private client", "IN SERVICE", None, "paw"),
    ("Dwell & Deed", "verified real estate platform", "TOTP admin · 5-step listing", ["React", "Firebase", "MapLibre"], "realestate-psi-bay.vercel.app", "LIVE", "https://realestate-psi-bay.vercel.app/", "house"),
    ("Iqbal Impex", "leather export house website", "8 pages · 3 enquiry desks", ["React", "GSAP", "Cloudflare"], "iqbalimpex.pages.dev", "LIVE", "https://iqbalimpex.pages.dev/", "ship"),
]


def pill(x, y, status, fs=10.5):
    col = "#86efac" if status == "LIVE" else "#fdba74"
    w = len(status) * fs * .63 + 30
    return (f'<g transform="translate({x - w:.0f} {y})"><rect width="{w:.0f}" height="18" rx="9" fill="{col}" fill-opacity=".12" stroke="{col}" stroke-opacity=".5"/>'
            f'<circle cx="11" cy="9" r="3.5" fill="{col}" class="at-blink"/><text class="at-mono" x="20" y="13" style="font-size:{fs}px;fill:{col}">{status}</text></g>')


def card(i, p, phone=False):
    name, what, proof, stack, url, status, href, icon = p
    alt = f"Project {i}: {esc(name)}, {esc(what)}, {esc(proof)}, {status}"
    q = lambda s: f'<tspan class="at-str">"{esc(s)}"</tspan>'
    k = lambda s: f'<tspan class="at-key">"{s}"</tspan>'
    if phone:
        # narrow card: big name, plain lines, no JSON (it would be too small to read)
        rows = [("what", what), ("proof", proof), ("stack", " · ".join(stack)), ("url", url)]
        body = "".join(f'<text class="at-mono at-key" x="14" y="{96 + j * 36}" style="font-size:10.5px">{key}</text>'
                       f'<text class="at-mono at-w" x="14" y="{110 + j * 36}" style="font-size:{min(11.5, 212 / (len(val) * .6)):.1f}px">{esc(val)}</text>'
                       for j, (key, val) in enumerate(rows))
        foot = ('<text class="at-mono at-key" x="226" y="270" text-anchor="end" style="font-size:11px">open ↗</text>' if href
                else '<text class="at-mono at-dim" x="226" y="270" text-anchor="end" style="font-size:10px">private</text>')
        return f'''<svg viewBox="0 0 240 284" role="img" aria-label="{alt}">
  <rect x="1" y="1" width="238" height="282" rx="12" fill="#050c12" stroke="#14303c"/>
  <path d="M1 13Q1 1 13 1H227Q239 1 239 13V32H1Z" fill="#0a1820"/>
  <text class="at-mono" x="12" y="21" style="font-size:10.5px">{js(f"projects[{i}]")}</text>
  {pill(230, 7, status, 9.5)}
  <text x="14" y="70" style="font:700 22px 'Segoe UI',Helvetica,Arial,sans-serif;fill:#ecfeff">{esc(name)}</text>
  {body}
  <path d="M1 252H239" stroke="#14303c"/>
  <text class="at-mono at-dim" x="14" y="270" style="font-size:10px">200 OK</text>
  {foot}
</svg>'''
    lines = ["{", f'  {k("name")}: {q(name)},', f'  {k("what")}: {q(what)},', f'  {k("proof")}: {q(proof)},',
             f'  {k("stack")}: [{", ".join(q(s) for s in stack)}],', f'  {k("url")}: {q(url)}', "}"]
    body = "".join(f'<text class="at-mono at-punc {typed(.15 * j, .35, 6)}" x="22" y="{68 + j * 20}" style="font-size:12.5px">{ln}</text>' for j, ln in enumerate(lines))
    foot = (f'<text class="at-mono at-key" x="458" y="230" text-anchor="end" style="font-size:12px">open ↗</text>' if href
            else '<text class="at-mono at-dim" x="458" y="230" text-anchor="end" style="font-size:12px">private · in production</text>')
    return f'''<svg viewBox="0 0 480 246" role="img" aria-label="{alt}">
  <rect x="1" y="1" width="478" height="244" rx="12" fill="#050c12" stroke="#14303c"/>
  <path d="M1 13Q1 1 13 1H467Q479 1 479 13V36H1Z" fill="#0a1820"/>
  <text class="at-mono" x="20" y="24" style="font-size:12px">{js(f"projects[{i}]")}</text>
  {pill(464, 9, status)}
  {body}
  {block(438, 150, icon, "at-bob")}
  <path d="M1 210H479" stroke="#14303c"/>
  <text class="at-mono at-dim" x="20" y="230" style="font-size:11px">200 OK · application/json</text>
  {foot}
</svg>'''


# ------------------------------------------------------------------ tools registry
TOOLS = [
    ("frontend", [("react", 8, "8 of 11 projects, from Vetsline to Gloss"), ("next", 0, "server-rendered, SEO-ready React"), ("typescript", 0, "typed code for bigger codebases"),
                  ("redux", 1, "Ritecard's auth and language state"), ("tailwind", 1, "the Atrab Aromatics storefront"), ("vite", 5, "build tool behind 5 projects")]),
    ("backend", [("node", 6, "behind Vetsline, Q-APP and Gloss"), ("express", 4, "role-separated REST APIs"), ("restApi", 2, "one API for 3 Vetsline panels"),
                 ("jwtOAuth", 0, "token auth and social logins"), ("rbac", 1, "8 roles on SamudhrikaLakshana"), ("socketIO", 0, "live updates without a refresh")]),
    ("data", [("postgres", 0, "with Supabase for freelance backends"), ("mysql", 1, "Vetsline: 8 s down to 650 ms"), ("mongodb", 1, "Atlas Vector Search for Gloss"),
              ("supabase", 0, "auth, storage and Postgres"), ("firebase", 3, "Q-APP, Atrab and Dwell & Deed")]),
    ("ai", [("rag", 1, "Gloss answers only from your files"), ("agents", 1, "plan, search, read, compare"), ("vectorSearch", 1, "embeddings behind every answer"),
            ("groq", 1, "fast LLM answers in Gloss"), ("gemini", 1, "in the Gloss provider mix"), ("openRouter", 1, "one gateway to many models")]),
    ("cloud", [("aws", 0, "EC2, S3 and RDS for clients"), ("linux", 0, "self-managed production servers"), ("pm2", 0, "keeps Node apps alive"),
               ("vercel", 3, "Gloss, Atrab and Dwell & Deed"), ("cloudflare", 1, "Iqbal Impex at the edge"), ("githubActions", 0, "builds and this profile's refresh")]),
    ("mobile", [("flutter", 0, "Vetsline and Q-APP mobile apps"), ("dart", 0, "the language behind Flutter"), ("reactNative", 0, "cross-platform from React")]),
]
TOOLS_ALT = ("Agent tools: frontend React, Next.js, TypeScript, Redux, Tailwind, Vite; backend Node.js, Express, REST, JWT, RBAC, Socket.IO; "
             "data PostgreSQL, MySQL, MongoDB, Supabase, Firebase; AI RAG, agents, vector search, Groq, Gemini, OpenRouter; "
             "cloud AWS, Linux, PM2, Vercel, Cloudflare, GitHub Actions; mobile Flutter, Dart, React Native.")
N_TOOLS = sum(len(t) for _, t in TOOLS)


def chip(x, y, w, t, cnt, hl, fs):
    badge = (f'<rect x="{x + w - 34}" y="{y + 8}" width="26" height="14" rx="7" fill="#123a46"/><text class="at-mono at-key" x="{x + w - 21}" y="{y + 18.5}" text-anchor="middle" style="font-size:9.5px">×{cnt}</text>'
             if cnt else "")
    return (f'<g><rect x="{x}" y="{y}" width="{w}" height="30" rx="7" fill="#0a1820" stroke="#16323e"/>'
            f'<rect class="{hl}" x="{x}" y="{y}" width="{w}" height="30" rx="7" fill="#11404c" stroke="#67e8f9" style="filter:drop-shadow(0 0 5px #67e8f9)"/>'
            f'<text class="at-mono" x="{x + 11}" y="{y + 20}" style="font-size:{fs}px">{js(f"{t}()")}</text>{badge}</g>')


def tools(phone=False):
    step = 0.6
    loop = round(N_TOOLS * step, 2)
    cells, logs, k = [], [], 0
    if phone:
        # two columns of groups; the log line splits into code + comment
        cols = [["frontend", "data", "cloud"], ["backend", "ai", "mobile"]]
        groups = dict(TOOLS)
        pos, ends = {}, []
        for c, names in enumerate(cols):
            y = 46
            for g in names:
                pos[g] = (12 + c * 204, y)
                y += 24 + len(groups[g]) * 36 + 10
            ends.append(y)
        H = max(ends) + 74
        for grp, items in TOOLS:
            x, y = pos[grp]
            cells.append(f'<text class="at-mono" x="{x}" y="{y + 12}" style="font-size:12px">{js(f"{grp}.*")}</text>')
            for r, (t, cnt, desc) in enumerate(items):
                hl, lg = window(k * step, (k + 1) * step, loop), window(k * step, (k + 1) * step, loop)
                cells.append(chip(x, y + 22 + r * 36, 192, t, cnt, hl, 12 if len(t) <= 12 else 11))
                logs.append(f'<g class="{lg}"><text class="at-mono" x="24" y="{H - 44}" style="font-size:11.5px">{js(f"await {grp}.{t}();")}</text>'
                            f'<text class="at-mono" x="24" y="{H - 26}" style="font-size:11px">{js(f"// {desc}")}</text></g>')
                k += 1
        return f'''<svg viewBox="0 0 420 {H}" role="img" aria-label="{TOOLS_ALT}">
  <rect x="1" y="1" width="418" height="{H - 2}" rx="14" fill="#050c12" stroke="#14303c"/>
  <text class="at-mono" x="12" y="26" style="font-size:11px">{js(f"// {N_TOOLS} tools · ×n = projects using it")}</text>
  {"".join(cells)}
  <rect x="12" y="{H - 66}" width="396" height="54" rx="8" fill="#03090e" stroke="#16323e"/>
  {"".join(logs)}
</svg>'''
    for c, (grp, items) in enumerate(TOOLS):
        x = 22 + c * 162
        cells.append(f'<text class="at-mono" x="{x}" y="56" style="font-size:13px">{js(f"{grp}.*")}</text>')
        for r, (t, cnt, desc) in enumerate(items):
            hl, lg = window(k * step, (k + 1) * step, loop), window(k * step, (k + 1) * step, loop)
            cells.append(chip(x, 70 + r * 40, 146, t, cnt, hl, 12 if len(t) <= 11 else 11 if len(t) <= 12 else 10.2))
            logs.append(f'<text class="at-mono {lg}" x="44" y="336" style="font-size:12.5px">{js(f"await {grp}.{t}();  // {desc}")}</text>')
            k += 1
    return f'''<svg viewBox="0 0 1000 360" role="img" aria-label="{TOOLS_ALT}">
  <rect x="1" y="1" width="998" height="358" rx="14" fill="#050c12" stroke="#14303c"/>
  <text class="at-mono" x="22" y="30" style="font-size:12px">{js(f"// agent.tools: {N_TOOLS} registered · ×n = portfolio projects using it")}</text>
  {"".join(cells)}
  <rect x="22" y="314" width="956" height="32" rx="8" fill="#03090e" stroke="#16323e"/>
  <text class="at-mono at-dim" x="30" y="336" style="font-size:12px">›</text>
  {"".join(logs)}
</svg>'''


# ------------------------------------------------------------------ memory (career timeline)
MEMORY = [("2021–25", "B.Tech, IT", "Erode Sengunthar Engineering College"),
          ("May 2023", "Web dev intern", "NextGenPro Innovation"),
          ("2025–26", "Full-stack developer", "Nutz Technovation: Vetsline, Q-APP, SamudhrikaLakshana"),
          ("Aug 2026", "Freelance full-stack", "Ritecard, Atrab, Iqbal Impex, Dwell & Deed"),
          ("Dec 2026", "Shipped Gloss", "RAG + AI agent, live at gloss-chat.vercel.app")]
MEMORY_ALT = ("Career memory: 2021 to 2025 B.Tech in IT at Erode Sengunthar Engineering College; May 2023 web development intern at NextGenPro Innovation; "
              "2025 to 2026 full-stack developer at Nutz Technovation; from August 2026 freelance; December 2026 shipped Gloss.")


def _wrap(s, n):
    out, cur = [], ""
    for word in s.split():
        if cur and len(cur) + len(word) + 1 > n:
            out.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    return out + ([cur] if cur else [])


def memory(phone=False):
    step = 1.6
    loop = len(MEMORY) * step
    nodes = []
    if phone:
        for i, (when, what, where) in enumerate(MEMORY):
            y = 44 + i * 96
            ring, glow = window(i * step, (i + 1) * step, loop), window(i * step, (i + 1) * step, loop)
            nodes.append(f'''<g>
    <circle cx="24" cy="{y + 18}" r="7" fill="#050c12" stroke="#67e8f9" stroke-width="2"/><circle class="{ring}" cx="24" cy="{y + 18}" r="11" fill="none" stroke="#86efac" stroke-width="2" style="filter:drop-shadow(0 0 4px #86efac)"/>
    <rect x="44" y="{y}" width="364" height="84" rx="10" fill="#050c12" stroke="#14303c"/>
    <rect class="{glow}" x="44" y="{y}" width="364" height="84" rx="10" fill="#0b2a1f" fill-opacity=".55" stroke="#1f6b4a"/>
    <text class="at-mono at-step" x="58" y="{y + 22}" style="font-size:11px">{esc(when)}</text>
    <text class="at-mono at-w" x="140" y="{y + 22}" style="font-size:12px;font-weight:700">{esc(what)}</text>
    {"".join(f'<text class="at-mono at-dim" x="58" y="{y + 44 + j * 16}" style="font-size:11px">{esc(part)}</text>' for j, part in enumerate(_wrap(where, 46)[:2]))}
  </g>''')
        H = 44 + len(MEMORY) * 96 + 4
        return f'''<svg viewBox="0 0 420 {H}" role="img" aria-label="{MEMORY_ALT}">
  <rect x="1" y="1" width="418" height="{H - 2}" rx="14" fill="#03090e" stroke="#14303c"/>
  <text class="at-mono" x="14" y="26" style="font-size:11px">{js("// agent.memory: 5 entries, recalled in order")}</text>
  <path d="M24 62V{44 + 4 * 96 + 18}" stroke="#16323e" stroke-width="2"/>
  {"".join(nodes)}
</svg>'''
    for i, (when, what, where) in enumerate(MEMORY):
        x = 40 + i * 190
        ring, glow = window(i * step, (i + 1) * step, loop), window(i * step, (i + 1) * step, loop)
        dots = "".join(f'<rect x="{x + 14 + j * 9}" y="178" width="6" height="6" rx="1" fill="#67e8f9" fill-opacity="{.15 + ((i * 7 + j * 5) % 9) / 12:.2f}"/>' for j in range(16))
        nodes.append(f'''<g>
    <circle cx="{x + 8}" cy="52" r="7" fill="#050c12" stroke="#67e8f9" stroke-width="2"/><circle class="{ring}" cx="{x + 8}" cy="52" r="11" fill="none" stroke="#86efac" stroke-width="2" style="filter:drop-shadow(0 0 4px #86efac)"/>
    <rect x="{x}" y="72" width="172" height="120" rx="10" fill="#050c12" stroke="#14303c"/>
    <rect class="{glow}" x="{x}" y="72" width="172" height="120" rx="10" fill="#0b2a1f" fill-opacity=".55" stroke="#1f6b4a"/>
    <text class="at-mono at-step" x="{x + 14}" y="96" style="font-size:11px">{esc(when)}</text>
    <text class="at-mono at-w" x="{x + 14}" y="118" style="font-size:12px;font-weight:700">{esc(what)}</text>
    {"".join(f'<text class="at-mono at-dim" x="{x + 14}" y="{138 + j * 14}" style="font-size:10px">{esc(part)}</text>' for j, part in enumerate(_wrap(where, 24)[:3]))}
    {dots}
  </g>''')
    return f'''<svg viewBox="0 0 1000 214" role="img" aria-label="{MEMORY_ALT}">
  <rect x="1" y="1" width="998" height="212" rx="14" fill="#03090e" stroke="#14303c"/>
  <text class="at-mono" x="22" y="28" style="font-size:12px">{js("// agent.memory: 5 entries, recalled in order")}</text>
  <path d="M48 52H{40 + 4 * 190 + 8}" stroke="#16323e" stroke-width="2"/>
  {"".join(nodes)}
</svg>'''


# ------------------------------------------------------------------ activity (public contribution calendar)
ACT_FILE = HERE / "activity.json"


def load_activity():
    """Last year of daily contributions from GitHub's public calendar; falls back to the saved copy."""
    import urllib.request
    try:
        req = urllib.request.Request(f"https://github.com/users/{os.environ.get('PROFILE_USER', 'mufeee09')}/contributions",
                                     headers={"X-Requested-With": "XMLHttpRequest", "User-Agent": "profile-builder"})
        page = urllib.request.urlopen(req, timeout=30).read().decode()
        cells = re.findall(r'data-date="(\d{4}-\d\d-\d\d)" id="(contribution-day-component-\d+-\d+)" data-level="(\d)"', page)
        tips = dict(re.findall(r'<tool-tip[^>]*for="(contribution-day-component-\d+-\d+)"[^>]*>([^<]*)</tool-tip>', page))
        total = int(re.search(r"([\d,]+)\s+contributions?\s+in the last year", page).group(1).replace(",", ""))
        days = []
        for d, cid, lvl in cells:
            m = re.match(r"(\d+) contribution", tips.get(cid, ""))
            days.append([d, int(m.group(1)) if m else 0, int(lvl)])
        assert len(days) > 300, len(days)
        act = {"total": total, "days": sorted(days)}
        ACT_FILE.write_text(json.dumps(act) + "\n")
        return act
    except Exception as e:  # offline or the page changed: keep the last good copy
        print("activity: using saved copy:", e)
        return json.loads(ACT_FILE.read_text())


ACT = load_activity()
LEVEL = ["#0b1a22", "#0f4c5c", "#167f91", "#2bb8cc", "#7ef0ff"]


def act_stats():
    days = ACT["days"]
    active = sum(1 for _, c, _ in days if c)
    d, c, _ = max(days, key=lambda x: x[1])
    best = dt.date.fromisoformat(d)
    return [(f"{ACT['total']:,}", "contributions", "in the last year"), (str(active), "active days", f"of {len(days)}"),
            (str(c), "busiest day", f"{best:%b} {best.day}, {best.year}"), (str(data["longest_days"]), "longest streak", "days in a row")]


def _act_tile(x, y, w, h, big, v, lab, sub):
    return (f'<g transform="translate({x} {y})"><rect width="{w}" height="{h}" rx="10" fill="#050c12" stroke="#14303c"/>'
            f'<text x="12" y="{h * .52:.0f}" style="font:700 {big}px \'Segoe UI\',Helvetica,Arial,sans-serif;fill:#ecfeff">{esc(v)}</text>'
            f'<text class="at-mono at-key" x="{20 + len(v) * big * .56:.0f}" y="{h * .52:.0f}" style="font-size:{big * .48:.1f}px">{esc(lab)}</text>'
            f'<text class="at-mono at-dim" x="12" y="{h - 10}" style="font-size:{big * .43:.1f}px">{esc(sub)}</text></g>')


def activity(phone=False):
    days = ACT["days"]
    first = dt.date.fromisoformat(days[0][0])
    start = first - dt.timedelta(days=(first.weekday() + 1) % 7)  # weeks start on Sunday, like GitHub's graph
    weeks = (dt.date.fromisoformat(days[-1][0]) - start).days // 7 + 1
    show = 26 if phone else weeks
    cell, stepx = (11, 14) if phone else (14, 17)
    gx, gy = (36, 62) if phone else (62, 66)
    first_week = weeks - show
    rects, months, seen = [], [], set()
    for d, c, lvl in days:
        dd = dt.date.fromisoformat(d)
        w, wd = (dd - start).days // 7 - first_week, (dd.weekday() + 1) % 7
        if w < 0:
            continue
        x, y = gx + w * stepx, gy + wd * stepx
        tip = f"{c} contribution{'s' if c != 1 else ''} on {dd:%b} {dd.day}"
        rects.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" rx="2.5" fill="{LEVEL[lvl]}"><title>{tip}</title></rect>')
        if dd.day <= 7 and wd == 0 and (dd.year, dd.month) not in seen:
            seen.add((dd.year, dd.month))
            months.append(f'<text class="at-mono at-dim" x="{x}" y="{gy - 10}" style="font-size:{10 if phone else 11}px">{dd:%b}</text>')
    gw = show * stepx
    labels = "".join(f'<text class="at-mono at-dim" x="{gx - 8}" y="{gy + i * stepx + cell - 2}" text-anchor="end" style="font-size:{9 if phone else 10}px">{n}</text>'
                     for i, n in ((1, "Mon"), (3, "Wed"), (5, "Fri")))
    ly = gy + 7 * stepx + 4
    lx = gx + gw - 5 * (cell + 3) - 36
    legend = (f'<text class="at-mono at-dim" x="{lx - 6}" y="{ly + cell - 2}" text-anchor="end" style="font-size:10px">less</text>'
              + "".join(f'<rect x="{lx + i * (cell + 3)}" y="{ly}" width="{cell}" height="{cell}" rx="2.5" fill="{col}"/>' for i, col in enumerate(LEVEL))
              + f'<text class="at-mono at-dim" x="{lx + 5 * (cell + 3) + 4}" y="{ly + cell - 2}" style="font-size:10px">more</text>')
    scan = (f'<rect class="at-actscan" x="{gx - 3}" y="{gy - 3}" width="{cell + 6}" height="{6 * stepx + cell + 6}" rx="4" fill="#67e8f9" fill-opacity=".12" '
            f'stroke="#67e8f9" stroke-opacity=".75" style="filter:drop-shadow(0 0 6px #67e8f9);--sweep:{gw - stepx}px"/>')
    stats = act_stats()
    alt = (f"Contribution heatmap: {ACT['total']:,} contributions in the last year, {stats[1][0]} active days, "
           f"busiest day {stats[2][2]} with {stats[2][0]}, longest streak {stats[3][0]} days.")
    ty = gy + 7 * stepx + 30
    if phone:
        tiles = "".join(_act_tile(12 + (i % 2) * 202, ty + (i // 2) * 66, 194, 58, 20, *st) for i, st in enumerate(stats))
        H = ty + 2 * 66 + 6
        cap = js("// last 26 weeks · live from GitHub")
        return (f'<svg viewBox="0 0 420 {H}" role="img" aria-label="{esc(alt)} Showing the last 26 weeks.">'
                f'<rect x="1" y="1" width="418" height="{H - 2}" rx="14" fill="#03090e" stroke="#14303c"/>'
                f'<text class="at-mono" x="14" y="24" style="font-size:11px">{cap}</text>'
                f'{labels}{"".join(months)}{"".join(rects)}{scan}{legend}{tiles}</svg>')
    tiles = "".join(_act_tile(gx + i * 229, ty, 215, 62, 24, *st) for i, st in enumerate(stats))
    H = ty + 62 + 16
    cap = js(f"// {ACT['total']:,} contributions in the last year · live from GitHub")
    return (f'<svg viewBox="0 0 1000 {H}" role="img" aria-label="{esc(alt)}">'
            f'<rect x="1" y="1" width="998" height="{H - 2}" rx="14" fill="#03090e" stroke="#14303c"/>'
            f'<text class="at-mono" x="22" y="28" style="font-size:12px">{cap}</text>'
            f'{labels}{"".join(months)}{"".join(rects)}{scan}{legend}{tiles}</svg>')


# ------------------------------------------------------------------ contact
CONTACTS = [("portfolio", "mohamedmufeed.pages.dev", "https://mohamedmufeed.pages.dev/", '<circle r="8"/><path d="M-8 0H8M0 -8C-4 -4 -4 4 0 8M0 -8C4 -4 4 4 0 8"/>'),
            ("linkedin", "in/mohamed-mufeed-j", "https://www.linkedin.com/in/mohamed-mufeed-j/", '<rect x="-8" y="-8" width="16" height="16" rx="3"/><path d="M-4 -1V5M-4 -4.2V-4M0 5V-1M0 1.5C0 -1 4 -2 4 1V5"/>'),
            ("email", "mmufeed493@gmail.com", "mailto:mmufeed493@gmail.com", '<rect x="-8" y="-6" width="16" height="12" rx="2"/><path d="M-8 -5L0 1L8 -5"/>')]


def contact(cmd, val, href, icon, phone=False):
    if phone:
        return f'''<svg viewBox="0 0 124 118" role="img" aria-label="Open {cmd}: {esc(val)}">
  <rect x="1" y="1" width="122" height="116" rx="12" fill="#050c12" stroke="#1d4a58"/>
  <rect x="40" y="12" width="44" height="44" rx="11" fill="#0a1820" stroke="#16323e"/>
  <g transform="translate(62 34) scale(1.2)" fill="none" stroke="#67e8f9" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{icon}</g>
  <text class="at-mono" x="62" y="80" text-anchor="middle" style="font-size:{min(11, 112 / ((len(cmd) + 7) * .6)):.1f}px">{js(f"open.{cmd}()")}</text>
  <text class="at-mono at-str" x="62" y="100" text-anchor="middle" style="font-size:{min(10, 112 / (len(val) * .6)):.1f}px">{esc(val)}</text>
</svg>'''
    return f'''<svg viewBox="0 0 320 88" role="img" aria-label="Open {cmd}: {esc(val)}">
  <rect x="1" y="1" width="318" height="86" rx="12" fill="#050c12" stroke="#1d4a58"/>
  <rect x="16" y="22" width="44" height="44" rx="10" fill="#0a1820" stroke="#16323e"/>
  <g transform="translate(38 44)" fill="none" stroke="#67e8f9" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{icon}</g>
  <text class="at-mono" x="74" y="40" style="font-size:14px">{js(f"open.{cmd}()")}</text>
  <text class="at-mono at-str" x="74" y="62" style="font-size:12px">{esc(val)}</text>
  <path d="M292 38l9 7l-9 7" fill="none" stroke="#67e8f9" stroke-width="2" class="at-nudge"/>
</svg>'''


BASE_CSS = """
.at-mono{font-family:'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace;font-size:13px;fill:#cbd5e1;white-space:pre}
.at-dim{fill:#4f6d7c}.at-w{fill:#e6faff}.at-str{fill:#86efac}.at-key{fill:#67e8f9}.at-step{fill:#fdba74}.at-ok{fill:#86efac}.at-punc{fill:#7b93a3}.at-res{fill:#6b8fa0;font-size:11.5px}
.j-kw{fill:#c4a5ff}.j-fn{fill:#fdba74}.j-prop{fill:#e6faff}.j-id{fill:#e6faff}.j-key{fill:#67e8f9}.j-str{fill:#86efac}.j-num{fill:#f9a8d4}.j-lit{fill:#f9a8d4}.j-p{fill:#7b93a3}.j-com{fill:#5b7a89;font-style:italic}
.at-ml{font:700 10px 'JetBrains Mono',ui-monospace,Menlo,monospace;fill:#cfeff7;letter-spacing:1.5px;text-anchor:middle}
.at-tick{font:600 10px 'JetBrains Mono',ui-monospace,Menlo,monospace;fill:#4b8a9a;letter-spacing:1px;text-anchor:middle}
.at-top{fill:#163746}.at-lf{fill:#0b1d26}.at-rt{fill:#10303c}
.at-spin{animation:atspin .9s linear infinite}@keyframes atspin{to{transform:rotate(360deg)}}
.at-blink{animation:atblink 1.1s step-end infinite}@keyframes atblink{50%{opacity:.2}}
.at-ring{transform-box:view-box;animation:atspin 32s linear infinite}
.at-breathe{transform-box:fill-box;transform-origin:center;animation:atbreathe 3s ease-in-out infinite}@keyframes atbreathe{50%{transform:scale(1.18);opacity:.6}}
.at-scan{animation:atscan 7s linear infinite}@keyframes atscan{from{transform:translateY(-90px)}to{transform:translateY(800px)}}
.at-bob{animation:atbob 4s ease-in-out infinite}@keyframes atbob{50%{transform:translateY(-6px)}}
.at-nudge{animation:atnudge 1.4s ease-in-out infinite}@keyframes atnudge{50%{transform:translateX(4px)}}
.at-actscan{animation:atactscan 9s ease-in-out infinite alternate}@keyframes atactscan{from{transform:translateX(0)}to{transform:translateX(var(--sweep))}}
.at-fill{transform-box:fill-box;transform-origin:left;animation:atfill 3.5s ease-in-out infinite alternate}@keyframes atfill{from{transform:scaleX(.55)}to{transform:scaleX(1)}}
"""


def pv(desk, phone):
    """One README image: the desktop SVG, plus the phone SVG GitHub would swap in on narrow screens."""
    return f'<div class="pv"><div class="d">{desk}</div><div class="m">{phone}</div></div>'


HEADS = [('await agent.metrics({ user: "mufeee09" });', "live from GitHub"),
         ('await agent.activity({ range: "lastYear" });', "live from GitHub"),
         ("await agent.listProjects({ featured: true });", "4 of 11 results"),
         ("await agent.listTools({ registered: true });", "32 skills"),
         ('await agent.recall("career");', "agent.memory"),
         ('await agent.contact("mufeed");', "open a channel")]

FILES = {}  # file name -> (svg, its own timing CSS)


def make(name, fn, *a, **kw):
    start = len(CSS)
    svg = fn(*a, **kw)
    FILES[name] = (svg, CSS[start:])
    return svg


def section(name, fn, *a):
    return pv(make(name, fn, *a), make(f"{name}-phone", fn, *a, True))


SLUG = ["metrics", "activity", "projects", "tools", "memory", "contact"]
h = [pv(make(f"head-{SLUG[i]}", header, c, l), make(f"head-{SLUG[i]}-phone", header, c, l, True)) for i, (c, l) in enumerate(HEADS)]


def linked(href, svg):
    return f'<a href="{href}" target="_blank" rel="noopener">{svg}</a>' if href else svg


PSLUG = ["gloss", "vetsline", "dwell-deed", "iqbal-impex"]
CSLUG = ["portfolio", "linkedin", "email"]
cards = "".join(linked(p[6], pv(make(f"card-{PSLUG[i]}", card, i, p), make(f"card-{PSLUG[i]}-phone", card, i, p, True))) for i, p in enumerate(PROJECTS))
contacts = "".join(linked(c[2], pv(make(f"contact-{CSLUG[i]}", contact, *c), make(f"contact-{CSLUG[i]}-phone", contact, *c, phone=True))) for i, c in enumerate(CONTACTS))

body = f'''{pv(make("banner", banner, DESK), make("banner-phone", banner, PHONE))}
{h[0]}
{section("metrics", metrics)}
{h[1]}
{section("activity", activity)}
{h[2]}
<div class="grid2">{cards}</div>
{h[3]}
{section("tools", tools)}
{h[4]}
{section("memory", memory)}
{h[5]}
<div class="grid3">{contacts}</div>'''


def trim_font(text):
    """JetBrains Mono, cut down to the glyphs this file uses when fontTools is installed."""
    raw = (HERE / "fonts" / "jetbrains-mono.woff2").read_bytes()
    try:
        import io
        from fontTools import subset
        from fontTools.ttLib import TTFont
    except ImportError:
        return raw
    font = TTFont(io.BytesIO(raw))
    opts = subset.Options()
    opts.flavor = "woff2"
    sub = subset.Subsetter(opts)
    sub.populate(text=text + "0123456789")
    sub.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def standalone(svg, css):
    vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
    text = html.unescape("".join(re.findall(r">([^<>]+)<", svg)))
    style = BASE_CSS + "".join(css)
    if "at-mono" in svg or "at-ml" in svg or "at-tick" in svg:
        b64 = base64.b64encode(trim_font(text)).decode()
        style = f"@font-face{{font-family:'JetBrains Mono';font-weight:100 800;src:url(data:font/woff2;base64,{b64}) format('woff2')}}" + style
    return svg.replace("<svg ", f'<svg xmlns="http://www.w3.org/2000/svg" width="{vb.group(1)}" height="{vb.group(2)}" ', 1).replace(">", f"><style>{style}</style>", 1)


SVG_DIR.mkdir(exist_ok=True)
for name, (svg, css) in FILES.items():
    (SVG_DIR / f"{name}.svg").write_text(standalone(svg, css))

page = f'''<title>Agent Trace Profile</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;700&family=JetBrains+Mono:wght@400;600;700&display=swap">
<style>
/* Layout: the README top to bottom in one GitHub-width column; each block ships as its own animated SVG, with a phone version */
:root {{ --bg:#06090f; --gh:#0d1117; --line:#262b36; --fg:#e6e8ee; --muted:#8b93a7; --accent:#67e8f9;
  --display:"Space Grotesk","Segoe UI",system-ui,sans-serif; --mono:"JetBrains Mono",ui-monospace,Menlo,monospace; color-scheme:dark; }}
* {{ box-sizing:border-box; }}
body {{ background:var(--bg); color:var(--fg); font:15px/1.6 var(--display);
  padding-left:max(16px,env(safe-area-inset-left,0px)); padding-right:max(16px,env(safe-area-inset-right,0px)); padding-block:40px 64px; }}
.wrap {{ max-width:1012px; margin:0 auto; display:grid; gap:22px; }}
header {{ display:grid; gap:10px; max-width:72ch; }}
.eyebrow {{ font:600 12px/1 var(--mono); letter-spacing:.14em; text-transform:uppercase; color:var(--accent); }}
h1 {{ font-size:clamp(30px,5vw,44px); line-height:1.08; margin:0; text-wrap:balance; }}
header p {{ margin:0; color:var(--muted); }}
.toggle {{ display:inline-flex; border:1px solid var(--line); border-radius:999px; padding:3px; gap:3px; width:fit-content; }}
.toggle button {{ font:600 13px/1 var(--mono); color:var(--muted); background:none; border:0; border-radius:999px; padding:9px 16px; cursor:pointer; }}
.toggle button[aria-pressed="true"] {{ background:var(--accent); color:#04121a; }}
.toggle button:focus-visible {{ outline:2px solid var(--accent); outline-offset:2px; }}
.gh {{ background:var(--gh); border:1px solid var(--line); border-radius:8px; overflow:hidden; width:100%; margin:0 auto; transition:max-width .25s ease; }}
.gh-bar {{ padding:10px 14px; border-bottom:1px solid var(--line); font:13px/1 var(--mono); color:var(--muted); }}
.gh-bar b {{ color:var(--fg); }}
.gh-body {{ padding:24px; display:grid; gap:14px; }}
.gh-body svg {{ display:block; width:100%; height:auto; }}
/* GitHub never reflows side-by-side images, so the grids keep their columns at every width */
.grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }}
.grid3 {{ display:grid; grid-template-columns:repeat(3,1fr); gap:8px; }}
.gh-body a {{ display:block; border-radius:12px; }}
.gh-body a:focus-visible {{ outline:2px solid var(--accent); outline-offset:3px; }}
.pv .m {{ display:none; }}
.phone .gh {{ max-width:400px; }}
.phone .gh-body {{ padding:10px; }}
.phone .pv .d {{ display:none; }} .phone .pv .m {{ display:block; }}
@media (max-width:600px) {{ .pv .d {{ display:none; }} .pv .m {{ display:block; }} .gh-body {{ padding:10px; }} }}
.notes {{ color:var(--muted); max-width:76ch; font-size:14px; display:grid; gap:6px; }}
.notes b {{ color:var(--fg); font-weight:500; }}
.notes code {{ font-family:var(--mono); font-size:13px; color:var(--accent); }}
@media (prefers-reduced-motion:reduce) {{ svg * {{ animation:none !important; }} }}
{BASE_CSS}
__WINDOWS__
</style>
<div class="wrap" id="wrap">
<header>
  <span class="eyebrow">github.com/mufeee09 · agent trace · v4</span>
  <h1>Agent Trace, desktop and phone</h1>
  <p>Every wide section now has its own phone layout: a stacked banner, a 2×2 metrics grid, a two-column tool list, a vertical career timeline, and compact project cards and contact buttons. Use the switch to compare.</p>
</header>
<div class="toggle" role="group" aria-label="Preview size">
  <button type="button" id="view-desktop" aria-pressed="true">Desktop</button>
  <button type="button" id="view-phone" aria-pressed="false">Phone</button>
</div>
<div class="gh"><div class="gh-bar"><b>mufeee09</b> / README.md</div><div class="gh-body">
{body}
</div></div>
<div class="notes">
  <p><b>How the switch works on GitHub.</b> Each section becomes a <code>&lt;picture&gt;</code> with a phone source for narrow screens and the desktop image as the default, the same mechanism GitHub uses for light and dark images. The project cards and contact buttons stay side by side on GitHub, so their phone versions are made to read well at that small width.</p>
  <p><b>Valid JavaScript, timed to the frame.</b> Every code line is real JavaScript, and every typed line, spinner, check mark, beam and lit module clears before its loop restarts.</p>
</div>
</div>
<script>
(() => {{
  const wrap = document.getElementById('wrap');
  const d = document.getElementById('view-desktop'), p = document.getElementById('view-phone');
  const set = (phone) => {{
    wrap.classList.toggle('phone', phone);
    d.setAttribute('aria-pressed', String(!phone)); p.setAttribute('aria-pressed', String(phone));
    try {{ localStorage.setItem('at-view', phone ? 'phone' : 'desktop'); }} catch (e) {{}}
  }};
  d.addEventListener('click', () => set(false));
  p.addEventListener('click', () => set(true));
  try {{ if (localStorage.getItem('at-view') === 'phone') set(true); }} catch (e) {{}}
}})();
</script>
'''
page = page.replace("__WINDOWS__", "\n".join(CSS))
OUT.write_text(page)
assert page.count("<svg") == page.count("</svg>")
probe = js('await agent.listTools({ registered: true });')
assert 'class="j-kw">await' in probe and 'class="j-fn">listTools' in probe and 'class="j-key">registered' in probe and 'class="j-lit">true' in probe, probe
print("ok", len(CSS), "timed classes,", page.count("<svg"), "svgs")
