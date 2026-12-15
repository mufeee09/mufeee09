"""Renders the frontier profile SVGs.

Reads live numbers from GitHub (when GITHUB_TOKEN is set), saves them to data.json,
fills the {{placeholders}} in templates/, embeds the fonts each file uses, and writes svg/.
Without a token it re-renders from the numbers already in data.json.

    python frontier/build.py
"""
import base64
import datetime as dt
import json
import os
import re
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
USER = os.environ.get("PROFILE_USER", "mufeee09")
TOKEN = os.environ.get("GITHUB_TOKEN")
DUBAI = dt.timezone(dt.timedelta(hours=4))

FONTS = {  # family, file, style, detection pattern
    "alfa": ("Alfa Slab One", "alfa-slab-one.woff2", "normal", r"f-slab|Alfa Slab One"),
    "oswald": ("Oswald", "oswald.woff2", "normal", r"f-cond|Oswald"),
    "fell": ("IM Fell English", "im-fell-english.woff2", "normal", r"f-print|'IM Fell English'|\"IM Fell English\""),
    "fell-italic": ("IM Fell English", "im-fell-english-italic.woff2", "italic", None),
    "fell-sc": ("IM Fell English SC", "im-fell-english-sc.woff2", "normal", r"f-sc|IM Fell English SC"),
    "cedarville": ("Cedarville Cursive", "cedarville-cursive.woff2", "normal", r"f-hand|jr-hand|lg-hand|Cedarville"),
}


def gql(query, variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def streaks(days):
    """days: sorted list of (date, count). Returns longest (length, start, end) and current length."""
    best, run, start = (0, None, None), 0, None
    for d, c in days:
        if c > 0:
            run, start = (run + 1, start) if run else (1, d)
            if run > best[0]:
                best = (run, start, d)
        else:
            run = 0
    # current streak: today may still be empty, so count back from yesterday in that case
    current = 0
    tail = days[:-1] if days and days[-1][1] == 0 else days
    for _, c in reversed(tail):
        if c == 0:
            break
        current += 1
    return best, current


def fetch():
    q = """query($login:String!){user(login:$login){createdAt
      repositories(privacy:PUBLIC, ownerAffiliations:OWNER, first:1, orderBy:{field:PUSHED_AT,direction:DESC}){totalCount nodes{name pushedAt}}}}"""
    u = gql(q, {"login": USER})["user"]
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    now = dt.datetime.now(dt.timezone.utc)
    total, days = 0, []
    cal_q = """query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){contributionsCollection(from:$from,to:$to){
      contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}"""
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        cal = gql(cal_q, {"login": USER, "from": start.isoformat(), "to": end.isoformat()})["user"]["contributionsCollection"]["contributionCalendar"]
        total += cal["totalContributions"]
        days += [(dt.date.fromisoformat(d["date"]), d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    days = sorted({d: c for d, c in days}.items())
    (n, s, e), current = streaks(days)
    repo = (u["repositories"]["nodes"] or [{}])[0]
    return {
        "contributions": total,
        "longest_days": n,
        "longest_start": s.isoformat() if s else None,
        "longest_end": e.isoformat() if e else None,
        "current_days": current,
        "public_repos": u["repositories"]["totalCount"],
        "last_push_repo": repo.get("name", ""),
        "last_push_at": repo.get("pushedAt", ""),
    }


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def values(data, today):
    s, e = dt.date.fromisoformat(data["longest_start"]), dt.date.fromisoformat(data["longest_end"])
    rng = f"{s:%b} {s.day} to {e:%b} {e.day}" + ("" if e.year == today.year else f", {e.year}")
    pushed = dt.datetime.fromisoformat(data["last_push_at"].replace("Z", "+00:00")).astimezone(DUBAI)
    return {
        "today": f"{today:%B} {ordinal(today.day)}, {today.year}",
        "contributions": f"{data['contributions']:,}",
        "longest_days": str(data["longest_days"]),
        "longest_range": rng,
        "public_repos": str(data["public_repos"]),
        "last_push": f"{data['last_push_repo'].upper()} · {pushed:%b} {pushed.day}".upper(),
    }


def trim(font_bytes, text):
    """Keep only the glyphs this SVG uses (needs fontTools + brotli); otherwise embed the whole Latin font."""
    try:
        import io
        from fontTools import subset
        from fontTools.ttLib import TTFont
    except ImportError:
        return font_bytes
    font = TTFont(io.BytesIO(font_bytes))
    opts = subset.Options()
    opts.flavor = "woff2"
    opts.layout_features = ["kern", "liga"]
    s = subset.Subsetter(opts)
    s.populate(text=text)
    s.subset(font)
    buf = io.BytesIO()
    font.save(buf)
    return buf.getvalue()


def font_css(svg):
    # ignore the shared .f-* class definitions; only fonts the drawing actually uses count
    svg = re.sub(r"\.f-slab\{.*?\.f-hand\{[^}]*\}", "", svg)
    text = "".join(re.findall(r">([^<>]+)<", svg)) + "0123456789"
    rules = []
    for key, (family, file, style, pattern) in FONTS.items():
        if pattern is None:  # italic Fell: only when Fell text is italic
            if not (re.search(FONTS["fell"][3], svg) and "italic" in svg):
                continue
        elif not re.search(pattern, svg):
            continue
        b64 = base64.b64encode(trim((HERE / "fonts" / file).read_bytes(), text)).decode()
        weight = "200 700" if key == "oswald" else "400"
        rules.append(f"@font-face{{font-family:'{family}';font-style:{style};font-weight:{weight};src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
    return "<style>" + "".join(rules) + "</style>" if rules else ""


def main():
    data_file = HERE / "data.json"
    data = json.loads(data_file.read_text())
    if TOKEN:
        data = fetch()
        data_file.write_text(json.dumps(data, indent=2) + "\n")
    vals = values(data, dt.datetime.now(DUBAI).date())
    out = HERE / "svg"
    out.mkdir(exist_ok=True)
    for tpl in sorted((HERE / "templates").glob("*.svg")):
        svg = tpl.read_text()
        svg = re.sub(r"{{(\w+)}}", lambda m: vals[m.group(1)], svg)
        assert "{{" not in svg, tpl.name
        svg = svg.replace("<!--FONTS-->", font_css(svg), 1)
        (out / tpl.name).write_text(svg)
    print(f"rendered {len(list(out.glob('*.svg')))} SVGs:", vals)


if __name__ == "__main__":
    main()
