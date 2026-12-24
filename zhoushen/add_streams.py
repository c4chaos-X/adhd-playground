"""把手动填写的《Enough》Spotify 累计播放量记进 site/data/enough_streams.json。

数字从环境变量 ENOUGH_STREAMS 读取；数字不合理就报错退出，不改动任何数据。
"""
import json
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

FILE = Path(os.environ.get("STREAMS_FILE") or Path(__file__).parent / "site" / "data" / "enough_streams.json")
MANUAL = "手动填写（Spotify 电脑版）"


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def data_day(row):
    # 和网页的算法一致：Spotify 约在 UTC 18 点后公布前一天的数
    return row.get("day") or (when(row["at"]) - timedelta(hours=42)).date().isoformat()


def stop(msg):
    print(f"::error::没有保存：{msg}")
    sys.exit(1)


def main():
    raw = unicodedata.normalize("NFKC", os.environ.get("ENOUGH_STREAMS", "")).strip()
    if not re.fullmatch(r"\d+|\d{1,3}([, ]\d{3})+", raw):
        stop("请填完整的数字，比如 30274 或 30,274，不要带“万”或其他文字")
    n = int(re.sub(r"\D", "", raw))
    log = json.loads(FILE.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    row = {"id": now.strftime("%Y%m%dT%H%MZ"), "at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
           "song": "Enough", "source": MANUAL, "streams": n}
    if n == log[-1]["streams"]:
        print(f"::notice::{n:,} 和上次一样，说明 Spotify 还没更新，不重复记录")
        return
    # 同一天再填一次，当作更正上一次
    if log[-1]["source"] == MANUAL and data_day(log[-1]) == data_day(row):
        log.pop()
    last = log[-1]
    if n < last["streams"]:
        stop(f"{n:,} 比之前的 {last['streams']:,} 还少，累计播放量不会减少，请检查有没有漏打数字")
    days = max(1, (now - when(last["at"])).total_seconds() / 86400)
    if n - last["streams"] > days * max(200_000, last["streams"]):
        stop(f"{n:,} 比之前的 {last['streams']:,} 多太多，请检查有没有多打数字")
    if n > last["streams"]:
        log.append(row)
    FILE.write_text(json.dumps(log, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"::notice::已记录 {n:,}，比上一次多 {n - last['streams']:,}")


if __name__ == "__main__":
    main()
