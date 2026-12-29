# 周深数据看板

网址：https://c4chaos-x.github.io/adhd-playground/zhoushen/

GitHub Actions 每小时运行一次 `fetch.py`，从 [kworb.net](https://kworb.net) 和各平台的公开网页读取数据，存进 `site/data/` 并发布网页。不使用任何 AI 服务。歌迷自制，非官方。

- **自动更新**：全球艺人榜、周深总结页（全部歌曲名次）、iTunes（各地与全球）、Spotify（日榜、周榜、月听众、热门前 10 首，以及《Enough》《Edge of the Knife》的播放量）、Apple Music、Shazam、YouTube、YouTube Music、QQ音乐、酷狗、酷我、由你榜、QQ音乐收藏量（约数）。
- **不自动更新**：《Enough》首发时的媒体报道和歌迷截图。
- Spotify 播放量用运行环境自带的 Chrome 打开公开网页读取，不登录，不需要账户或 token。
- Spotify 播放量每天美东 16:10 读一次（`.github/workflows/zhoushen-spotify.yml` 提前启动、等到 16:10），没读到新数字就每小时再试；热门前 10 首在美东 11:10 那次定时也读一次；个人全球排名约每 15 分钟更新，由 `.github/workflows/zhoushen-rank.yml` 一直盯着，一更新就读；其他平台每小时读一次。
- 个人全球排名、两首新歌的全球 iTunes 榜和美国 iTunes 榜创新高时，`shots.py` 自动截下 kworb 原页面，全部存在 `site/data/shots/`，网页上同一种榜只摆最高的一张，之前的收进“归档”；发布后由 `push.py` 给登记过的手机发通知（私钥和手机通知码在 GitHub Secrets 的 `PUSH_KEY`、`PUSH_PHONES`）。
- 每个平台单独记录时间。抓不到时，旧数据和旧时间都不动。

| 文件 | 用途 |
|---|---|
| `fetch.py` | 抓取脚本，只用 Python 标准库 |
| `spotify_page.py` | 用 Chrome 读取 Spotify 公开网页 |
| `add_streams.py` | 备用：检查并保存手动填写的播放量 |
| `site/` | 网页、图标和全部历史数据 |
| `other-pages/`、`keep_other_pages.sh` | GitHub Pages 每次发布会替换整个网站，所以这里存一份 nyc-show-deals 已发布网页的原件，发布时原样带上。请不要手动修改 |

想马上更新一次：打开[任务页](https://github.com/c4chaos-X/adhd-playground/actions/workflows/zhoushen.yml) → Run workflow。

自动读取失灵时，也可以手动填《Enough》的 Spotify 播放量：同一个地方，在输入框里填累计播放量，再点绿色的 Run workflow。同一天再填一次会更正上一次。
