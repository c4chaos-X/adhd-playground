# 周深数据看板

网址：https://c4chaos-x.github.io/adhd-playground/zhoushen/

GitHub Actions 每小时运行一次 `fetch.py`，从 [kworb.net](https://kworb.net) 读取数据，存进 `site/data/` 并发布网页。不使用任何 AI 服务。歌迷自制，非官方。

- **自动更新**：全球艺人榜、iTunes（各地与全球）、Spotify 日榜、周榜和月听众、Apple Music、Shazam。
- **不自动更新**（kworb 没有收录，保留最后一次记录）：YouTube、YouTube Music、QQ音乐、酷狗、酷我、由你榜。Spotify 单曲播放量要等 kworb 更新那一页才会接上。
- 每个平台单独记录时间。抓不到时，旧数据和旧时间都不动。

| 文件 | 用途 |
|---|---|
| `fetch.py` | 抓取脚本，只用 Python 标准库 |
| `add_streams.py` | 检查并保存手动填写的播放量 |
| `site/` | 网页、图标和全部历史数据 |
| `other-pages/`、`keep_other_pages.sh` | GitHub Pages 每次发布会替换整个网站，所以这里存一份 nyc-show-deals 已发布网页的原件，发布时原样带上。请不要手动修改 |

想马上更新一次：打开[任务页](https://github.com/c4chaos-X/adhd-playground/actions/workflows/zhoushen.yml) → Run workflow。

填写《Enough》的 Spotify 播放量：同一个地方，在输入框里填累计播放量，再点绿色的 Run workflow。同一天再填一次会更正上一次。
