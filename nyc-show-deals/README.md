# 🎭 NYC Show Deals：纽约演出抽签 / Rush / 优惠票

这个网页列出纽约正在上演的演出：百老汇、外百老汇、大都会歌剧院、纽约城市芭蕾、纽约爱乐、卡内基音乐厅等。你先挑出感兴趣的演出，网页再告诉你这些演出**下周**（周一到周日）能抽哪些签、什么时候截止，以及有哪些 rush 和优惠票。每周日自动更新。

**网页：** https://c4chaos-x.github.io/adhd-playground/nyc-show-deals/

## 怎么用

页面分三个标签页：

1. **正在上演**：所有在演和快开演的演出卡片。每张卡片标出有哪些优惠：🎟 抽签、⚡ Rush（先到先得）、💸 其他优惠（学生、会员、免费）。点 **☆ 感兴趣** 把它加进你的清单。
2. **本周可抽**：只列你感兴趣的演出。
   - 抽签按**截止时间**排序，每条有「去报名 →」按钮，旁边可以勾选「已报名」。
   - 每条抽签都列出 **报名 → 开奖 → 演出** 三步：什么时候开放、什么时候截止、什么时候出结果、抽的是哪天的演出。
   - 分成两组：**一场一抽**（演出前一天左右截止）和 **一周一抽**（这周报名，抽下一周的票）。
   - 页顶显示下一个截止还剩多久。
   - Rush 和优惠写明怎么买；纽约爱乐会列出官网公布的可用场次。
   - 可以把截止时间导出成 `.ics` 日历文件，每个截止前 30 分钟提醒。
3. **看过**：在卡片上点 **✓ 看过**，然后选一项：
   - **📦 归档**：从清单里拿掉。
   - **🔁 还想再看**：继续留在「本周可抽」里。

三个标签页都可以按**类别**、**类型**（抽签 / Rush / 其他优惠）和**平台**筛选。

你的选择只存在自己的浏览器里。朋友打开同一个网址，看到的是他们自己的清单。

> 抽签需要你自己点进去报名。平台规则禁止自动报名，而且有人机验证。

## 怎么运作

| 文件 | 作用 |
|------|------|
| `data/programs.json` | 手工维护的演出数据，每个演出下面列出它的各种优惠（平台、价格、链接、开放和截止规则） |
| `build.py` | 从 nyphil.org 抓纽约爱乐近期的音乐会和 rush 场次，按规则推算下周每一场的截止时间，生成网页 |
| `template.html` | 网页模板 |
| `../.github/workflows/nyc-show-deals.yml` | 每周日 8:00（纽约时间）自动构建并发布到 GitHub Pages |

**每周自动更新的内容：**
- 日期和截止时间
- 纽约爱乐的音乐会和 rush 场次
- 过了停演日期的演出自动消失，快开演的自动出现
- Nutcracker 档期之类的提示

**需要手工更新的内容：** 百老汇、外百老汇、歌剧、芭蕾、卡内基音乐厅的演出列表。这些网站会拦截程序抓取，返回 403 或排队页面。页面底部会显示「剧目规则核对于」哪天，建议每月对照 [BroadwayWorld 的列表](https://www.broadwayworld.com/standing-room-only-lotto-rush.php) 核对一次。

## 改数据

编辑 `data/programs.json`，提交后会自动重新发布。

每个演出（`shows` 里的一项）的字段：

- `id`：唯一标识，「感兴趣」和「看过」的记录靠它对应，**别随便改**
- `name`：演出名称
- `cat`：类别，可选 `broadway`、`offbroadway`、`opera`、`ballet`、`classical`
- `starts`、`ends`：首演和停演日期
- `days`：在哪几天演出（0 = 周一），默认周二到周日
- `offers`：这个演出的优惠列表

每个优惠（`offers` 里的一项）的字段：

- `type`：`lottery`（抽签）、`rush`（先到先得）或 `discount`（其他优惠）
- `platform`、`price`、`url`
- `how` 或 `note`：说明文字
- `verify: true`：几个来源说法不一致，页面上会标「待核实」
- `rule`：抽签的截止规则
- `draw`：什么时候开奖、怎么通知（不写就用平台的默认说明）
  - `{"type":"daily","open":[-1,"09:00"],"close":[-1,"15:00"]}` 表示每场单独抽，演出前一天 9:00 开放、15:00 截止
  - `{"type":"weekly",...}` 表示每周一轮，这里的数字是星期几
  - `weekend_by_friday`：列出的这几天的场次改成在前一个周五截止
  - 不写 `rule` 就沿用平台的默认规则；平台也没有默认规则时，页面显示「时间待查」
- 写成字符串（比如 `"met-lottery"`）表示引用 `offer_templates` 里的模板，几个演出共用同一种优惠时用这个

本地预览：

```bash
python3 nyc-show-deals/build.py --out _site
```

然后打开 `_site/nyc-show-deals/index.html`。加 `--offline` 可以跳过抓取纽约爱乐。

## 数据来源（2026-12-12 核对）

[Broadway Cheap Seats](https://broadwaycheapseats.com/broadway-lottery-list) · [Born in the City](https://www.borninthecity.com/broadway-lottery-rush-2026-census/) · [Ware on the Globe](https://wareontheglobe.com/2026/10/16/broadway-lottery-rush-list/) · [BroadwayWorld](https://www.broadwayworld.com/standing-room-only-lotto-rush.php) · [Met Opera Rush](https://www.metopera.org/season/tickets/rush-page/) · [Playbill（Met 2026–27 季）](https://playbill.com/article/abraham-lincoln-opera-kevin-puts-pulitzer-winning-silent-night-more-to-feature-in-met-operas-2026-27-season) · [NYCB $30 for 30](https://www.nycballet.com/season-and-tickets/30-for-30) · [NY Phil Rush & Discounts](https://www.nyphil.org/concerts-tickets/special-offers-and-discounts) · [Carnegie Hall Discount Programs](https://www.carnegiehall.org/Events/Discount-Programs) · [Lincoln Center Discounts](https://www.lincolncenter.org/series/visit/info/discounts-and-offers)
