"""用电脑自带的 Chrome（无窗口）打开 Spotify 的公开页面，读取显示出来的播放量。

不登录、不需要账户或 token，看到的内容和任何访客一样。只用 Python 标准库：
通过 --remote-debugging-pipe 和 Chrome 通信。
"""
import json
import os
import select
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse

ARTIST = "https://open.spotify.com/artist/0BezPR1Hn38i8qShQKunSD"
ENOUGH = "https://open.spotify.com/track/6KWyejfVmbjzbH6EeR9AcM"
CHROME = ["google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
          "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]

# 热门歌曲：默认只显示 5 首，先点一下“显示更多”
TOP_JS = """(() => {
  const rows = [...document.querySelectorAll('[data-testid="tracklist-row"]')];
  if (rows.length && rows.length < 10) {
    const b = [...document.querySelectorAll('main button')].find(b => /^see more$/i.test(b.textContent.trim()));
    if (b) b.click();
  }
  return rows.map(r => {
    const a = r.querySelector('a[href*="/track/"]');
    const n = [...r.querySelectorAll('div,span')].filter(e => !e.children.length)
      .map(e => e.textContent.trim()).find(t => /^\\d{1,3}(,\\d{3})+$/.test(t));
    return a ? [a.textContent.trim(), n ? Number(n.replace(/,/g, '')) : 0] : null;  // 新歌可能不显示播放量，记 0
  }).filter(Boolean);
})()"""
# 单曲页的播放量。歌名对上但没有显示确切数字（刚上线）时是 0，页面没打开是 null
PLAYS_JS = """(song => {
  const e = document.querySelector('[data-testid="playcount"]');
  if (!document.title.toLowerCase().startsWith(song.toLowerCase())) return null;
  const t = e ? e.textContent.trim() : '';
  return /^\\d[\\d,]*$/.test(t) ? Number(t.replace(/,/g, '')) : 0;
})(%s)"""
# 搜索页或专辑页里周深唱的歌：歌名和网址
SONGS_JS = """[...document.querySelectorAll('[data-testid="tracklist-row"]')]
  .filter(r => r.querySelector('a[href*="/artist/%s"]'))
  .map(r => r.querySelector('a[href*="/track/"]')).filter(Boolean).map(a => [a.textContent.trim(), a.href])""" % ARTIST.split("/")[-1]
ALBUMS_JS = """[...document.querySelectorAll('main a[href*="/album/"]')].map(a => [a.textContent.trim(), a.href])"""


class Chrome:
    def __enter__(self):
        exe = next((p for p in map(shutil.which, CHROME) if p), None)
        if not exe:
            raise RuntimeError("这台机器上没有 Chrome")
        self.home = tempfile.mkdtemp(prefix="zhoushen-chrome-")
        r_in, self.w = os.pipe()
        self.r, w_out = os.pipe()
        # Chrome 固定从 3 号读、往 4 号写；先挪到高位再放过去，避免互相覆盖
        boot = ("import fcntl,os,sys;r,w=(fcntl.fcntl(int(x),fcntl.F_DUPFD,50) for x in sys.argv[1:3]);"
                "os.dup2(r,3);os.dup2(w,4);os.execv(sys.argv[3],sys.argv[3:])")
        self.p = subprocess.Popen(
            [sys.executable, "-c", boot, str(r_in), str(w_out), exe, "--headless=new", "--remote-debugging-pipe",
             "--no-first-run", "--disable-gpu", "--mute-audio", "--lang=en-US", "--window-size=1280,1600",
             f"--user-data-dir={self.home}", "about:blank"],
            pass_fds=(r_in, w_out), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.close(r_in)
        os.close(w_out)
        self.buf, self.n, self.session = b"", 0, None
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        return self

    def __exit__(self, *_):
        self.p.terminate()
        try:
            self.p.wait(10)
        except subprocess.TimeoutExpired:
            self.p.kill()
            self.p.wait()
        os.close(self.w)
        os.close(self.r)
        shutil.rmtree(self.home, ignore_errors=True)

    def call(self, method, **params):
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        os.write(self.w, json.dumps(msg).encode() + b"\0")
        end = time.time() + 30
        while time.time() < end:
            while b"\0" in self.buf:
                one, self.buf = self.buf.split(b"\0", 1)
                d = json.loads(one)
                if d.get("id") == self.n:
                    if "error" in d:
                        raise RuntimeError(d["error"].get("message"))
                    return d["result"]
            if select.select([self.r], [], [], 1)[0]:
                got = os.read(self.r, 1 << 16)
                if not got:
                    raise RuntimeError("Chrome 意外退出")
                self.buf += got
        raise RuntimeError("Chrome 没有回应")

    def read(self, url, js, done, seconds=35):
        """打开网页，反复执行 js，直到 done(结果) 为真；超时返回最后一次的结果。"""
        self.call("Page.navigate", url=url)
        end, value = time.time() + seconds, None
        while time.time() < end:
            time.sleep(1.5)
            value = self.call("Runtime.evaluate", expression=js, returnByValue=True)["result"].get("value")
            if done(value):
                break
        return value


def find(c, song, album):
    """找一首歌的网址：先搜歌名，搜不到再看歌手页上的专辑。确实没有时返回 ""，页面都没读到返回 None。"""
    pages = ["https://open.spotify.com/search/" + urllib.parse.quote(f"zhou shen {song}") + "/tracks"]
    loaded = False
    for i in range(4):
        if i == 1:  # 搜索没找到，去歌手页找专辑
            links = c.read(ARTIST, ALBUMS_JS, bool) or []
            pages += list(dict.fromkeys(u for t, u in links if t.casefold().startswith(album.casefold())))[:3]
        if i >= len(pages):
            break
        rows = c.read(pages[i], SONGS_JS, bool, 15)
        loaded = loaded or bool(rows)
        for title, url in rows or []:
            if title.casefold().startswith(song.casefold()):
                return url
    return "" if loaded else None


def read_all(song, url=None):
    """返回 (热门歌曲 [[歌名, 播放量], …], 《Enough》播放量, song 的网址, song 的播放量)。

    读不到的部分是 [] 或 None；页面读到了但里面没有这首歌时，网址是空字符串。
    """
    with Chrome() as c:
        top = c.read(ARTIST, TOP_JS, lambda v: v and len(v) >= 10 and sum(n > 0 for _, n in v) >= 5)
        plays = c.read(ENOUGH, PLAYS_JS % json.dumps("Enough"), bool)
        if not url:
            url = find(c, song, "SHEN")
        n = c.read(url, PLAYS_JS % json.dumps(song), bool) if url else None
    return top or [], plays, url, n


if __name__ == "__main__":
    print(read_all("Edge of the Knife"))
