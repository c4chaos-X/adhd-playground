"""Build the weekly NYC show-deals page.

Reads data/programs.json (hand-kept: shows and their lottery / rush / discount
offers), adds New York Philharmonic concerts fetched from nyphil.org, works out
next week's (Mon–Sun) lottery deadlines from each offer's rule, and writes:

    <out>/index.html                 tiny hub for the repo's GitHub Pages
    <out>/nyc-show-deals/index.html  the page
    <out>/nyc-show-deals/data.json   the computed data

Usage: python build.py --out _site [--today 2026-12-13] [--offline]
No third-party packages needed. If nyphil.org can't be read, the build still
succeeds without those concerts.
"""

import argparse
import html
import json
import re
import sys
import urllib.request
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
HERE = Path(__file__).resolve().parent
DEFAULT_DAYS = [1, 2, 3, 4, 5, 6]  # Tue–Sun
UPCOMING_DAYS = 60  # list shows opening within this many days of next week


# ---------- lottery deadline rules ----------

def at(d, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime.combine(d, time(h, m), NY)


def iso(dt):
    return dt.isoformat() if dt else None


def daily_rounds(rule, perf_days):
    by_friday = set(rule.get("weekend_by_friday", []))
    out = []
    for perf in perf_days:
        if perf.weekday() in by_friday:
            back = (perf.weekday() - 4) % 7 or 7  # the Friday before
            close = at(perf - timedelta(days=back), rule["close"][1])
        else:
            close = at(perf + timedelta(days=rule["close"][0]), rule["close"][1])
        opens = at(perf + timedelta(days=rule["open"][0]), rule["open"][1]) if "open" in rule else None
        out.append({"perf": perf.isoformat(), "open": iso(opens), "close": iso(close)})
    return out


def weekly_round(rule, now):
    """The round whose deadline is the next one after `now`."""
    cdow, ctime = rule["close"]
    close = at(now.date(), ctime) + timedelta(days=(cdow - now.weekday()) % 7)
    if close <= now:
        close += timedelta(days=7)
    odow, otime = rule["open"]
    opens = at(close.date(), otime) - timedelta(days=(close.weekday() - odow) % 7 or 7)
    perf_week = close.date() + timedelta(days=7 - close.weekday())
    return {"perf": None, "perf_week": perf_week.isoformat(),
            "perf_week_end": (perf_week + timedelta(days=6)).isoformat(), "open": iso(opens), "close": iso(close)}


# ---------- New York Philharmonic ----------

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
NYPHIL = "https://www.nyphil.org"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (nyc-show-deals weekly build)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8", "ignore")


def season_year(season, month):
    """Season '2627': Aug–Dec are 2026, Jan–Jul are 2027."""
    return 2000 + int(season[:2]) if month >= 8 else 2000 + int(season[2:])


def parse_title_dates(title, season):
    """'Name - Dec 17–20 - NY Phil' / 'Name - Dec 31–Jan 2 - NY Phil' -> (name, start, end)."""
    parts = [p.strip() for p in title.split(" - ")]
    if len(parts) < 3:
        return None
    name, span = " - ".join(parts[:-2]), parts[-2]
    m = re.match(r"([A-Za-z]{3})\w*\.? (\d{1,2})(?:\s*[–-]\s*(?:([A-Za-z]{3})\w*\.? )?(\d{1,2}))?$", span)
    if not m:
        return None
    m1, d1, m2, d2 = m.group(1).lower(), int(m.group(2)), (m.group(3) or m.group(1)).lower(), m.group(4)
    if m1 not in MONTHS or m2 not in MONTHS:
        return None
    start = date(season_year(season, MONTHS[m1]), MONTHS[m1], d1)
    end = date(season_year(season, MONTHS[m2]), MONTHS[m2], int(d2)) if d2 else start
    return name, start, end


def text_of(page):
    page = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def parse_rush_dates(text, section):
    """Lines like 'Saturday, December 12, 7pm- Handel's Messiah' under a rush section."""
    i = text.find(section)
    if i < 0:
        return []
    j = text.find("eligible for this offer:", i)
    if j < 0:
        return []
    chunk = text[j + len("eligible for this offer:"):]
    chunk = re.split(r"There are no available|Get Rush|Student Rush|Phil for All", chunk)[0]
    out = []
    for m in re.finditer(r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day, ([A-Za-z]+) (\d{1,2}),? ([0-9:]+\s*[ap]m)\s*-\s*(.+?)(?=(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day,|$)", chunk):
        out.append({"month": m.group(1)[:3].lower(), "day": int(m.group(2)), "time": m.group(3).replace(" ", ""), "title": m.group(4).strip()})
    return out


def words(s):
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if len(w) > 2}


def nyphil_shows(today, horizon):
    home = fetch(NYPHIL + "/concerts-tickets/")
    slugs = sorted(set(re.findall(r'href="(/concerts-tickets/(\d{4})/[a-z0-9-]+)"', home)))
    shows = []
    for path, season in slugs:
        try:
            page = fetch(NYPHIL + path)
        except Exception as e:  # one bad page shouldn't sink the rest
            print(f"  nyphil: skip {path}: {e}", file=sys.stderr)
            continue
        t = re.search(r"<title>(.*?)</title>", page, re.S)
        got = t and parse_title_dates(re.sub(r"<[^>]+>", "", html.unescape(t.group(1))), season)
        if not got:
            continue
        name, start, end = got
        if end < today or start > horizon:
            continue
        shows.append({"id": "nyphil-" + path.rsplit("/", 1)[1], "name": name, "cat": "classical",
                      "venue": "David Geffen Hall", "starts": start.isoformat(), "ends": end.isoformat(),
                      "info": NYPHIL + path, "source": "nyphil.org",
                      "offers": ["nyphil-student", "nyphil-sameday", "nyphil-pfa"]})
    season = slugs[0][1] if slugs else f"{today.year % 100}{today.year % 100 + 1}"
    offers_text = text_of(fetch(NYPHIL + "/concerts-tickets/special-offers-and-discounts"))
    rush = {"student": parse_rush_dates(offers_text, "Student Rush"),
            "sameday": parse_rush_dates(offers_text, "Same Day Rush")}
    # attach eligible dates; a rush concert we didn't see on the home page becomes its own show
    for kind, lst in rush.items():
        for r in lst:
            if r["month"] not in MONTHS:
                continue
            d = date(season_year(season, MONTHS[r["month"]]), MONTHS[r["month"]], r["day"])
            best = max(shows, key=lambda s: len(words(s["name"]) & words(r["title"])), default=None)
            if not best or not (words(best["name"]) & words(r["title"])):
                best = {"id": "nyphil-" + re.sub(r"[^a-z0-9]+", "-", r["title"].lower()).strip("-"),
                        "name": r["title"], "cat": "classical", "venue": "David Geffen Hall",
                        "starts": d.isoformat(), "ends": d.isoformat(), "info": NYPHIL + "/concerts-tickets/event-calendar",
                        "source": "nyphil.org", "offers": ["nyphil-student", "nyphil-sameday", "nyphil-pfa"]}
                if d >= today:
                    shows.append(best)
            best.setdefault("rush_dates", {}).setdefault(kind, []).append(f"{d.isoformat()} {r['time']}")
    return shows


# ---------- build ----------

def resolve(offer, templates, platforms):
    o = dict(templates[offer]) if isinstance(offer, str) else dict(offer)
    o["platform_key"] = o["platform"]
    o["platform"] = platforms[o["platform"]]["name"]
    return o


def build(today, out, offline):
    data = json.loads((HERE / "data" / "programs.json").read_text(encoding="utf-8"))
    platforms, templates = data["platforms"], data["offer_templates"]
    now = datetime.combine(today, time(8, 0), NY)
    week_start = today + timedelta(days=7 - today.weekday())  # next Monday
    week = [week_start + timedelta(days=i) for i in range(7)]
    week_end = week[-1]
    horizon = week_end + timedelta(days=UPCOMING_DAYS)

    raw = list(data["shows"])
    if not offline:
        try:
            ny = nyphil_shows(today, horizon)
            print(f"  nyphil: {len(ny)} concerts")
            raw += ny
        except Exception as e:
            print(f"  nyphil: skipped ({e})", file=sys.stderr)

    shows = []
    for s in raw:
        ends = date.fromisoformat(s["ends"]) if s.get("ends") else None
        starts = date.fromisoformat(s["starts"]) if s.get("starts") else None
        if (ends and ends < week_start) or (starts and starts > horizon):
            continue
        days = s.get("days", DEFAULT_DAYS)
        perf_days = [d for d in week if d.weekday() in days
                     and (not ends or d <= ends) and (not starts or d >= starts)]
        offers = []
        for raw_offer in s["offers"]:
            o = resolve(raw_offer, templates, platforms)
            p = platforms[o["platform_key"]]
            if o["type"] == "lottery":
                rule = o.pop("rule", None) or p.get("default_rule")
                if not isinstance(raw_offer, str) and not raw_offer.get("rule") and not o.get("note"):
                    o["note"] = p.get("default_note")
                if not o.get("draw") and p.get("draw"):
                    o["draw"] = p["draw"]
                if rule and rule["type"] == "daily":
                    o["rounds"] = daily_rounds(rule, perf_days)
                elif rule and rule["type"] == "weekly":
                    o["rounds"] = [weekly_round(rule, now)]
                else:
                    o["rounds"] = None  # window unknown
            kind = o.pop("scrape", None)
            if kind:
                o["dates"] = [x for x in s.get("rush_dates", {}).get(kind, []) if x[:10] >= today.isoformat()]
            b = o.pop("blackout", None)
            if b and date.fromisoformat(b["from"]) <= week_end and date.fromisoformat(b["to"]) >= week_start:
                o["alert"] = b["msg"]
            o.pop("platform_key", None)
            offers.append(o)
        show = {k: s[k] for k in ("id", "name", "cat", "venue", "starts", "ends", "info", "note", "verify", "source") if s.get(k)}
        show["offers"] = offers
        show["this_week"] = bool(perf_days)
        shows.append(show)

    shows.sort(key=lambda s: (["broadway", "offbroadway", "opera", "ballet", "classical"].index(s["cat"]), s["name"].lower()))
    result = {
        "generated": datetime.now(NY).isoformat(timespec="minutes"),
        "verified_on": data["verified_on"],
        "week_start": week_start.isoformat(),
        "week_end": week_end.isoformat(),
        "shows": shows,
    }

    site = out / "nyc-show-deals"
    site.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(result, ensure_ascii=False, indent=1)
    (site / "data.json").write_text(payload, encoding="utf-8")
    template = (HERE / "template.html").read_text(encoding="utf-8")
    (site / "index.html").write_text(template.replace("/*DATA*/null", payload.replace("</", "<\\/")), encoding="utf-8")
    hub = out / "index.html"
    if not hub.exists():
        hub.write_text(HUB, encoding="utf-8")
    n_rounds = sum(len(o.get("rounds") or []) for s in shows for o in s["offers"])
    print(f"week {week_start} – {week_end}: {len(shows)} shows, {n_rounds} lottery rounds -> {site}")


HUB = """<!DOCTYPE html>
<html lang="zh"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ADHD Playground</title>
<style>body{font:16px/1.6 system-ui,sans-serif;max-width:640px;margin:48px auto;padding:0 20px;color:#222}a{color:#b4232a}</style>
</head><body><h1>🧪 ADHD Playground</h1><ul>
<li><a href="nyc-show-deals/">纽约演出抽签 / Rush / 优惠票清单</a></li>
</ul></body></html>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="_site")
    ap.add_argument("--today", help="YYYY-MM-DD, defaults to today in New York")
    ap.add_argument("--offline", action="store_true", help="skip fetching nyphil.org")
    a = ap.parse_args()
    today = date.fromisoformat(a.today) if a.today else datetime.now(NY).date()
    build(today, Path(a.out), a.offline)
