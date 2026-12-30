"""每小时从 kworb.net 和各平台的公开网页读取周深的榜单数据，写进 site/data/。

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
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import spotify_page

BASE = "https://kworb.net/"
UA = "Mozilla/5.0 (compatible; hourly-chart-reader/1.0)"
SPOTIFY_ID = "0BezPR1Hn38i8qShQKunSD"
# 重点跟踪的新专辑《Shen》：歌名 → (platforms.json 里的编号，播放量文件，Spotify 上线日 UTC)。上线日也是海报的 Day 1，和 app.js 的 SONGS 一致
ALBUM = "SHEN"
TRACKS = {
    "Enough": ("spotify_track", "enough_streams.json", "2026-12-21"),
    "Edge of the Knife": ("spotify_knife", "knife_streams.json", "2026-12-26"),
    "Something": ("spotify_something", "something_streams.json", "2026-12-28"),
    "Headlights": ("spotify_headlights", "headlights_streams.json", "2026-12-28"),
    "Smile": ("spotify_smile", "smile_streams.json", "2026-12-28"),
    "Dumb": ("spotify_dumb", "dumb_streams.json", "2026-12-28"),
}
NEW = list(TRACKS)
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


# 国内榜单：榜名和它在平台网址里的编号。榜名要和 tme_history.json 里已有的一致
QQ_CHARTS = {"飙升榜": 62, "热歌榜": 26, "新歌榜": 27, "流行指数榜": 4, "听歌识曲榜": 67, "内地榜": 5,
             "香港地区榜": 59, "台湾地区榜": 61, "影视金曲榜": 29, "综艺新歌榜": 64, "国风热歌榜": 65,
             "K歌金曲榜": 36, "抖音热歌榜": 60, "动漫音乐榜": 72}
KUGOU_CHARTS = {"酷狗飙升榜": 6666, "酷狗TOP500": 8888, "内地榜": 31308, "香港地区榜": 31313, "台湾地区榜": 54848,
                "短视频热歌榜": 52144, "ACG新歌榜": 33162, "综艺新歌榜": 46910, "影视金曲榜": 33163,
                "80后热歌榜": 49225, "90后热歌榜": 49223, "00后热歌榜": 49224}
KUWO_CHARTS = {"飙升榜": 93, "热歌榜": 16, "新歌榜": 17, "流行趋势榜": 187, "畅销榜": 145, "短视频热歌榜": 158,
               "古风音乐榜": 278, "热评榜": 284}
KUGOU_PAGES = 5  # 每页 22 首，查前 110 名


class Skip(Exception):
    """这次没有拿到可用的数据：保留旧数据和旧时间。"""


# ---------- 读取与解析 ----------

def get(path):
    """返回 (网页文字, 文件更新时间)。path 是 kworb 的路径或完整网址。失败重试两次。"""
    err = None
    for i in range(3):
        if i:
            time.sleep(4 * i)
        try:
            req = urllib.request.Request(path if "://" in path else BASE + path, headers={
                "User-Agent": UA, "Accept-Language": "en-US,en", "Accept-Encoding": "gzip", "Cache-Control": "no-cache"})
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
    for s in NEW:
        if title.casefold() == s.casefold():
            return s
    if title.startswith("乖") and re.search(r"joey yung|容祖", entry, re.I):
        return "乖 (Live)（与容祖儿）"
    if title.startswith("如约 (出道"):
        return "如约"
    return {"大夢歸": "大梦归"}.get(title, title)


def is_album(name):
    """榜单上的专辑名是不是《Shen》（现在是第一批六首的 EP）。之前的“SHEN - Single”和旧专辑“Shenself”都不算。"""
    return re.fullmatch(r"shen( - ep)?", name.strip(), re.I) is not None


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


def spotify_slot(now, hour=16, minute=10):
    """最近一次过去的美东 16:10（或指定的钟点）。Spotify 每天约美东 16 点公布新的播放量。"""
    t = now.astimezone(ZoneInfo("America/New_York"))
    slot = t.replace(hour=hour, minute=minute, second=0, microsecond=0)
    return iso(slot if t >= slot else slot - timedelta(days=1))


def spotify_done(at):
    """at 这条记录是不是最近一次公布的数字。Spotify 有时会早几个小时公布，所以 13:10 以后读到的新数字也算。"""
    return at >= spotify_slot(datetime.fromtimestamp(ts(spotify_slot(datetime.now(UTC))), UTC), 13, 10)


def add_metric(hist, series, at, value):
    """数值没变时只把最后一次的时间往后移，不重复堆记录。"""
    mine = [r for r in hist if r["series"] == series]
    if mine and at <= mine[-1]["at"]:
        return
    if len(mine) >= 2 and mine[-1]["value"] == value == mine[-2]["value"]:
        mine[-1]["at"] = at
    else:
        hist.append({"series": series, "at": at, "value": value})


def amount(s):
    """'6.31M'、'221 thousand'、'34,275' → 整数"""
    m = re.match(r"([\d.,]+)\s*(K|M|B|thousand|million|billion)?", s)
    unit = {"K": 1e3, "t": 1e3, "M": 1e6, "m": 1e6, "B": 1e9, "b": 1e9}
    return round(float(m.group(1).replace(",", "")) * (unit[m.group(2)[0]] if m.group(2) else 1))


def by_me(artists):
    """歌手栏里有没有周深本人（“周深的小圈”之类的不算）。"""
    return "周深" in [re.sub(r"\s*[(（].*", "", a).strip() for a in re.split(r"[、,，/&;；]", artists)]


def plain(song):
    """去掉“（与某某）”这类附注和大小写差别，用来认出同一首歌。"""
    return re.sub(r"（[^）]*）$", "", song).strip().casefold()


def song_ranks(r, kind, songs):
    """记下每首歌在这个地区的当前名次和最高名次；掉出榜单的当前名次变成 None。"""
    log = r.setdefault("songs", {})
    for song in {*log, *songs}:
        one, pos = log.setdefault(song, {}), songs.get(song)
        one[kind] = pos
        if pos is not None:
            one["best"] = min(pos, one.get("best") or pos)


def json_in(page, mark):
    """取出网页里 mark 后面的那段 JSON。"""
    m = re.search(mark + r"\s*=\s*(?=\{)", page)
    if not m:
        raise Skip("网页里没有数据")
    return json.JSONDecoder().raw_decode(re.sub(r":undefined\b", ":null", page[m.end():]))[0]


def video_views(node, vid):
    """在 YouTube 页面数据里找某个视频的播放量；同时有精确数和约数时取精确数。"""
    found = []

    def walk(o):
        if isinstance(o, dict):
            if vid in (o.get("videoId"), o.get("contentId")):
                found.extend(re.findall(r'"([\d.,]+ ?(?:K|M|B|thousand|million|billion)?) views"', json.dumps(o)))
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(node)
    exact = [x for x in found if re.fullmatch(r"[\d,]+ ?", x)]
    return amount((exact or found)[0]) if found else None


def rollup(named, rest):
    """六首歌的情况合成一句话：named 是 {歌名: 说明}，没有说明的歌合在最后。"""
    out = [f"《{s}》{named[s]}" for s in NEW if s in named]
    left = [s for s in NEW if s not in named]
    if left:
        out.append(("其余 %d 首" % len(left) if out else "六首新歌") + rest)
    return "；".join(out)


def missing(bad):
    return f"；{'、'.join(bad)}这次没抓到，仍是旧名次" if bad else ""


# ---------- 各平台 ----------

class Board:
    def __init__(self, root, force=False):
        self.root = Path(root)
        self.force = force  # 点名只抓某些平台时，Spotify 不看钟点，马上读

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

    def itunes_page(self):
        """kworb 的周深总结页：每首歌、每张专辑在各地的名次和 24 小时变化。"""
        page, when = get("itunes/artist/zhoushen.html")
        names = {"itu": "iTunes", "spo": "Spotify", "app": "Apple Music", "you": "YouTube", "sha": "Shazam", "dee": "Deezer"}
        items = []
        for block in ("songs", "albums"):
            m = re.search(rf"<div id='{block}'.*?</table>", page, re.S)
            for title, body in re.findall(r'<div class="wrap"><b>(.*?)</b></div>(.*?)</td>', m.group(0) if m else "", re.S):
                title = text(title)
                rows = []
                for cls, href, pos, place, change in re.findall(
                        r'<div class="([^"]*)"><a [^>]*?href="([^"]+)">#(\d+) ([^<]+)</a>(?:\s*<span class="change24">\(([^)]*)\)</span>)?', body):
                    cls = cls.split()
                    code = re.search(r"/([a-z]+)(?:_\w+)?\.html", href)
                    rows.append({"service": next((names[c] for c in cls if c in names), "其他"),
                                 "region": REGION.get(code.group(1) if code else "", text(place)),
                                 "rank": int(pos), "change": change, "dupe": "dupe" in cls})
                if rows:
                    album = block == "albums"
                    items.append({"title": re.sub(r"^Album: ", "", title) if album else song_name("Zhou Shen - " + title),
                                  "album": album, "rows": rows})
        if not items:
            raise Skip("总结页上没有读到歌曲")
        self.save("itunes_page.json", items)
        albums = sum(i["album"] for i in items)
        return iso(title_time(page, when)), f"{len(items) - albums} 首歌" + (f"、{albums} 张专辑" if albums else "") + "在榜"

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
        lines = {}
        for song in NEW:
            up = [r for r in (s["points"][-1][1] for s in series if s["song"] == song) if r is not None]
            if up:
                lines[song] = f"{len(up)} 个地区上榜，{up.count(1)} 个第 1"
        return iso(min(w for _, w in ok.values())), rollup(lines, "未上榜") + missing(bad)

    def itunes_albums(self):
        """专辑《Shen》在各地 iTunes 专辑榜的名次。查六首新歌上过榜的地区，再加上周深页面列出的地区。"""
        series = self.load("itunes_albums.json")
        codes = {CODE[s["region"]] for s in self.load("itunes.json") + series if s["song"] in (*NEW, ALBUM) and s["region"] in CODE}
        try:
            page, _ = get("itunes/artist/zhoushen.html")
            codes |= set(re.findall(r'/charts/aitunes/([a-z]{2})\.html">#', page))
        except Skip as e:
            print("    周深页面：", e)
        ok, bad = many([(REGION.get(c, c.upper()), lambda c=c: country_chart("aitunes", c)) for c in sorted(codes)], "各地 iTunes 专辑榜")
        index = {s["region"]: s for s in series}
        for region, (albums, when) in ok.items():
            t, pos = int(when.timestamp()), next((p for name, p in albums.items() if is_album(name)), None)
            s = index.get(region)
            if s:
                add_point(s["points"], t, pos)
                s["at"] = max(s["at"], t)
            elif pos is not None:
                series.append({"song": ALBUM, "region": region, "at": t, "points": [[t, pos]]})
        self.save("itunes_albums.json", series)
        up = [s["points"][-1][1] for s in series if s["points"][-1][1] is not None]
        return iso(min(w for _, w in ok.values())), \
            (f"{len(up)} 个地区上榜，{up.count(1)} 个第 1" if up else f"查了 {len(ok)} 个地区，还没有上榜") + missing(bad)

    def _ww(self, path, wanted):
        """全球榜。wanted：{记录里的名字: 判断榜上那一行是不是它的函数}"""
        page, _ = get(path)
        rows, date = ranked(page, 100), title_date(page)
        recs = {}
        for song, same in wanted.items():
            i = next((k for k, r in enumerate(rows) if r[1].casefold().startswith("zhou shen - ") and same(r[1][12:])), None)
            slug = {"Enough": "", "Edge of the Knife": "-knife"}.get(song, "-" + song.lower())  # 前两首沿用旧编号
            rec = {"id": date.replace("-", "") + slug, "song": song, "chart_date": date,
                   "at": date + "T20:00:00Z", "rank": None, "points": None, "days": None, "peak": None, "around": []}
            if i is not None:
                c = rows[i][2]
                rec.update(rank=rows[i][0], days=num(c[3]), peak=num(c[4]), points=num(c[6]),
                           around=[{"pos": r[0], "title": r[1], "points": num(r[2][6])} for r in rows[max(0, i - 5):i + 6]])
            recs[song] = rec
        log = self.load("ww_itunes.json")
        if date < max((r["chart_date"] for r in log if r["song"] in wanted), default=""):
            raise Skip("读到的是更早的一期")
        self.save("ww_itunes.json", [r for r in log if r["chart_date"] != date or r["song"] not in wanted] + list(recs.values()))
        return date, {s: f"第 {r['rank']}，{r['points']:,} 分" for s, r in recs.items() if r["rank"]}

    def itunes_ww(self):
        date, named = self._ww("ww/", {s: (lambda t, s=s: t.casefold() == s.casefold()) for s in NEW})
        return date, rollup(named, "不在前 200 名")

    def itunes_aww(self):
        date, named = self._ww("aww/", {ALBUM: is_album})
        return date, named.get(ALBUM, "还没有进榜")

    def _spotify(self, kind):
        rows = self.load("spotify_charts.json")
        today = datetime.now(UTC).date()
        fresh = (today - timedelta(days=1 if kind == "daily" else 7)).isoformat()

        def one(code):
            page, _ = get(f"spotify/country/{code}_{kind}.html")
            songs = {}
            for p, e, _ in ranked(page, 20):
                if ME.search(e):
                    songs.setdefault(song_name(e), p)
            return title_date(page), songs

        # 已经是最新一期的地区不重复打开
        due = [r for r in rows if r[f"{kind}_date"] < fresh]
        if not due:
            return None
        ok, bad = many([(r["region"], lambda r=r: one(CODE[r["region"]])) for r in due], "各地 Spotify 榜")
        for r in rows:
            if r["region"] not in ok:
                continue
            date, songs = ok[r["region"]]
            if date < r[f"{kind}_date"]:
                continue
            song, pos = min(songs.items(), key=lambda x: x[1]) if songs else (None, None)
            song_ranks(r, kind, songs)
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
            song_ranks(r, "rank", songs)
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

    # ---------- Spotify 公开网页（不登录） ----------

    def _pages(self):
        """歌手页的热门歌曲，和还没读到今天数字的几首歌的播放量。一次运行只打开一遍。"""
        if not hasattr(self, "_spotify_read"):
            self._spotify_read = [], {}
            urls = {p["id"]: p["url"] for p in self.load("platforms.json")}
            want = {}
            for song, (pid, file, _) in TRACKS.items():
                log = self.load(file)
                if self.force or not log or not spotify_done(log[-1]["at"]):
                    want[song] = urls[pid], bool(log)
            try:
                self._spotify_read = spotify_page.read_all(want)
            except Exception as e:
                print("    Chrome：", e)
        return self._spotify_read

    def spotify_artist(self):
        """热门前 10 首的名单和累计播放。每天美东 16:10 后读，读到新数字之前每小时再试；美东 11:10 那次定时（通常 12 点前后才真正跑起来）也读一次，看名单有没有变。"""
        now = datetime.now(UTC)
        read = next(p for p in self.load("platforms.json") if p["id"] == "spotify_artist")["captured"] or ""
        if not self.force and spotify_done(max(r["at"] for r in self.load("song_history.json"))) and read >= spotify_slot(now, 11, 10):
            return None
        rows = self._pages()[0]
        if len(rows) < 10:
            raise Skip(f"歌手页只读到 {len(rows)} 首歌")
        if sum(n > 0 for _, n in rows[:10]) < 5:
            raise Skip("歌手页没有显示播放量")
        own = {}  # 新歌在歌手页上可能不显示播放量，改用单曲页的
        for song, (_, file, _) in TRACKS.items():
            own[song] = self._pages()[1].get(song) or next((r["streams"] for r in reversed(self.load(file))), 0)
        at = iso(datetime.now(UTC))
        hist = self.load("song_history.json")
        last = {r["song"]: r["streams"] for r in hist}
        names = sorted(last, key=len, reverse=True)
        top = []
        for i, (title, n) in enumerate(rows[:10], 1):
            song = next((k for k in names if title == k or title.startswith((k + " (", k + " - "))), title)
            top.append({"position": i, "song": song})
            n = n or own.get(song) or 0
            if n > last.get(song, 0):  # 累计播放只增不减；没变就不重复记
                hist.append({"song": song, "at": at, "streams": n})
        self.save("song_history.json", hist)
        self.save("spotify_top.json", top)
        self._popular(top)
        return at, "热门前 10 首累计播放量"

    def _popular(self, top):
        """海报用：新歌哪天第一次进前 10、最高到过第几。日期按海报的统计日算，也就是读到那天（UTC）的前一天。"""
        log = self.load("popular.json")
        for r in top:
            if r["song"] in TRACKS:
                day = max((datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d"), TRACKS[r["song"]][2])
                h = log.setdefault(r["song"], {"first": day, "best": r["position"]})
                h["best"] = min(h["best"], r["position"])
        self.save("popular.json", log)

    def _song(self, song):
        """一首歌的累计播放。读取时间同上；手动填过当天的数字也算读到。"""
        _, file, _ = TRACKS[song]
        log = self.load(file)
        if not self.force and log and spotify_done(log[-1]["at"]):
            return None
        n = self._pages()[1].get(song)
        if n is None:
            raise Skip("单曲页没有打开")
        if n == 0 and not log:
            return iso(datetime.now(UTC)), f"《{song}》已上线，Spotify 还没公布播放量"
        return self._plays(file, song, n)

    def _plays(self, file, song, n):
        log = self.load(file)
        if not n:
            raise Skip("单曲页没有读到播放量")
        now = datetime.now(UTC)
        eve = (datetime.fromisoformat(TRACKS[song][2]) - timedelta(days=1)).date().isoformat()  # 上线前一天
        last = log[-1] if log else {"at": eve + "T00:00:00Z", "day": eve, "streams": 0}
        if n < last["streams"]:
            raise Skip(f"读到 {n:,}，比之前的 {last['streams']:,} 还少")
        if n > last["streams"]:
            # Spotify 约在 UTC 18 点后公布前一天的数；提早公布时顺延，避免两条记录算成同一天
            day_of = lambda r: r.get("day") or (datetime.fromtimestamp(ts(r["at"]), UTC) - timedelta(hours=42)).date().isoformat()
            day = (now - timedelta(hours=42)).date().isoformat()
            if day <= day_of(last):
                day = day_of(last)
                if now.timestamp() - ts(last["at"]) > 12 * 3600:
                    day = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
                elif log:
                    log.pop()  # 同一天内又变了，用新的数字代替
            log.append({"id": now.strftime("%Y%m%dT%H%MZ"), "at": iso(now), "day": day, "song": song,
                        "source": "Spotify 单曲页", "streams": n})
            self.save(file, log)
        return iso(now), f"《{song}》累计播放 {n:,}"

    # ---------- YouTube ----------

    def youtube(self):
        page, _ = get("https://www.youtube.com/@ZhouShenOfficial/videos")
        m = re.search(r'"accessibilityLabel":"([\d.,]+ ?\w*) subscribers', page)
        if not m:
            raise Skip("频道页没有订阅数")
        subs, channel = amount(m.group(1)), json_in(page, "ytInitialData")
        at, bad = iso(datetime.now(UTC)), 0
        videos = self.load("videos.json")
        for v in videos:
            vid = v["url"].split("v=")[1]
            try:  # 搜索结果里有精确播放量；搜不到再用频道页的约数
                found = video_views(json_in(get("https://www.youtube.com/results?search_query=" + urllib.parse.quote(f'"{vid}"'))[0], "ytInitialData"), vid)
            except Skip:
                found = None
            views = found or video_views(channel, vid)
            if not views:
                bad += 1
                print("    没读到：", v["title"])
                continue
            # 约数可能比已有的精确数小一点，不倒退
            v.update(views=max(views, v["views"]), as_of=at)
        self.save("videos.json", videos)
        hist = self.load("metrics.json")
        add_metric(hist, "yt_subs", at, subs)
        self.save("metrics.json", hist)
        return at, f"订阅约 {subs:,}；{len(videos) - bad} 支视频的播放量" + (f"；{bad} 支没读到，仍是旧数字" if bad else "")

    def ytmusic(self):
        page, _ = get("https://music.youtube.com/channel/UC3xSH5DJZ0or5Tie0q0NFig")
        m = re.search(r"([\d.,]+[KMB]?) monthly audience", page)
        if not m:
            raise Skip("页面上没有月听众")
        value, at = amount(m.group(1)), iso(datetime.now(UTC))
        hist = self.load("metrics.json")
        add_metric(hist, "ytm_audience", at, value)
        self.save("metrics.json", hist)
        return at, f"月听众约 {value:,}"

    # ---------- 国内平台 ----------

    def _record(self, platform, charts, bad):
        """charts：{榜名: (榜单日期, 查到第几名, {歌名: (名次, 分数或 None)})}"""
        hist, now = self.load("tme_history.json"), iso(datetime.now(UTC))
        known = {plain(r["song"]): r["song"] for r in hist} | {plain(s): s for s in NEW}
        for chart, (date, depth, songs) in charts.items():
            runs = {}
            for r in hist:
                if r["platform"] == platform and r["chart"] == chart:
                    runs.setdefault(r["song"], []).append(r)
            songs = {known.get(plain(k), k): v for k, v in songs.items()}
            for song in dict.fromkeys([*runs, *songs]):
                run = runs.get(song, [])
                rank, score = songs.get(song, (None, None))
                if run and date < run[-1]["chart_date"]:
                    continue  # 读到的是更早的一期
                new = {"platform": platform, "chart": chart, "song": song, "rank": rank, "chart_date": date, "at": now, "top": depth}
                if score is not None:
                    new["score"] = score
                if run and run[-1]["rank"] == rank and (rank is None or date == run[-1]["chart_date"]
                                                        or (len(run) >= 2 and run[-2]["rank"] == rank)):
                    keep = run[-1]["at"] if rank is None else now  # 没上榜的不更新时间，满 7 天后网页就不再列出
                    run[-1].update(new, at=keep)
                else:
                    hist.append(new)
        self.save("tme_history.json", hist)
        dates = [c[0] for c in charts.values()]
        lines = {}
        for song in NEW:
            mine = sorted((v[2][k][0], chart) for chart, v in charts.items() for k in v[2] if plain(k) == plain(song))
            if mine:
                lines[song] = "、".join(f"{chart}第 {n}" for n, chart in mine)
        total = sum(len(v[2]) for v in charts.values())
        return max(dates), f"{rollup(lines, '不在查到的名次内')}；周深的歌共 {total} 个上榜名次" + missing(bad)

    def qq(self):
        def one(name, n):
            d = json_in(get(f"https://y.qq.com/n/ryqq/toplist/{n}")[0], "__INITIAL_DATA__")["data"]
            rows = d.get("song") or []
            if len(rows) < 10 or not re.fullmatch(r"\d{4}-\d\d-\d\d", d.get("updateTime") or ""):
                raise Skip("榜单不完整")
            if d["title"] != name:
                raise Skip(f"编号对应的榜变成了“{d['title']}”")
            songs = {}
            for x in rows:
                if by_me(x["singerName"]):
                    songs.setdefault(x["title"], (x["rank"], None))
            return d["updateTime"], len(rows), songs
        return self._record("QQ音乐", *many([(k, lambda k=k, n=n: one(k, n)) for k, n in QQ_CHARTS.items()], "QQ音乐榜单"))

    def kugou(self):
        def one(n):
            songs, depth, first = {}, 0, None
            for p in range(1, KUGOU_PAGES + 1):
                page, _ = get(f"https://www.kugou.com/yy/rank/home/{p}-{n}.html")
                rows = re.findall(r'<li[^>]*title="([^"]+)"[^>]*data-index="\d+"', page)
                date = re.search(r"(\d{4}-\d\d-\d\d) 更新", page)
                if p == 1 and (not date or len(rows) < 10):
                    raise Skip("榜单不完整")
                if not rows:
                    break  # 榜比较短，已经到底
                first = first or date.group(1)
                if not date or date.group(1) != first:
                    raise Skip("读到一半换了新一期，下次再读")
                for x in rows:
                    depth += 1
                    artist, _, title = html.unescape(x).partition(" - ")
                    if by_me(artist):
                        songs.setdefault(title.strip(), (depth, None))
            return first, depth, songs
        return self._record("酷狗音乐", *many([(k, lambda n=n: one(n)) for k, n in KUGOU_CHARTS.items()], "酷狗榜单"))

    def kuwo(self):
        def one(n):
            d = json.loads(get(f"https://kbangserver.kuwo.cn/ksong.s?from=pc&fmt=json&type=bang&data=content&id={n}&pn=0&rn=300")[0])
            rows = d.get("musiclist") or []
            if len(rows) < 10 or not re.fullmatch(r"\d{4}-\d\d-\d\d", d.get("pub") or ""):
                raise Skip("榜单不完整")
            songs = {}
            for i, x in enumerate(rows, 1):
                if by_me(html.unescape(x["artist"])):
                    songs.setdefault(html.unescape(x["name"]).strip(), (i, None))
            return d["pub"], len(rows), songs
        return self._record("酷我音乐", *many([(k, lambda n=n: one(n)) for k, n in KUWO_CHARTS.items()], "酷我榜单"))

    def _uni_songs(self, rows, when):
        """六首新歌在由你榜每一期的名次、总分和五项分项得分：本周是实时的，往期是最终成绩。"""
        kept = self.load("uni_songs.json")
        for song in NEW:
            x = next((x for x in rows if by_me(x["singerName"]) and plain(x["songName"]) == plain(song)), None)
            one = kept.setdefault(song, {"issues": []})
            if x:
                one.update(id=x["uniTrackId"], qq=int(x["songId"]))
            if "id" not in one:
                continue
            try:
                got = json.loads(get(f"https://yobang.tencentmusic.com/unichartsapi/v1/songs/{one['id']}/charts_detail")[0])["data"]
                new = [{"issue": i["chartsIssue"], "from": i["chartsIssueStartTime"], "to": i["chartsIssueEndTime"], "live": bool(i["dynamic"]),
                        "rank": i["curRank"], "score": float(i["uniIndex"]), "parts": {c["name"]: float(c["index"] or 0) for c in i["classifyIndices"]},
                        "at": iso(when) if i["dynamic"] else None} for i in got if i.get("curRank") and i.get("uniIndex")]
            except Exception as e:  # 分项读不到时保留旧的，不影响榜单名次
                print(f"    由你榜《{song}》分项：{e}")
                continue
            fresh = {i["issue"] for i in new}
            one["issues"] = sorted(new + [i for i in one["issues"] if i["issue"] not in fresh], key=lambda i: i["issue"], reverse=True)
        self.save("uni_songs.json", kept)

    def qq_fav(self):
        """六首新歌的 QQ音乐收藏量。QQ音乐的公开分享页只给到“20w+”这样的约数。"""
        ids = {s: v["qq"] for s, v in self.load("uni_songs.json").items() if "qq" in v}
        if not ids:
            raise Skip("还不知道歌曲编号")
        ask = {"comm": {"ct": 24, "cv": 0}, "f": {"module": "music.musicasset.SongFavRead", "method": "GetSongFansNumberById",
                                                  "param": {"v_songId": list(ids.values())}}}
        shown = json.loads(get("https://u.y.qq.com/cgi-bin/musicu.fcg?data=" + urllib.parse.quote(json.dumps(ask)))[0])["f"]["data"]["m_show"]
        log, now, lines = self.load("qq_favs.json"), iso(datetime.now(UTC)), []
        for song, i in ids.items():
            m = re.fullmatch(r"(\d+(?:\.\d+)?)(w|亿)?(\+?)", shown.get(str(i)) or "")
            if not m:
                continue
            n = round(float(m.group(1)) * {"w": 10**4, "亿": 10**8}.get(m.group(2), 1))
            text_ = m.group(1) + {"w": " 万", "亿": " 亿"}.get(m.group(2), "") + m.group(3)
            last = next((r for r in reversed(log) if r["song"] == song), None)
            if last and last["n"] == n:
                last["seen"] = now
            else:
                log.append({"song": song, "n": n, "show": text_, "at": now, "seen": now})
            lines.append(f"《{song}》{text_}")
        if not lines:
            raise Skip("没有读到收藏量")
        self.save("qq_favs.json", log)
        return now, "；".join(lines)

    def uni(self):
        """腾讯音乐由你榜，本周实时榜。"""
        d = json.loads(get("https://yobang.tencentmusic.com/unichartsapi/v1/songs/charts/dynamic?offset=0&limit=200&platform=website")[0])["data"]
        rows = d.get("chartsList") or []
        if len(rows) < 100:
            raise Skip("榜单不完整")
        when = datetime.strptime(d["updateTime"], "%Y.%m.%d %H:%M").replace(tzinfo=timezone(timedelta(hours=8)))
        songs = {}
        for x in rows:
            if by_me(x["singerName"]):
                songs.setdefault(x["songName"], (x["rank"], float(x["uniIndex"])))
        self._uni_songs(rows, when)
        self._record("由你榜", {"周榜（实时）": (when.date().isoformat(), len(rows), songs)}, [])
        named = {plain(k): v for k, v in songs.items()}
        top = rollup({s: "第 {}，{:.2f} 分".format(*named[plain(s)]) for s in NEW if plain(s) in named}, f"不在前 {len(rows)} 名")
        return iso(when), f"{d['issueTitle']}：{top}；周深共 {len(songs)} 首歌上榜"


for _song, (_id, _, _) in TRACKS.items():  # spotify_track、spotify_knife……每首歌一个平台
    setattr(Board, _id, lambda self, s=_song: self._song(s))

AUTO = ["global_rank", "itunes_page", "itunes", "itunes_ww", "itunes_albums", "itunes_aww", "spotify_daily", "spotify_weekly", "spotify_listeners",
        "apple", "shazam", "spotify_artist", *(t[0] for t in TRACKS.values()), "youtube", "ytmusic", "qq", "kugou", "kuwo", "uni", "qq_fav"]

QUICK = ["global_rank"]  # 每 15 分钟读一次的；其余每小时一次


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).parent / "site" / "data"))
    ap.add_argument("--only", help="只抓这些平台，逗号分隔")
    ap.add_argument("--quick", action="store_true", help="只抓更新快的榜；要是全部平台超过 70 分钟没抓过，就改成全抓")
    a = ap.parse_args()
    board = Board(a.data, force=bool(a.only))
    names = a.only.split(",") if a.only else AUTO
    if a.quick and not a.only:
        full = board.load("meta.json").get("full")
        if full and datetime.now(UTC).timestamp() - ts(full) < 70 * 60:
            names = QUICK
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
        line = f"{p['platform']}：" + (f"没抓到，保留旧数据（{err}）" if err else f"成功，数据截至 {p['as_of']}，{p['result']}" if got else "这次不用更新，保留现有数据")
        lines.append(line)
        print("  " + line)
        if err:
            print(f"::warning::{line}")
    meta = board.load("meta.json")
    meta["checked"] = iso(datetime.now(UTC))
    if names is AUTO:
        meta["full"] = meta["checked"]
    board.save("meta.json", meta)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write("### 抓取结果\n\n" + "\n".join("- " + x for x in lines) + "\n")
    print(f"\n{good}/{len(names)} 个平台成功")
    return 0


if __name__ == "__main__":
    sys.exit(main())
