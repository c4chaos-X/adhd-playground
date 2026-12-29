"""周深的名次创历史新高时，自动截下 kworb 的原页面，存进 site/data/shots/。

看这些名次：个人全球排名（kworb 全球艺人榜）、六首新歌的全球和美国 iTunes 榜、专辑《Shen》的全球 iTunes 专辑榜。
专辑在 iTunes 拿到第 1 的地区数创新高时，另外截一张总结页：整张专辑和六首歌在各地的名次。
“历史新高”是和看板自己的记录比（12/21 起）。在 fetch.py 之后运行，用的是它刚存下的数据。

用法：python zhoushen/shots.py [--data 目录] [--pending]
  --pending  只看有没有要截的，不截图；有就输出 yes
"""
import argparse
import base64
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fetch import ALBUM, BASE, NEW, Board, Skip, iso, title_time
from spotify_page import Chrome

ADS = ["*googlesyndication*", "*doubleclick*", "*google-analytics*", "*googletagmanager*", "*adservice*"]

# 只留标题、表头、前 top 名（平时 10，完整名单 100）和他前后各 5 名，中间用 ⋯ 代替；他那一行标黄。返回截图范围和页面上的真实名次
FRAME_JS = """((want, stamp, top) => {
  const title = document.querySelector('.pagetitle'), table = document.querySelector('table.sortable');
  if (!title || !table || document.readyState === 'loading') return null;
  const rows = [...table.tBodies[0].rows];
  const me = rows.findIndex(r => [...r.cells].some(c => c.textContent.trim().toLowerCase() === want.toLowerCase()));
  if (rows.length < 50) return null;
  if (me < 0) return {missing: true};
  const rank = Number(rows[me].cells[0].textContent);
  document.querySelectorAll('#mainmenu,#submenu,#submenu2,#topbannerad,ins,iframe').forEach(e => e.remove());
  if (top >= 100) top = Math.max(top, me + 6);  // 完整名单：至少到第 100 名，不够就连续列到他后面第 5 名
  let gap = false;
  rows.forEach((r, i) => {
    if (i < top || Math.abs(i - me) <= 5) { gap = false; return; }
    if (!gap && i < me) {
      const g = document.createElement('tr'), d = document.createElement('td');
      d.colSpan = r.cells.length; d.textContent = '\\u22ef'; d.style.textAlign = 'center';
      g.append(d); r.before(g); gap = true;
    }
    r.remove();
  });
  [...rows[me].cells].forEach(c => { c.style.background = '#ffe66b'; c.style.fontWeight = 'bold'; });
  document.body.style.background = '#fff';
  const foot = document.createElement('div');
  foot.textContent = stamp; foot.style.cssText = 'font:12px sans-serif;color:#555;padding:8px 0 0';
  table.after(foot);
  scrollTo(0, 0);
  const a = title.getBoundingClientRect(), b = table.getBoundingClientRect(), f = foot.getBoundingClientRect();
  const x = Math.max(0, Math.min(a.left, b.left) - 14), y = Math.max(0, a.top - 14);
  return {rank, title: title.textContent, x, y, width: Math.max(a.right, b.right) + 14 - x, height: f.bottom + 12 - y};
})(%s, %s, %d)"""


# 总结页：只留专辑和重点歌曲这几栏，专辑在最前，每行 4 栏。返回截图范围和专辑拿第 1 的地区数
SUMMARY_JS = """((album, songs, stamp) => {
  const title = document.querySelector('.pagetitle');
  if (!title || document.readyState === 'loading') return null;
  const head = title.textContent;
  const cells = id => [...document.querySelectorAll('#' + id + ' td')].filter(c => c.querySelector('.wrap b'));
  const pick = (list, name) => list.find(c => c.querySelector('.wrap b').textContent.trim().toLowerCase() === name.toLowerCase());
  const main = pick(cells('albums'), 'Album: ' + album);
  const found = [main, ...songs.map(s => pick(cells('songs'), s))].filter(Boolean);
  if (!cells('songs').length) return null;
  if (!main) return {missing: true};
  const rank = [...main.querySelectorAll('.itu a[href*="/charts/aitunes/"]')].filter(a => /^#1 /.test(a.textContent.trim())).length;
  const box = document.createElement('div');
  box.style.cssText = 'display:grid;grid-template-columns:repeat(4,227px);width:908px;margin-top:14px';
  found.forEach((c, i) => {
    const d = document.createElement('div');
    d.innerHTML = c.innerHTML;
    d.style.cssText = 'padding:4px 3px 8px;text-align:left;background:' + (i ? ((i + (i >> 2)) %% 2 ? '#f0f0f0' : '#f8f8f8') : '#fff3b0');
    box.append(d);
  });
  const foot = document.createElement('div');
  foot.textContent = stamp; foot.style.cssText = 'font:12px sans-serif;color:#555;padding:8px 0 0';
  title.style.cssText += ';display:block;text-align:left';
  document.body.replaceChildren(title, box, foot);
  document.body.style.cssText = 'background:#fff;margin:14px;width:908px';
  scrollTo(0, 0);
  const f = foot.getBoundingClientRect(), t = title.getBoundingClientRect(), y = Math.max(0, t.top - 14);
  return {rank, title: head, x: 0, y, width: 936, height: f.bottom + 12 - y};
})(%s, %s, %s)"""


def is_high(ranks):
    """ranks 从旧到新。最新名次比以前都好时返回 (名次, 以前最好)；不是新高返回 None。"""
    if not ranks or ranks[-1] is None:
        return None
    now, i = ranks[-1], len(ranks)
    while i and ranks[i - 1] == now:  # 名次停在新高上的这几次都算同一次
        i -= 1
    before = [r for r in ranks[:i] if r is not None]
    prev = min(before) if before else None
    return (now, prev) if prev is None or now < prev else None


def pending(board):
    """现在正处在新高、又还没截过图的名次。"""
    # near 是截图里他前后各列了几名；旧版式（没有前 10 名，或前后各 10 名）的，名次还在新高时按新版式重截一张换掉
    done = {(s["key"], r) for s in board.load("shots.json") if s.get("near") == 5 for r in (s["rank"], s["seen"])}
    log = sorted(board.load("rank.json"), key=lambda r: r["at"])
    found = [("global", "个人全球排名", None, "Zhou Shen", "itunes/extended.html", [r["rank"] for r in log])]
    ww = sorted(board.load("ww_itunes.json"), key=lambda r: r["at"])
    us = {s["song"]: s["points"] for s in board.load("itunes.json") if s["region"] == "美国"}
    for song in NEW:
        want = f"Zhou Shen - {song}"
        found.append((f"ww|{song}", "全球 iTunes 单曲榜", song, want, "ww/", [r["rank"] for r in ww if r["song"] == song]))
        found.append((f"us|{song}", "美国 iTunes 单曲榜", song, want, "charts/itunes/us.html", [p[1] for p in us.get(song, [])]))
    found.append((f"aww|{ALBUM}", "全球 iTunes 专辑榜", ALBUM, f"Zhou Shen - {ALBUM} - EP", "aww/", [r["rank"] for r in ww if r["song"] == ALBUM]))
    out = []
    for key, chart, song, want, path, ranks in found:
        high = is_high(ranks)
        if high and (key, high[0]) not in done:
            out.append({"key": key, "chart": chart, "song": song, "want": want, "path": path, "rank": high[0], "prev": high[1],
                        "read": iso(datetime.fromtimestamp(us[song][-1][0], timezone.utc)) if key.startswith("us|") else None})
    key = f"no1|{ALBUM}"
    count = sum(s["points"][-1][1] == 1 for s in board.load("itunes_albums.json"))
    best = max((s["rank"] for s in board.load("shots.json") if s["key"] == key), default=None)
    if count > (best or 0):
        out.append({"key": key, "chart": "iTunes 专辑榜第 1 名的地区数", "song": ALBUM, "path": "itunes/artist/zhoushen.html", "rank": count, "prev": best})
    return out


def chart_time(title, fallback):
    """榜单自己标的统计时间：有钟点的用钟点，每天一期的只有日期；页面没写就用看板读到的时间。"""
    try:
        return iso(title_time(title, None))
    except Skip:
        m = re.search(r"(\d{4})/(\d\d)/(\d\d)", title)
        return "-".join(m.groups()) if m else fallback


def lacks_list(board):
    """个人排名最高的那张，如果还没有完整名单（或是旧规则截的），返回它的编号。"""
    mine = [s for s in board.load("shots.json") if s["key"] == "global"]
    top = min(mine, key=lambda s: (s["rank"], -datetime.fromisoformat(s["at"].replace("Z", "+00:00")).timestamp()), default=None)
    return top["id"] if top and (top.get("full") or {}).get("after") != 5 else None


def shoot_list(c, board, sid):
    """截下现在榜单的前 100 名（他后面不足 5 名时多列到第 5 名），挂在那张新高截图下面。补截的可能比新高那次晚，所以名次和时间单独记。"""
    now = datetime.now(timezone.utc)
    url = BASE + "itunes/extended.html"
    stamp = f"{url}  |  Screenshot {now.astimezone(ZoneInfo('America/New_York')):%Y-%m-%d %H:%M %Z}"
    box = c.read(url, FRAME_JS % (json.dumps("Zhou Shen"), json.dumps(stamp), 100), bool, 45)
    if not box or box.get("missing"):
        raise RuntimeError("页面没打开" if not box else "页面上已经没有他")
    name = f"{now:%Y%m%dT%H%MZ}-global-top100.png"
    (board.root / "shots" / name).write_bytes(snap(c, box))
    shots = board.load("shots.json")
    next(s for s in shots if s["id"] == sid)["full"] = {"file": name, "rank": box["rank"], "asof": chart_time(box["title"], None), "at": iso(now), "after": 5}
    board.save("shots.json", shots)


def snap(c, box):
    clip = {k: box[k] for k in ("x", "y", "width", "height")}
    return base64.b64decode(c.call("Page.captureScreenshot", format="png", captureBeyondViewport=True, clip={**clip, "scale": 2})["data"])


def shoot(c, job, folder):
    now = datetime.now(timezone.utc)
    et = now.astimezone(ZoneInfo("America/New_York"))
    url = BASE + job["path"]
    stamp = f"{url}  |  Screenshot {et:%Y-%m-%d %H:%M %Z}"
    summary = job["key"].startswith("no1|")
    js = SUMMARY_JS % (json.dumps(f"{ALBUM} - EP"), json.dumps(NEW), json.dumps(stamp)) if summary else FRAME_JS % (json.dumps(job["want"]), json.dumps(stamp), 10)
    box = c.read(url, js, bool, 45)
    if not box or box.get("missing"):
        raise RuntimeError("页面没打开" if not box else "页面上已经没有他")
    if summary and box["rank"] <= (job["prev"] or 0):
        raise RuntimeError(f"打开页面时是 {box['rank']} 个地区第 1，不是新高")
    if not summary and job["prev"] is not None and box["rank"] >= job["prev"]:
        raise RuntimeError(f"打开页面时已变成第 {box['rank']}，不再是新高")
    png = snap(c, box)
    slug = job["key"].split("|")[0] + ("-" + job["song"].lower().replace(" ", "-") if job["song"] else "")
    name = f"{now:%Y%m%dT%H%MZ}-{slug}-{box['rank']}.png"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(png)
    return {"id": name[:-4], "key": job["key"], "chart": job["chart"], "song": job["song"], "rank": box["rank"],
            "seen": job["rank"], "prev": job["rank"] if not summary and box["rank"] < job["rank"] else job["prev"],  # 打开页面时又升了：之前最高就是看板刚记下的那次
            "asof": chart_time(box["title"], job.get("read")), "at": iso(now), "url": url, "file": name, **({} if summary else {"near": 5})}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(Path(__file__).parent / "site" / "data"))
    ap.add_argument("--pending", action="store_true")
    a = ap.parse_args()
    board = Board(a.data)
    jobs, todo = pending(board), lacks_list(board)
    if a.pending:
        print("yes" if jobs or todo else "no")
        return 0
    if not jobs and not todo:
        print("没有新高")
        return 0
    made = 0
    with Chrome() as c:
        c.call("Network.enable")
        c.call("Network.setBlockedURLs", urls=ADS)  # 不加载广告和统计
        for job in jobs:
            what = job["chart"] + (f"《{job['song']}》" if job["song"] else "") + (f"：{job['rank']}" if job["key"].startswith("no1|") else f"第 {job['rank']}")
            try:
                got = shoot(c, job, board.root / "shots")
                shots = board.load("shots.json")
                # 重截的：同一个名次的旧版式那张换掉，也不再发一次通知
                keep = [s for s in shots if not ("near" in got and s["key"] == got["key"] and s["rank"] == got["rank"] and "near" not in s)]
                board.save("shots.json", keep + [got])
                made += len(keep) == len(shots)
                print(f"新高，已截图：{what}")
            except Exception as e:  # 一张没截成不影响别的；名次还在新高时下个小时会再试
                print(f"::warning::新高但没截成：{what}（{e}）")
        todo = lacks_list(board)
        if todo:
            try:
                shoot_list(c, board, todo)
                print("已截前 100 名完整名单")
            except Exception as e:
                print(f"::warning::完整名单没截成，下次再试（{e}）")
    if made and os.environ.get("GITHUB_OUTPUT"):  # 告诉后面的步骤：发布完要发手机通知
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"new={made}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
