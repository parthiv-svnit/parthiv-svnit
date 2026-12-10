"""Build assets/dashboard.svg: a single, self-made GitHub stats dashboard.

Data comes from the GitHub GraphQL API (public data only), using GITHUB_TOKEN.
Sections: headline numbers, contribution heatmap, languages, commits by hour (IST).
"""
import datetime as dt
import json
import os
import pathlib
import urllib.request
from collections import Counter
from html import escape

LOGIN = os.environ.get("GH_LOGIN", "parthiv-svnit")
TOKEN = os.environ["GITHUB_TOKEN"]
TZ = dt.timezone(dt.timedelta(hours=5, minutes=30))  # IST
OUT = pathlib.Path(__file__).resolve().parents[2] / "assets" / "dashboard.svg"

# ---- theme (dark surface; categorical order validated with the dataviz validator) ----
SURFACE = "#0d1117"
RAISED = "#161b22"
HAIRLINE = "#21262d"
TEXT = "#e6edf3"
TEXT_2 = "#8b949e"
ACCENT_A, ACCENT_B = "#00d4ff", "#7c5cff"
SERIES = ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"]
OTHER = "#6e7681"
HEAT = ["#161b22", "#0f4a96", "#1b64be", "#338ced", "#84b9f3"]  # sequential blue, 0 -> most
FONT = "'Segoe UI', -apple-system, BlinkMacSystemFont, Helvetica, Arial, sans-serif"


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise RuntimeError(body["errors"])
    return body["data"]


def fetch():
    d = gql(
        """query($login:String!){ user(login:$login){ id
          contributionsCollection{ contributionCalendar{ totalContributions
            weeks{ contributionDays{ date contributionCount weekday } } } }
          repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC){
            totalCount
            nodes{ name stargazerCount
              languages(first:12, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name } } } } } } }""",
        login=LOGIN,
    )["user"]

    commit_times = []
    for repo in d["repositories"]["nodes"]:
        cursor = None
        while True:
            r = gql(
                """query($login:String!,$name:String!,$id:ID!,$after:String){
                  repository(owner:$login,name:$name){ defaultBranchRef{ target{ ... on Commit{
                    history(first:100, after:$after, author:{id:$id}){
                      nodes{ committedDate } pageInfo{ hasNextPage endCursor } } } } } } }""",
                login=LOGIN, name=repo["name"], id=d["id"], after=cursor,
            )["repository"]
            ref = r and r["defaultBranchRef"]
            if not ref:
                break
            h = ref["target"]["history"]
            commit_times += [n["committedDate"] for n in h["nodes"]]
            if not h["pageInfo"]["hasNextPage"]:
                break
            cursor = h["pageInfo"]["endCursor"]
    return d, commit_times


def streaks(days):
    counts = [c for _, c in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today not started yet: streak still alive
        i -= 1
    current = 0
    while i >= 0 and counts[i]:
        current += 1
        i -= 1
    return current, longest


def fmt(n):
    return f"{n:,}"


def text(x, y, s, size=14, fill=TEXT, weight=400, anchor="start", extra=""):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" {extra}>{escape(str(s))}</text>')


def build(d, commit_times):
    W, PAD = 1000, 40
    out = []
    cal = d["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    days = [(x["date"], x["contributionCount"]) for w in weeks for x in w["contributionDays"]]
    cur, longest = streaks(days)
    repos = d["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])
    langs = {e["node"]["name"] for r in repos["nodes"] for e in r["languages"]["edges"]}

    # ---------- header ----------
    out.append(text(PAD, 70, "GitHub activity", 30, TEXT, 700))
    today = dt.datetime.now(TZ)
    out.append(text(PAD, 98, f"Public contributions, last 12 months · updated {today:%d %b %Y}", 15, TEXT_2))

    # ---------- headline numbers ----------
    stats = [
        (fmt(cal["totalContributions"]), "contributions"),
        (f"{cur} day{'s' if cur != 1 else ''}", "current streak"),
        (f"{longest} days", "longest streak"),
        (fmt(len(commit_times)), "commits"),
        (f"{repos['totalCount']}", "public repos"),
        (fmt(stars), "stars") if stars else (f"{len(langs)}", "languages used"),
    ]
    col = (W - 2 * PAD) / len(stats)
    y0 = 140
    for i, (val, label) in enumerate(stats):
        x = PAD + i * col
        if i:
            out.append(f'<line x1="{x - 1:.1f}" y1="{y0}" x2="{x - 1:.1f}" y2="{y0 + 64}" stroke="{HAIRLINE}" stroke-width="1"/>')
        tx = x + (0 if i == 0 else 24)
        out.append(text(tx, y0 + 34, val, 32, TEXT, 700))
        out.append(text(tx, y0 + 60, label, 14, TEXT_2))

    # ---------- contribution heatmap ----------
    hy = 268
    out.append(text(PAD, hy, "Contributions", 18, TEXT, 600))
    nonzero = sorted(c for _, c in days if c)
    q = [nonzero[int(len(nonzero) * f)] for f in (0.25, 0.5, 0.75)] if nonzero else [1, 2, 3]

    def level(c):
        if c == 0:
            return 0
        return 1 + sum(c > t for t in q)

    gx0, gy0 = PAD + 36, hy + 42
    pitch = (W - PAD - gx0) / len(weeks)
    cell = pitch - 4
    last_month = None
    for wi, w in enumerate(weeks):
        x = gx0 + wi * pitch
        first = dt.date.fromisoformat(w["contributionDays"][0]["date"])
        if first.month != last_month and first.day <= 7 and wi < len(weeks) - 2:
            out.append(text(x, gy0 - 10, first.strftime("%b"), 12, TEXT_2))
            last_month = first.month
        elif last_month is None:
            last_month = first.month
        for day in w["contributionDays"]:
            y = gy0 + day["weekday"] * pitch
            out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="4" '
                       f'fill="{HEAT[level(day["contributionCount"])]}"/>')
    for wd, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(text(PAD, gy0 + wd * pitch + cell * 0.75, name, 12, TEXT_2))
    ly = gy0 + 7 * pitch + 18
    lx = W - PAD - 5 * (cell * 0.7 + 4) - 40
    out.append(text(lx - 8, ly + cell * 0.55, "Less", 12, TEXT_2, anchor="end"))
    for i, c in enumerate(HEAT):
        out.append(f'<rect x="{lx + i * (cell * 0.7 + 4):.1f}" y="{ly:.1f}" width="{cell * 0.7:.1f}" '
                   f'height="{cell * 0.7:.1f}" rx="3" fill="{c}"/>')
    out.append(text(lx + 5 * (cell * 0.7 + 4) + 4, ly + cell * 0.55, "More", 12, TEXT_2))
    # busiest day caption
    best = max(days, key=lambda x: x[1])
    if best[1]:
        bd = dt.date.fromisoformat(best[0])
        out.append(text(gx0, ly + cell * 0.55, f"Busiest day: {bd:%d %b %Y} · {best[1]} contributions", 12, TEXT_2))

    # ---------- languages ----------
    by = ly + 80
    half = (W - 2 * PAD - 64) / 2
    out.append(text(PAD, by, "Languages", 18, TEXT, 600))
    out.append(text(PAD, by + 22, "Share of code across public repos", 13, TEXT_2))
    sizes = Counter()
    for r in repos["nodes"]:
        for e in r["languages"]["edges"]:
            sizes[e["node"]["name"]] += e["size"]
    total = sum(sizes.values()) or 1
    top = sizes.most_common(5)
    rest = total - sum(s for _, s in top)
    parts = [(n, s, SERIES[i]) for i, (n, s) in enumerate(top)]
    if rest > 0:
        parts.append(("Other", rest, OTHER))
    bx, bw, bh, bar_y = PAD, half, 16, by + 44
    x = bx
    for i, (n, s, c) in enumerate(parts):
        w = bw * s / total
        gap = 2 if i < len(parts) - 1 else 0
        if w - gap > 0.5:
            out.append(f'<rect x="{x:.1f}" y="{bar_y}" width="{max(w - gap, 1):.1f}" height="{bh}" rx="4" fill="{c}"/>')
        x += w
    for i, (n, s, c) in enumerate(parts):
        colx = bx + (i % 2) * (half / 2)
        rowy = bar_y + bh + 34 + (i // 2) * 30
        out.append(f'<rect x="{colx:.1f}" y="{rowy - 11}" width="12" height="12" rx="3" fill="{c}"/>')
        out.append(text(colx + 20, rowy, n, 15, TEXT))
        out.append(text(colx + half / 2 - 24, rowy, f"{100 * s / total:.1f}%", 15, TEXT_2, anchor="end"))

    # ---------- commits by hour (IST) ----------
    cx0 = PAD + half + 64
    out.append(text(cx0, by, "When I commit", 18, TEXT, 600))
    out.append(text(cx0, by + 22, f"Commits by hour of day, IST · {fmt(len(commit_times))} commits", 13, TEXT_2))
    hours = Counter(dt.datetime.fromisoformat(t.replace("Z", "+00:00")).astimezone(TZ).hour for t in commit_times)
    peak = max(hours.values()) if hours else 1
    ch_top, ch_bot = by + 52, by + 180
    slot = half / 24
    bwid = slot - 4
    for g in (0.5, 1.0):  # recessive gridlines
        gy = ch_bot - (ch_bot - ch_top) * g
        out.append(f'<line x1="{cx0}" y1="{gy:.1f}" x2="{cx0 + half:.1f}" y2="{gy:.1f}" stroke="{HAIRLINE}" stroke-dasharray="3 4"/>')
        out.append(text(cx0 + half + 6, gy + 4, round(peak * g), 11, TEXT_2))
    peak_hour = max(range(24), key=lambda h: hours.get(h, 0))
    for h in range(24):
        v = hours.get(h, 0)
        bhgt = (ch_bot - ch_top) * v / peak
        x = cx0 + h * slot + 2
        if bhgt >= 1:
            r = min(4, bwid / 2, bhgt)
            y = ch_bot - bhgt
            # rounded top, square at the baseline
            out.append(f'<path d="M{x:.1f},{ch_bot} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} '
                       f'H{x + bwid - r:.1f} Q{x + bwid:.1f},{y:.1f} {x + bwid:.1f},{y + r:.1f} V{ch_bot} Z" '
                       f'fill="{SERIES[0] if h != peak_hour else ACCENT_A}"/>')
    out.append(f'<line x1="{cx0}" y1="{ch_bot}" x2="{cx0 + half:.1f}" y2="{ch_bot}" stroke="{TEXT_2}" stroke-opacity=".5"/>')
    for h in (0, 6, 12, 18, 23):
        out.append(text(cx0 + h * slot + slot / 2, ch_bot + 20, f"{h:02d}:00" if h != 23 else "23:00", 11, TEXT_2, anchor="middle"))
    if hours:
        px = cx0 + peak_hour * slot + slot / 2
        py = ch_bot - (ch_bot - ch_top) - 8
        label = f"Peak {peak_hour:02d}:00 · {hours[peak_hour]}"
        out.append(text(min(max(px, cx0 + 50), cx0 + half - 50), py, label, 12, TEXT, 600, anchor="middle"))

    H = int(ch_bot + 56)
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" role="img" aria-label="GitHub activity dashboard for {LOGIN}">'
        f'<defs><linearGradient id="acc" x1="0" x2="1"><stop offset="0" stop-color="{ACCENT_A}"/>'
        f'<stop offset="1" stop-color="{ACCENT_B}"/></linearGradient></defs>'
        f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="16" fill="{SURFACE}" stroke="{HAIRLINE}"/>'
        f'<rect x="{PAD}" y="0" width="{W - 2 * PAD}" height="3" rx="1.5" fill="url(#acc)"/>'
    )
    return head + "".join(out) + "</svg>\n"


if __name__ == "__main__":
    data, commits = fetch()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(build(data, commits), encoding="utf-8")
    print(f"wrote {OUT} · {len(commits)} commits")
