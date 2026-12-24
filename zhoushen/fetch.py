"""每小时从 kworb.net 读取周深的榜单数据，写进 site/data/。

规则：
- 每个平台单独抓、单独记时间。某个平台抓不到或页面不对，就完全保留它的旧数据和
  旧时间，只记下失败时间，其他平台照常更新。
- 只用 Python 标准库，不调用任何 AI 服务。

用法：python zhoushen/fetch.py [--data 目录] [--only itunes,apple]
"""
import argparse
import gzip
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

BASE = "https://kworb.net/"
UA = "Mozilla/5.0 (compatible; hourly-chart-reader/1.0)"
SPOTIFY_ID = "0BezPR1Hn38i8qShQKunSD"
ME = re.compile(r"zhou shen|周深|週深", re.I)
UTC = timezone.utc

REGION = {
    "hk": "香港", "mo": "澳门", "tw": "台湾", "cn": "中国大陆", "my": "马来西亚", "sg": "新加坡",
    "vn": "越南", "au": "澳大利亚", "nz": "新西兰", "ca": "加拿大", "us": "美国", "uk": "英国",
    "ie": "爱尔兰", "fr": "法国", "tr": "土耳其", "id": "印度尼西亚", "ph": "菲律宾", "th": "泰国",
    "jp": "日本", "kr": "韩国", "de": "德国", "it": "意大利", "es": "西班牙", "pt": "葡萄牙",
    "nl": "荷兰", "be": "比利时", "ch": "瑞士", "at": "奥地利", "se": "瑞典", "no": "挪威",
    "dk": "丹麦", "fi": "芬兰", "pl": "波兰", "cz": "捷克", "hu": "匈牙利", "gr": "希腊",
    "ro": "罗马尼亚", "bg": "保加利亚", "ru": "俄罗斯", "ua": "乌克兰", "by": "白俄罗斯",
    "kz": "哈萨克斯坦", "uz": "乌兹别克斯坦", "kg": "吉尔吉斯斯坦", "mn": "蒙古", "kh": "柬埔寨",
    "la": "老挝", "bn": "文莱", "in": "印度", "lk": "斯里兰卡", "np": "尼泊尔", "ae": "阿联酋",
    "sa": "沙特阿拉伯", "qa": "卡塔尔", "bh": "巴林", "om": "阿曼", "il": "以色列", "eg": "埃及",
    "za": "南非", "ng": "尼日利亚", "ke": "肯尼亚", "br": "巴西", "mx": "墨西哥", "ar": "阿根廷",
    "cl": "智利", "co": "哥伦比亚", "pe": "秘鲁", "lu": "卢森堡", "mt": "马耳他", "cy": "塞浦路斯",
    "ee": "爱沙尼亚", "lv": "拉脱维亚", "lt": "立陶宛", "sk": "斯洛伐克", "si": "斯洛文尼亚",
    "mu": "毛里求斯", "global": "全球", "ww": "全球",
}
CODE = {v: k for k, v in REGION.items() if k != "ww"}
SPOTIFY_REGIONS = ["global", "hk", "tw", "sg", "my", "vn", "id", "th", "au", "nz", "ca", "us"]


class Skip(Exception):
    """这次没有拿到可用的数据：保留旧数据和旧时间。"""


# ---------- 读取与解析 ----------

def get(path):
    """返回 (网页文字, 文件更新时间)。失败重试两次。"""
    err = None
    for i in range(3):
        if i:
            time.sleep(4 * i)
        try:
            req = urllib.request.Request(BASE + path, headers={
                "User-Agent": UA, "Accept-Encoding": "gzip", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(req, timeout=45) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                lm = r.headers.get("Last-Modified")
            time.sleep(0.4)
            when = parsedate_to_datetime(lm).astimezone(UTC) if lm else None
            return raw.decode("utf-8", "replace"), when
        except urllib.error.HTTPError as e:
            err = e
            if e.code in (404, 410):
                break
        except Exception as e:  # 断网、超时、压缩损坏等
            err = e
    raise Skip(f"{path} 打不开（{err}）")


def iso(t):
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def ts(s):
    return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())


def num(s):
    s = re.sub(r"[,\s+]", "", s or "")
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return float(s) if "." in s else int(s)


def text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def table(page):
    """页面里所有数据行，每行是单元格文字的列表。"""
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if cells:
            out.append(cells)
    return out


def title_time(page, fallback):
    """页面标题里的时间（EST/EDT）；没有就用文件更新时间。"""
    m = re.search(r"(\d{4}-\d\d-\d\d \d\d:\d\d) (EST|EDT)", page)
    if m:
        off = timedelta(hours=-5 if m.group(2) == "EST" else -4)
        return datetime.strptime(m.group(1), "%Y-%m-%d %H:%M").replace(tzinfo=timezone(off)).astimezone(UTC)
    if fallback:
        return fallback
    raise Skip("页面上没有更新时间")


def title_date(page):
    m = re.search(r'pagetitle">[^<]*?(\d{4})/(\d\d)/(\d\d)', page)
    if not m:
        raise Skip("页面上没有榜单日期")
    return "-".join(m.groups())


def song_name(entry):
    artist, _, title = entry.partition(" - ")
    title = title or artist
    if title.startswith("乖") and re.search(r"joey yung|容祖", entry, re.I):
        return "乖 (Live)（与容祖儿）"
    if title.startswith("如约 (出道"):
        return "如约"
    return {"大夢歸": "大梦归"}.get(title, title)


def ranked(page, least):
    """[(名次, '歌手 - 歌名', 整行)]。行数太少说明页面不对，当作没抓到。"""
    out = []
    for c in table(page):
        # 有的地区没有“变化”那一列，表格只有名次和歌名
        if len(c) >= 2 and c[0].isdigit():
            out.append((int(c[0]), c[2] if len(c) > 2 else c[1], c))
    if len(out) < least:
        raise Skip(f"榜单只有 {len(out)} 行，页面不完整")
    return out


def country_chart(kind, code):
    page, when = get(f"charts/{kind}/{code}.html")
    if not when:
        raise Skip("没有文件更新时间")
    songs = {}
    # 小地区的榜本来就短，所以下限放低；空页面仍会被拦下
    for pos, entry, _ in ranked(page, 5):
        if ME.search(entry):
            songs.setdefault(song_name(entry), pos)
    return songs, when


def many(jobs, what):
    """逐个地区抓取，返回 {地区: 结果} 和失败的地区。"""
    ok, bad = {}, []
    with ThreadPoolExecutor(3) as pool:  # 同时最多 3 个，不给 kworb 添负担
        for key, f in [(key, pool.submit(fn)) for key, fn in jobs]:
            try:
                ok[key] = f.result()
            except Skip as e:
                bad.append(key)
                print(f"    {key}：{e}")
    if not ok:
        raise Skip(f"{what}全部没抓到")
    return ok, bad


def add_point(points, t, rank):
    """名次记录 [[时间, 名次], …]。名次没变时只把末尾时间往后移，图形不变、文件不膨胀。"""
    if points and t <= points[-1][0]:
        return
    if len(points) >= 2 and points[-1][1] == rank == points[-2][1]:
        points[-1][0] = t
    else:
        points.append([t, rank])


def best_of(points, since=None):
    """points 里的最好名次；since 之前就开始、之后仍持续的名次也算在内。"""
    vals = [r for t, r in points if r is not None and (since is None or t >= since)]
    return min(vals) if vals else None


def missing(bad):
    return f"；{'、'.join(bad)}这次没抓到，仍是旧名次" if bad else ""


# ---------- 各平台 ----------

class Board:
    def __init__(self, root):
        self.root = Path(root)

    def load(self, name):
        return json.loads((self.root / name).read_text(encoding="utf-8"))

    def save(self, name, value):
        p = self.root / name
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
        os.replace(tmp, p)

    # 每个函数返回 (数据截至时间, 现在的情况)

    def global_rank(self):
        page, when = get("itunes/extended.html")
        rows = ranked(page.replace('<td class="mp text">', '<td></td><td class="mp text">'), 500)
        at = title_time(page, when)
        me = next((r for r in rows if r[1].lower() == "zhou shen"), None)
        if not me:
            raise Skip("榜单里没有找到 Zhou Shen")
        pos, points = me[0], num(me[2][-1])
        log = self.load("rank.json")
        if ts(iso(at)) > max(ts(r["at"]) for r in log):
            pack = lambda rs: [{"pos": r[0], "artist": r[1], "points": num(r[2][-1])} for r in rs]
            i = rows.index(me)
            rid = at.strftime("%Y%m%dT%H%MZ")
            self.save(f"lists/{rid}.json", {"top": pack(rows[:20]), "around": pack(rows[max(0, i - 10):i + 11])})
            log.append({"id": rid, "at": iso(at), "rank": pos, "points": points, "source": "kworb 自动读取", "list": True})
            self.save("rank.json", log)
        return iso(at), f"第 {pos}，{points} 分（按 Zhou Shen 这个名字）"

    def itunes(self):
        series = self.load("itunes.json")
        codes = {CODE[s["region"]] for s in series if s["region"] in CODE}
        try:  # 周深页面会列出所有上榜地区，用来发现新地区
            page, _ = get("itunes/artist/zhoushen.html")
            codes |= set(re.findall(r'/charts/itunes/([a-z]{2})\.html">#', page))
        except Skip as e:
            print("    周深页面：", e)
        ok, bad = many([(REGION.get(c, c.upper()), lambda c=c: country_chart("itunes", c)) for c in sorted(codes)], "各地 iTunes 榜")
        index = {(s["song"], s["region"]): s for s in series}
        for region, (songs, when) in ok.items():
            t = int(when.timestamp())
            for (song, reg), s in index.items():
                if reg == region:
                    add_point(s["points"], t, songs.pop(song, None))
                    s["at"] = max(s["at"], t)
            for song, pos in songs.items():
                series.append({"song": song, "region": region, "at": t, "points": [[t, pos]]})
        self.save("itunes.json", series)
        now = [s["points"][-1][1] for s in series if s["song"] == "Enough"]
        up = [r for r in now if r is not None]
        return iso(min(w for _, w in ok.values())), \
            f"《Enough》{len(up)} 个地区上榜，{up.count(1)} 个第 1" + missing(bad)

    def itunes_ww(self):
        page, _ = get("ww/")
        rows, date = ranked(page, 100), title_date(page)
        i = next((k for k, r in enumerate(rows) if r[1] == "Zhou Shen - Enough"), None)
        rec = {"id": date.replace("-", ""), "song": "Enough", "chart_date": date, "at": date + "T20:00:00Z",
               "rank": None, "points": None, "days": None, "peak": None, "around": []}
        if i is not None:
            c = rows[i][2]
            rec.update(rank=rows[i][0], days=num(c[3]), peak=num(c[4]), points=num(c[6]),
                       around=[{"pos": r[0], "title": r[1], "points": num(r[2][6])} for r in rows[max(0, i - 5):i + 6]])
        log = self.load("ww_itunes.json")
        if date < max(r["chart_date"] for r in log):
            raise Skip("读到的是更早的一期")
        self.save("ww_itunes.json", [r for r in log if r["chart_date"] != date] + [rec])
        return date, "《Enough》不在前 200 名" if i is None else f"《Enough》第 {rec['rank']}，{rec['points']:,} 分"

    def _spotify(self, kind):
        rows = self.load("spotify_charts.json")
        today = datetime.now(UTC).date()
        fresh = (today - timedelta(days=1 if kind == "daily" else 7)).isoformat()

        def one(code):
            page, _ = get(f"spotify/country/{code}_{kind}.html")
            found = [(p, song_name(e)) for p, e, _ in ranked(page, 20) if ME.search(e)]
            return title_date(page), min(found) if found else (None, None)

        # 已经是最新一期的地区不重复打开
        due = [r for r in rows if r[f"{kind}_date"] < fresh]
        if not due:
            return None
        ok, bad = many([(r["region"], lambda r=r: one(CODE[r["region"]])) for r in due], "各地 Spotify 榜")
        for r in rows:
            if r["region"] not in ok:
                continue
            date, (pos, song) = ok[r["region"]]
            if date < r[f"{kind}_date"]:
                continue
            r[f"{kind}_date"], r[f"{kind}_rank"], r[f"{kind}_song"] = date, pos, song
            if kind == "daily":
                add_point(r["points"], ts(date + "T12:00:00Z"), pos)
            if pos is not None and (r["best_rank"] is None or pos < r["best_rank"]):
                r["best_rank"], r["best_song"], r["best_date"] = pos, song, date
        self.save("spotify_charts.json", rows)
        up = [r["region"] for r in rows if r[f"{kind}_rank"] is not None]
        result = f"{'、'.join(up)}上榜" if up else f"{len(rows)} 个榜均未上榜"
        return min(r[f"{kind}_date"] for r in rows), result + missing(bad)

    def spotify_daily(self):
        return self._spotify("daily")

    def spotify_weekly(self):
        return self._spotify("weekly")

    def spotify_listeners(self):
        # 每页 2500 人，名次会在相邻页之间移动，从上次那页找起
        meta = self.load("meta.json")
        last = meta.get("listeners_page", 7)
        for n in sorted(range(1, 9), key=lambda n: abs(n - last)):
            try:
                page, when = get("spotify/listeners.html" if n == 1 else f"spotify/listeners{n}.html")
            except Skip:
                continue
            m = re.search(r"<tr>(?:(?!</tr>).)*artist/" + SPOTIFY_ID + r"(?:(?!</tr>).)*</tr>", page, re.S)
            if m:
                break
        else:
            raise Skip("月听众榜里没有找到周深")
        c = table(m.group(0))[0]
        value, peak = num(c[2]), num(c[4])
        if not value or not when:
            raise Skip("月听众数字不对")
        hist = self.load("metrics.json")
        mine = [r for r in hist if r["series"] == "spotify_listeners"]
        if value != mine[-1]["value"] and iso(when) > mine[-1]["at"]:
            hist.append({"series": "spotify_listeners", "at": iso(when), "value": value})
            self.save("metrics.json", hist)
        recs = self.load("records.json")
        for r in recs:
            if r["series"] == "spotify_listeners" and peak and peak > (r["best"] or 0):
                r["best"] = peak
                self.save("records.json", recs)
        if n != last:
            meta["listeners_page"] = n
            self.save("meta.json", meta)
        return iso(when), f"{value:,}，历史最高 {peak:,}" if peak else f"{value:,}"

    def _other(self, platform, kind):
        rows = self.load("other_charts.json")
        mine = [r for r in rows if r["platform"] == platform]
        codes = {CODE[r["region"]] for r in mine}
        try:
            page, _ = get("itunes/artist/zhoushen.html")
            codes |= set(re.findall(rf'/charts/{kind}/([a-z]{{2}})\.html">#', page))
        except Skip as e:
            print("    周深页面：", e)
        ok, bad = many([(REGION.get(c, c.upper()), lambda c=c: country_chart(kind, c)) for c in sorted(codes)], f"各地 {platform} 榜")
        for region, (songs, when) in ok.items():
            r = next((r for r in mine if r["region"] == region), None)
            if not r:
                r = {"id": f"{kind}-{region}", "platform": platform, "region": region, "best_rank": None, "points": []}
                rows.append(r)
                mine.append(r)
            song, pos = min(songs.items(), key=lambda x: x[1]) if songs else (None, None)
            r.update(rank=pos, song=song, as_of=iso(when))
            add_point(r["points"], int(when.timestamp()), pos)
            if pos is not None and (r["best_rank"] is None or pos < r["best_rank"]):
                r["best_rank"] = pos
        self.save("other_charts.json", rows)
        up = [r for r in mine if r["rank"] is not None]
        names = "、".join(dict.fromkeys(f"《{r['song']}》" for r in up))
        return iso(min(w for _, w in ok.values())), \
            (f"{names}{len(up)} 个地区上榜" if up else f"{len(mine)} 个地区均未上榜") + missing(bad)

    def apple(self):
        return self._other("Apple Music", "apple_s")

    def shazam(self):
        return self._other("Shazam", "shazam")

    def spotify_artist(self):
        """kworb 的单曲累计播放。kworb 很久才更新一次这页，只有它更新了才记。"""
        page, _ = get(f"spotify/artist/{SPOTIFY_ID}_songs.html")
        m = re.search(r"Last updated: (\d{4})/(\d\d)/(\d\d)", page)
        if not m:
            raise Skip("页面上没有更新日期")
        date = "-".join(m.groups())
        at = date + "T23:59:00Z"
        old = next(p for p in self.load("platforms.json") if p["id"] == "spotify_artist")
        if at <= old["as_of"]:
            return None  # kworb 没有比现有记录更新的数字
        songs = {c[0].lstrip("* "): num(c[1]) for c in table(page) if len(c) >= 3 and num(c[1])}
        hist, hit = self.load("song_history.json"), 0
        for top in self.load("spotify_top.json"):
            n = next((v for k, v in songs.items() if k == top["song"] or k.startswith(top["song"] + " (")), None)
            if n:
                hist.append({"song": top["song"], "at": at, "streams": n})
                hit += 1
        if not hit:
            raise Skip("没有找到热门歌曲")
        self.save("song_history.json", hist)
        log = self.load("enough_streams.json")
        n = next((v for k, v in songs.items() if k == "Enough"), None)
        if n and n > log[-1]["streams"] and at > log[-1]["at"]:
            log.append({"id": date.replace("-", "") + "T2359Z", "at": at, "day": date, "song": "Enough", "source": "kworb", "streams": n})
            self.save("enough_streams.json", log)
        return at, "热门前 10 首累计播放量（kworb）"


AUTO = ["global_rank", "itunes", "itunes_ww", "spotify_daily", "spotify_weekly", "spotify_listeners",
        "apple", "shazam", "spotify_artist"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).parent / "site" / "data"))
    ap.add_argument("--only", help="只抓这些平台，逗号分隔")
    a = ap.parse_args()
    board = Board(a.data)
    names = a.only.split(",") if a.only else AUTO
    lines, good = [], 0
    for name in names:
        now = iso(datetime.now(UTC))
        print(name)
        try:
            got, err = getattr(board, name)(), None
        except Skip as e:
            got, err = None, str(e)
        except Exception as e:  # 页面改版等意外也不能影响别的平台
            got, err = None, f"页面格式变了（{type(e).__name__}: {e}）"
        plats = board.load("platforms.json")
        p = next(p for p in plats if p["id"] == name)
        if err:
            p["failed_at"] = now
        else:
            good += 1
            p.pop("failed_at", None)
            p["captured"] = now if got else p["captured"]
            if got and got[0] >= (p["as_of"] or ""):
                p["as_of"], p["result"] = got
        board.save("platforms.json", plats)
        line = f"{p['platform']}：" + (f"没抓到，保留旧数据（{err}）" if err else f"成功，数据截至 {p['as_of']}，{p['result']}" if got else "kworb 没有更新的数字，保留旧数据")
        lines.append(line)
        print("  " + line)
        if err:
            print(f"::warning::{line}")
    meta = board.load("meta.json")
    meta["checked"] = iso(datetime.now(UTC))
    board.save("meta.json", meta)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### 抓取结果\n\n" + "\n".join("- " + x for x in lines) + "\n")
    print(f"\n{good}/{len(names)} 个平台成功")
    return 0


if __name__ == "__main__":
    sys.exit(main())
