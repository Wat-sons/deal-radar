# DEAL RADAR — PROJECT AUDIT

> 审计日期：2026-12-20（Asia/Shanghai）
> 审计对象：`Wat-sons/deal-radar`，本地 `main` @ `b89fec5`
> 审计范围：现有工程、SQLite 数据、采集链路、既有业务功能、GitHub Actions 部署与前端可消费接口
> 本阶段边界：**没有修改采集器、判定规则、阈值配置；没有运行 `radar.py scan`；没有推送或部署。**

> **后续进展（2026-12-20）：** Phase 03 已把新版前端接入 GitHub Pages 自动发布（`a36588c`）；工程审计里标出的 P0 数据问题（命中持久化、时间序列、提醒完整性等）**仍未在本轮修复**，接口与 UI 继续按诚实口径处理。

## 0. 先看结论

1. 现在的“官网”是一个 Python 标准库脚本生成的**单文件静态 HTML 报告**，不是独立的前端工程。没有 JS、没有图片资产、没有构建步骤，也没有搜索、筛选、分页或详情交互。
2. 价格采集链路本体是通的：**SMZDM（什么值得买）搜索接口 → SQLite → 规则判定 → 提醒 → HTML**。但报告层的“本轮”信息大多只在一次扫描的内存里，**重新生成报告或下一轮扫描后会丢失**。
3. `price_points` 表有 1,046 条记录 / 1,046 个商品，**每个商品只有一个价格点**。而“同款新低”判定读取的是 `deals` 表里同款其他爆料的最低价，不是完整时间序列。因此当前语义更接近“同款其他爆料低”，不能把它画成历史价格趋势。
4. 线上已部署页面与本地数据库**不是同一份数据**：本次核对时线上显示全库 1,097 条 / 套餐收录 866 条，而本地 SQLite 是 1,046 条 / 784 条。做新前端之前，必须先决定发布时以哪一份读模型为准。
5. 已新增只读导出器 `tools/export_site_data.py`，并产出前端可直接读取的 `prototype/data/site-data.json`（1,046 个商品、784 条报告口径、5 条 24h 提醒；快照见第 5 节）。它没有接入 SQLite 写入路径，也没有改采集逻辑。

**审计使用的本地快照**

| 项 | 值 |
|---|---:|
| 快照导出时间 | 2026-12-20 15:10:11 |
| 数据库 `meta.last_scan` | 2026-12-20 14:30:29 |
| `deals` | 1,046 |
| 报告口径（`price>0`、`combo=1`、`price<=50`） | 784 |
| 麦当劳 / 肯德基 / 塔斯汀（报告口径） | 306 / 228 / 250 |
| 24 小时提醒（导出时窗口内的去重提醒） | 5 |
| 平台（全库） | 美团 794 · 淘宝 136 · 京东 64 · 值得买 43 · 抖音 7 · 饿了么 2 |

> 本地数据库在本次审计过程中仍被已有的定时扫描任务更新过（`last_scan` 曾到 15:42，alerts 计数从 146 变为 147）。因此工程验收应以**同一份快照**为准；本报告的数字如无特别说明，均指 `prototype/data/site-data.json` 的 15:10:11 快照。

---

## 1. 工程结构报告

### 1.1 目录与职责

```text
deal-radar/
├─ radar.py                     CLI 入口 + 异常日志
├─ radar/
│  ├─ cli.py                    扫描编排、统计、报告触发、阈值命令
│  ├─ config.py                 默认配置、config.json 合并、品牌线读取
│  ├─ models.py                 Deal / Hit 数据类、品牌识别、套餐/饭判断
│  ├─ sources/
│  │  ├─ base.py                Source 抽象 + 注册表
│  │  └─ smzdm.py               什么值得买搜索接口采集与解析
│  ├─ db.py                     SQLite 表结构、upsert、提醒与报告查询
│  ├─ detect.py                 白菜价规则、冷却与去重
│  ├─ notify.py                 toast / webhook / 邮件通知
│  └─ report.py                 单文件 HTML 报告字符串生成
├─ serve.py                     本地 HTTP 报告服务 + 阈值设置页
├─ config.json                  品牌线、重点线、全局门槛、通知设置
├─ data/radar.db                SQLite；被 .gitignore 忽略
├─ reports/latest.html          报告；被 .gitignore 忽略
├─ logs/                        扫描日志；被 .gitignore 忽略
├─ browser_profile/             Playwright 登录态；被 .gitignore 忽略
├─ config.json                  ⚠ 含 webhook 配置；不要原样公开
├─ .github/workflows/radar.yml  Actions 定时扫描 / gh-pages 发布
├─ tools/export_site_data.py    ✚ 本次新增：只读前端快照导出
├─ prototype/                   ✚ 本次新增：真实数据驱动的视觉原型
├─ DEAL_RADAR_AUDIT.md          ✚ 本文件
└─ DEAL_RADAR_ART_DIRECTION.md  ✚ 视觉规范（同批交付）
```

### 1.2 技术栈

| 层 | 现状 | 说明 |
|---|---|---|
| 运行时 | Python 3.10（本机）/ 3.12（Actions） | 标准库为主，无 Web 框架 |
| 采集 | `urllib.request` + SMZDM 搜索 JSON | 不需要浏览器即可完成日扫 |
| 存储 | SQLite（`data/radar.db`） | 文件型，能随 Actions cache 迁移 |
| 判定 | Python 纯规则 | 阈值来自 `config.json` |
| 通知 | Windows toast / webhook / SMTP | Actions 只有 webhook / 邮件 |
| 页面 | 字符串模板生成 `reports/latest.html` | 内联 CSS，约 15–19 KB，无 JS |
| 本地服务 | `http.server.ThreadingHTTPServer` | `/` 返回报告，`/settings` 修改阈值 |
| 部署 | GitHub Actions → `gh-pages` 分支 | 不是当前仓库的 Pages 构建输出 |
| 前端依赖 | 无 | 本次原型也无运行时依赖，纯 HTML/CSS/JS |

### 1.3 代码入口与调用

- `radar.py` → `radar.cli.main()`。
- 子命令：`init`、`scan`、`watch`、`report`、`stats`、`login`、`threshold`、`test-notify`。
- 页面生成入口是 `cli.run_scan()` 末尾的 `report.render(...)`；`cli.cmd_report()` 只重建报告、不采集。
- 本地设置页由 `serve.py` 提供；`_apply_form()` 写回 `config.json`；带 `sync=1` 时会调用 `_git_sync()` 自动 commit + push。
- 重要：**GitHub Pages 不运行 `serve.py`，也不暴露 `/settings`**。

### 1.4 部署与自动化

`.github/workflows/radar.yml` 的实际行为：

1. 触发：`cron: "7 * * * *"` 和 `workflow_dispatch`。
2. `actions/checkout@v4` → `setup-python@v5`（Python 3.12）。
3. `actions/cache/restore@v4` 恢复 `data/`，键为 `radar-db-${{ github.run_id }}`，`restore-keys: radar-db-`。
4. 执行 `python radar.py scan`，设置 `continue-on-error: true`；`TZ=Asia/Shanghai`。
5. `actions/cache/save@v4` 保存 `data/`；即使扫描失败也执行。
6. 复制 `reports/latest.html` 到 `public/index.html`。
7. `peaceiris/actions-gh-pages@v4` 发布到 `gh-pages` 分支。

部署注意：

- `data/`、`reports/` 都在 `.gitignore` 内；**价格历史只靠 Actions Cache（或本地机器）保留**。Cache 过期/被回收时历史会丢，新的 CI 运行会从空库开始。
- `continue-on-error: true` 让扫描失败时仍可能发布一个“旧数据 + 新生成时间”的页面；当前页面会用 `datetime.now()` 作为“生成于”，无法据此判断最后成功抓取时间。
- Actions 的 `permissions.contents: write` 用于发布 `gh-pages`；不在前端暴露 token。
- 本次核对时 Actions API 最近记录显示 2026-12-20 06:14 UTC 左右的 dynamic run 成功（即 14:14 Asia/Shanghai）；但本地数据库已有 14:30 与 15:42 的本地扫描结果。线上页面因此滞后且数量不同。

---

## 2. 数据结构说明

### 2.1 SQLite 表

#### `deals`（商品/爆料主表）

| 字段 | 真实含义 | 备注 |
|---|---|---|
| `source`, `source_id` | 来源名 + 来源内 ID，联合主键 | 当前只有 `smzdm` |
| `brand` | 由标题归一化的品牌 | `detect_brand()`，含别名 |
| `title` | 来源标题 | 页面商品名直接取自这里 |
| `price` | **SMZDM 搜索结果 `article_price`** | 代码按数字解析；README 称为“爆料实付价”，但代码不校验它等于最终结算价或券后价 |
| `original_price` | 从正文文本正则抽取的“原价/售价/…” | 可为空；正则见 `models.PRICE_RE` |
| `platform` | 由 `article_mall[0]` 映射；否则从标题/正文猜；都不中则为“值得买” | 这是“购买渠道线索”，不保证始终准确 |
| `url` | SMZDM 文章页 | 报告里的“来源”实际跳到这 |
| `buy_url` | `direct_link` 或 `article_link` | 报告没有使用；本次导出为 `buyUrl` |
| `published_at` | 来源日期，几种格式解析为 `YYYY-MM-DDTHH:MM:SS` | 只给日期时会变成 `00:00:00`；有的为空 |
| `content` | 去 HTML 的正文前 500 字 | 报告不展示，仅供规则/调试 |
| `portion` | `solo / duo / family / breakfast / other` | 由标题关键词判断，不是来源字段 |
| `sku` | 品牌 + 标题编号，或清洗标题 | 用来做“同款”合并；只是粗粒度指纹 |
| `combo` | 标题是否像套餐/组合 | 0/1；不是原始数据标签 |
| `first_seen` | 本地首次入库时间 | 用来判断 30 天窗口、24h 新低比较等 |
| `last_seen` | 最近一次入库时间 | 每次 upsert 更新 |

> `Deal` 数据类还有运行时 `meal`、`tags` 属性；`to_row()` **没有**持久化它们。`meal` 只在扫描时的 `detect.evaluate()` 中由标题重新计算。报告统计并没有应用 `require_meal`。

#### `price_points`

```sql
source TEXT, source_id TEXT, ts TEXT, price REAL
```

设计意图是价格历史，但 `Store.upsert_deals()` 只在新商品或价格变化时插入点；当前库 1,046 个商品对应 1,046 条价格点，**每个商品只有一个点**。`detect.sku_prices()` 也没有读这张表。

#### `alerts`

```sql
id INTEGER PRIMARY KEY AUTOINCREMENT,
source TEXT, source_id TEXT, price REAL, reasons TEXT, sent_at TEXT
```

保存“已发生的提醒事件”，不是“所有命中”。`sent_at` 是写入时间。`reasons` 是拼接后的中文文本；原始规则 code 没有单独保存。

#### `meta`

当前实际只有 `last_scan` 一条，值是最后一次扫描结束时间。没有 `new_count`、`hit_count`、schema 版本或扫描批次 ID。

### 2.2 本次快照的数据质量事实

| 检查 | 结果 |
|---|---:|
| 全库商品 | 1,046 |
| `first_seen` 范围 | 2026-12-05 20:24:20 → 2026-12-19 08:29:57 |
| `published_at` 有值范围 | 2024-04-26 → 2026-12-19 |
| `published_at` 为空 | 10 |
| `original_price` 为空 | 154 |
| `original_price == price` | 737 |
| `original_price > price` | 147 |
| `original_price < price` | 8 |
| 报告口径内 `price < 全局保底价 ¥3` | 4（均为肯德基） |
| `price_points` 每个商品的价格点数 | 全部为 1 |
| `buy_url` / `url` 为空 | 0 / 0 |

解读：

- 有 737 条记录的 `original_price` 与 `price` **完全相等**，还有 8 条原价甚至低于现价。`original_price` 抽取不稳定，**不能直接当作划线原价或折扣基准**。原型只在 `originalPrice > price` 时显示划线价。
- “报告口径 784 条”包含 4 条低于全局保底 ¥3 的记录，因为它只应用了 `price>0`、`combo=1`、`price<=50`；`min_price` 和 `require_meal` 仅用于提醒判定。这个口径不能直接称为“全部正餐套餐”。
- 10 条商品完全没有发布时间；UI 必须把“来源未注明”作为正常状态处理，不能用入库时间冒充发布时间。
- 平台字段里“值得买”有 43 条：这说明平台推断没有得出具体团购平台，不代表购买平台是值得买。

### 2.3 请求字段与现有字段映射

| 新前端期望字段 | 当前可得 | 事实 |
|---|---|---|
| `id` | 导出时构造 | `source:source_id` |
| `brand` | `deals.brand` | 有值，但依据标题 |
| `productName` | `deals.title` | 直接映射 |
| `price` | `deals.price` | SMZDM `article_price` 爆料标价；不是统一校验过的实付价 |
| `originalPrice` | `deals.original_price` | 可空；有噪声 |
| `priceType` | 无独立字段 | 原型统一写 `reported_price`，并在界面标注“来源爆料价” |
| `platform` | `deals.platform` | 推断值，可能不可靠 |
| `sourceSite` | `deals.source` 映射 | `smzdm` → 什么值得买 |
| `sourceUrl` | `deals.url` | SMZDM 文章页 |
| `publishedAt` | `deals.published_at` | 可空；日期精度不一致 |
| `capturedAt` | `deals.first_seen` | 首次入库；另有 `lastSeenAt` |
| `alertedAt` | `alerts.sent_at` | 只能通过 join，且不是每个商品都有 |
| `threshold` | `config.json` | 品牌 `floor` / 重点 `ceiling` / watch 线；不存于 deals |
| `thresholdReason` | `alerts.reasons` 文本 | 仅提醒时存在；原始 code 未存 |
| `comboType` | `deals.focusSpec`（本次派生） | 由标题匹配重点规格（4+2 等），不是 DB 字段 |
| `conditions` | 无结构化字段 | 只散落在标题/正文，本次未导出 |
| `expireAt` | 无 | 数据源没有提供，禁止伪造 |

---

## 3. 数据采集流程说明

```text
config.json
    │
    ▼
radar.cli.run_scan()
    ├─ Store(db)                          SQLite
    ├─ sources.build(cfg)                仅 smzdm 启用
    ├─ for brand → for keyword:
    │      SmzdmSource.fetch(kw, pages)
    │         └─ GET search.smzdm.com/search_v4/search_data
    │              参数：keyword / page / order=time / limit=20 …
    │         └─ _row_to_deal(row)
    │              article_price → price
    │              article_content → 抽 original_price / platform
    │              article_date → published_at
    │              direct_link/article_link → buy_url
    │              title → brand / combo / meal / sku / portion
    └─ upsert_deals(all_deals.values())
           └─ 新行 INSERT；旧行 UPDATE；价格变化时写 price_points
    ▼
for deal in all_deals:
    is_fresh(7d) → detect.evaluate(deal, store, cfg)
       ├─ only_combo / require_meal / max_price / min_price 过滤
       ├─ watch 自定义线（命中时可越过全局上限）
       ├─ focus 重点线、floor 白菜线
       ├─ sku_low（同款其他 deals 的最低价，非时间序列）
       ├─ discount（price/original_price）
       └─ portion_low（默认关闭）
    ▼
同 brand+sku 只保留最便宜；按 (-score, price) 排序
首轮 first_run_max_alerts 截断
needs_notify → 24h 冷却 / 再降 3%
    ▼
非 dry-run 且非 quiet → notify.dispatch() + record_alerts()
quiet 时：本轮命中仍在内存里，但不写 alerts
    ▼
stats / recent(limit 40) / focus rows(limit 12 per brand) / alerts(24h)
    ▼
report.render(hits, recent, latest.html, stats, alerts, focus)
    ▼
meta.last_scan = now；写 scan.log
```

### 3.1 采集器关键细节

- **不是直爬美团/抖音/京东**。README 已实测这些入口有登录墙、风控或反爬；实际来源是 SMZDM 好价爆料，再解析其中可能的团购平台。
- `SmzdmSource._row_to_deal()` 只接受 `article_channel_type` 为空/`youhui`/`faxian`、有数字价格、标题能识别出品牌、且通过 `is_noise()` 的行。
- 关键词来自 `config.json` 的 `brands[].keywords`（当前每品牌 8–9 个）；`keyword_templates` 仅在品牌没有 keywords 时兜底。
- 当前配置：`pages=2`、`backfill_pages=3`、`order=time`、`delay_seconds=1.2`、`min_interval_minutes=20`。
- 平台解析：先读 `article_mall[0].article_title`，再 `PLATFORM_ALIAS` 映射；无果就从标题/正文里找 `美团/抖音/京东/淘宝/天猫/饿了么`；仍无果返回“值得买”。
- `original_price` 正则只认：“活动售价/原价/售价/门市价/专柜价/日常价 + 0–4 个非数字字符 + 数字 + 元”。
- 去重：同一次扫描按 `(source, source_id)` 去重；入库按主键 upsert；同 `brand+sku` 的命中只留最便宜的；通知受 24h 冷却约束。
- `watch` 自定义线命中时会跳回全局 `max_price` 之外；但 `recent()` / `brand_stats()` 仍只查 `price<=max_price`，所以这类提醒可能只在“本轮白菜价”出现，不进列表。

### 3.2 当前实际阈值（15:10 快照）

| 品牌 | 白菜线 | 重点规格 | 重点线 |
|---|---:|---|---:|
| 麦当劳 | ¥10 | 4+2 | ¥42 |
| 肯德基 | ¥10 | 4+2 | ¥35 |
| 塔斯汀 | ¥10 | 3+2 / 4+4 / 4+2 / 2+4 | ¥30 |

另有一条自定义线：**塔斯汀「3+2」≤ ¥20**，优先于全局上限。

全局：只收套餐组合、需要像一顿饭、现价 ≤ ¥50、忽略 < ¥3、只看近 7 天、同款冷却 24h、再降 ≥ 3% 可重提醒；`portion_percentile` 当前为 0（关闭）。

---

## 4. 现有业务功能说明

| 页面功能 | 当前实现 | 数据来源 | 审计结论 |
|---|---|---|---|
| 本轮白菜价 | `run_scan()` 的 `hits` 列表 → `report.render()` | 当次扫描的命中对象 | **仅存在于当次运行**；`cmd_report()` 传空列表，下一次运行/重建报告即消失。线上“本轮命中 1”只是当时快照 |
| 套餐收录数量 | `stats.total = sum(brand_stats.n)` | deals `combo=1` + `price<=max_price` | 口径不等于正餐数；未套用 `min_price` / `require_meal` |
| 本轮新增数量 | `new_count = store.upsert_deals(...)` 返回值 | 当时 upsert 的新行数 | 没有存库或 meta；换报告生成、`cmd_report()` 后无法恢复（快照中设为 `null`） |
| 数据库总量 | `store.count_deals()` | deals 全表 | 含所有历史、非套餐、超价记录 |
| 三品牌收录统计 | `store.brand_stats()` | deals | 计数为 784（麦当劳 306 / 肯德基 228 / 塔斯汀 250）；来自本地 15:10 快照 |
| 重点关注款 | `deals_matching(focus patterns, max_price=50, days=30)` + `sku` 去重 | deals 标题命中 | 目前是“标题写有该规格”，未按重点线 `ceiling` 过滤；`cmd_report()` 的另一条路径还未按 sku 去重 |
| 最近 24 小时提醒 | `store.recent_alerts(24)` → `alerts` join `deals` | alerts + deals | 只覆盖那些真正 `record_alerts()` 的事件：夜间 quiet、通知通道关闭/失败、首轮截断时没有记录；SQL `GROUP BY` 取哪一条并不确定 |
| 最近抓到的团购 | `store.recent(limit=40, max_price=50, combo_only=True)` | deals | 只取 40 条；当前线上页面看起来像完整列表，实际不是 |
| 各品牌白菜价阈值 | `cli.threshold_text(cfg)` 拼成一行 | config | 重点线、全局线、watch 都会显示；不显示 `require_meal` 等布尔门槛 |
| 商品来源跳转 | `report.py` 输出 `deals.url` | deals | 只跳 SMZDM 文章页；`buy_url` 未使用 |
| 本地阈值设置页 | `serve.py` 表单 → `config.json` → 可选 git push | config | 仅本地；`--lan` 模式无鉴权，会暴露可改配置并推远程的页面，慎用 |
| 计划任务 | `install_task.ps1`（本地）/ Actions cron（云端） | Windows 计划任务 / GitHub Actions | 本地与云端各自维护 DB，天然会产生数量漂移 |

### 4.1 本轮命中的数据实况（快照）

15:10 快照的最近 24 小时提醒去重后 5 条：

- 肯德基 元气1+1随心配两件套 — ¥9.9 — ≤白菜线 ¥10
- 麦当劳 生菜蛋沙拉叠叠卷组合 — ¥9.9 — ≤白菜线 ¥10
- 肯德基 冬日经典汉堡随心拼 5件套 — ¥26.8 — 原价 ¥65，5.9 折
- 肯德基 超值全家桶 — ¥48.9 — 同款新低（原文如此）
- 肯德基 冬日经典汉堡随心拼 5件套 — ¥26.8 — 原价 ¥65，5.9 折（另一条来源 / 更早提醒）

这 5 条与旧页面“本轮命中 3”不是同一概念：旧页面“本轮”来自最后一次扫描内存，而 24h 提醒来自 alerts 表。新前端在文案中已把“今日”明确为“最近 24 小时记录到的提醒”。

---

## 5. 前端可以直接消费的数据接口 / 文件

### 5.1 已交付的只读导出器

`tools/export_site_data.py`

- 以 SQLite `mode=ro` 打开；只读，不访问网络、不写数据库、不改判定。
- 输出：
  - `prototype/data/site-data.json`（格式化 JSON，便于调试）
  - `prototype/data/site-data.js`（`window.DEAL_RADAR_DATA = {...}`，无 HTTP 服务器时用 `file://` 打开的 fallback）
- 重新生成：

```powershell
cd "D:\Claude Code project\projects\团购雷达"
python tools\export_site_data.py
```

### 5.2 顶层契约（`schemaVersion: 1`）

```json
{
  "schemaVersion": 1,
  "meta": {
    "generatedAt": "2026-12-20T15:10:11",
    "lastScanAt": "2026-12-20T14:30:29",
    "timeZone": "Asia/Shanghai",
    "currency": "CNY",
    "sourceDb": "data/radar.db",
    "exporter": "tools/export_site_data.py"
  },
  "priceSemantics": {
    "price": "…article_price（爆料标价）；代码没有校验它一定等于最终实付价。",
    "originalPrice": "…缺失为 null，不推算。",
    "threshold": "…来自 config.json…"
  },
  "stats": {
    "scopeCount": 784,
    "allCount": 1046,
    "newCount": null,
    "byBrand": { "麦当劳": 306, "肯德基": 228, "塔斯汀": 250 },
    "alerts24h": 5
  },
  "rules": {
    "detect": { "only_combo": true, "require_meal": true, "max_price": 50, "min_price": 3, "discount_ratio": 0.5, "max_age_days": 7, "cooldown_hours": 24, "price_drop_retrigger": 0.03, "portion_percentile": 0 },
    "brands": [{ "name": "麦当劳", "floor": 10, "focusPatterns": ["4+2"], "focusCeiling": 42, "scopeCount": 306 }],
    "watch": [{ "contains": "3+2", "brand": "塔斯汀", "maxPrice": 20 }]
  },
  "platforms": { "scope": [], "all": [] },
  "alerts24h": [],
  "deals": []
}
```

> 上面的 JSON 是**结构节选**，三个品牌完整值、平台列表、数组内容在真实文件中。

### 5.3 `deals[]`

| 字段 | 类型 | 空值 | 说明 |
|---|---|---|---|
| `id` | string | 否 | `source:source_id`，稳定 ID |
| `source`, `sourceId` | string | 否 | 原始来源与来源 ID |
| `brand` | string | 否 | 当前为麦当劳/肯德基/塔斯汀 |
| `productName` | string | 否 | 来源标题 |
| `price` | number | 否 | 爆料标价 |
| `originalPrice` | number \| null | 是 | 有噪声，不推算 |
| `priceType` | string | 否 | 固定 `reported_price`（不冒充实付） |
| `platform` | string \| null | 是 | 推断的购买平台线索 |
| `sourceSite` | string | 否 | “什么值得买” |
| `sourceUrl` | string \| null | 是 | SMZDM 文章页 |
| `buyUrl` | string \| null | 是 | 来源提供的直达链接 |
| `publishedAt` | string \| null | 是 | 来源发布时间，精度不一 |
| `firstCapturedAt`, `lastSeenAt` | string \| null | 是 | 首次 / 最近入库时间 |
| `sku` | string \| null | 是 | 粗粒度同款指纹 |
| `portion` | string | 否 | 份量档（标题推断） |
| `combo` | boolean | 否 | 标题词是否命中组合 |
| `focusSpec` | string \| null | 是 | 标题命中的重点规格（4+2 / 3+2 / 4+4 / 2+4 等） |
| `inReportScope` | boolean | 否 | 与旧页面统计一致：`combo=1` 且 `0<price<=max_price` |
| `withinGlobalPriceBand` | boolean | 否 | 同时满足全局 `min_price` 与 `max_price` |

### 5.4 `alerts24h[]`

与 `deals` 的字段重叠（用于卡片直接展示），并额外带：

- `id`（`alert:<alertId>`）、`alertId`、`dealId`
- `alertAt`、`alertPrice`、`reason`（原文）、`triggerCode`、`triggerLabel`
- `triggerCode` 是从 `reasons` 文本映射：`floor / sku_low / discount / custom / focus / portion_low / unknown`。
- 同一 `(source, source_id)` 在 24h 窗口内只保留最新一条（与旧 `recent_alerts()` 的意图一致）。
- **没有** `alert` 的 deal 仍可在 `deals` 里；不能把“无提醒”误当作“从没命中过”。

### 5.5 原型当前消费方式

- HTTP：`fetch('data/site-data.json')`。
- `file://`：自动回退到 `data/site-data.js`。
- 无数据/加载失败：显示可重试的错误层。加载中：显示雷达扫描层 + 小雷达员。
- 纯展示层：搜索、品牌/平台/价格筛选、排序、分页、详情弹层都只在浏览器内完成，不写回数据。

---

## 6. 重构风险清单

| 优先级 | 风险 | 证据 | 建议与边界 |
|---|---|---|---|
| **P0** | “本轮命中”不持久，重建报告即消失 | `run_scan()` 把 `hits` 只传给 `report.render()`；`cmd_report()` 传 `[]`；`alerts` 不是同一集合 | 先新增 `scan_runs` / `scan_hits` 持久化“检测命中”与阈值快照；`alerts` 保留为“发送记录”。在此之前，新前端不要把“本轮”做成核心承诺 |
| **P0** | 价格历史其实不存在 | `price_points` 每个 SKU 1 条；`sku_prices()` 读 `deals` | 不画历史趋势；把规则文案改准为“同款其他爆料更低”；要历史必须在采集侧长期保存价格点 |
| **P0** | 提醒不完整 | quiet 时不 `record_alerts()`；即使 `notify.dispatch()` 返回失败，`run_scan()` 仍调用 `record_alerts()`；首轮可截断 | 检测命中与通知发送分离记录；前端明确“最近 24 小时提醒记录” |
| **P0** | 线上与本地数据漂移 | 线上 1,097 / 866；本地快照 1,046 / 784；线上生成 14:14，本地 `last_scan` 14:30 | 生产构建必须使用同一个 DB 读模型；发布前把 `last_scan` 与快照状态一起写入页面 |
| **P1** | 套餐口径不一 | 784 中包含 4 条 <¥3；`require_meal` 不用于统计 | 在 UI 明确标注“收录范围”，后续把统计口径统一为结构化字段（`is_meal` 持久化） |
| **P1** | 原价字段不可信 | 737 条 `original_price == price`，8 条低于现价 | 只在严格大于现价时展示，不推导折扣；需要抓取侧清洗 |
| **P1** | `--lan` 设置页可被局域网任意修改并 git push | `serve.py` 无鉴权，POST `/settings` 可 `_git_sync()` | 不对外暴露设置页；至少加访问令牌/仅本机绑定 |
| **P1** | URL 未校验协议 | `report.py` 只对 href 做 html.escape | 新前端已用 `safeUrl()` 仅允许 http/https；后续导出/渲染层也应校验 |
| **P2** | 历史/缓存丢失 | DB 不入库，依赖 Actions Cache；Cache 过期即重库 | 若要做长期历史，改用持久化 artifact / 外部 DB；页面标明来源快照 |
| **P2** | 生成时间≠扫描时间 | `report.py` 的 `now` 是渲染时间；Actions `continue-on-error` | 前端已展示 `meta.lastScanAt`；`generatedAt` 仅作快照构建时间 |
| **P2** | `cmd_report()` 重点款未按 sku 去重、统计与 `run_scan()` 可能不一致 | `cli.py:cmd_report()` 把各品牌列表直接 `sum` | 统一到同一个查询/读模型 |
| **P2** | 时间精度/缺失不一致 | 10 条无 published_at；date-only 被解析为 00:00 | 已在导出/界面区分“仅日期”与“具体时间”，空值为“来源未注明” |

---

## 7. 推荐的新前端架构

### 7.1 原则

- **采集/清洗/阈值/提醒仍归现有 Python 系统**；前端只读快照，绝不自行判定“白菜价”。
- 静态优先：新前端不需要 Node 运行时即可上线；用 ES modules + 原始 HTML/CSS 也能获得完整交互。若以后组件规模上升，再引入 Vite/框架，但必须保持 `site-data.json` 契约不变。
- 数据契约显式版本化：`schemaVersion` + 校验 + 空值策略。
- 所有数据状态可追溯：快照里同时带 `generatedAt` 与 `lastScanAt`，界面只以 `lastScanAt` 作为“数据更新”。
- 视觉规范独立于主站 WAT—SONS / LAB；不沿用主站字体、配色与版式。

### 7.2 生产接入（建议下一步，不影响当前采集）

1. `tools/export_site_data.py` 保持只读；在 `run_scan()` 成功生成报告之后调用同样的查询逻辑，输出 `public/data/site-data.json`。
2. `public/` 打包：
   - `index.html`（由原型改造成生产模板，或原样 copy 后由 JS 读快照）
   - `css/`、`js/`、`assets/`（含自托管字体、官方 Logo、原创 SVG）
   - `data/site-data.json`
3. 发布任务：把现有 `cp reports/latest.html public/index.html` 替换为“复制新站点 + 导出 JSON”。`/latest.html` 可以保留旧报告作对照，或 301 到 `/`。旧报告不再由 `report.render()` 生成，避免两套展示互相覆盖。
4. 缓存：`data/` 恢复/保存逻辑不变；另外可把 `schemaVersion`、`lastScanAt` 写进 artifact 元数据，方便排查。
5. 构建期验证：JSON schema 校验、字段完整性、价格/阈值数值类型、空状态、禁止 HTML 注入。

### 7.3 需要补的数据层（后续单独 PR）

建议新增最小表，不改判定函数：

```sql
CREATE TABLE scan_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  started_at TEXT, finished_at TEXT,
  new_count INTEGER, hit_count INTEGER,
  stats_json TEXT
);
CREATE TABLE scan_hits (
  run_id INTEGER, source TEXT, source_id TEXT,
  reasons_json TEXT, score INTEGER, focus TEXT,
  PRIMARY KEY (run_id, source, source_id)
);
```

记录时点应在 `detect.evaluate()` 完成后、通知/冷却截断之前；`alerts` 仍只表示发送事件。把 `threshold`（floor、ceiling、watch 快照）随 run 写入，才能回溯某条命中当时依据的线。若要历史趋势，需另存**每次扫描**的价格点，而不是只在价格变化时写一条。

### 7.4 新前端模块（与原型文件对应）

| 模块 | 原型文件/函数 | 职责 |
|---|---|---|
| Design tokens | `prototype/css/main.css :root` + `fonts.css` | 色彩、字体、阴影、间距、动效变量 |
| Header | `index.html .site-header` + `js/app.js` 菜单逻辑 | Logo、导航、搜索入口、数据更新时间 |
| HeroIllustration / Mascot | `index.html .hero`, `assets/mascot-*.svg`, `assets/food-*.svg` | 原创主视觉、三品牌 Logo 贴纸、今日最低价爆炸贴 |
| BrandSelector | `renderBrandCards()`, `syncBrandButtons()` | 三品牌入口、计数、当前选中态 |
| BestDealSection / DealCard | `renderDeals()` | 今日白菜价（最近 24h 提醒）、空状态 |
| ComboRanking | `renderRanking()`, `rankRow()` | 重点规格、平台/品牌/排序、展开 |
| AlertTimeline | `renderAlerts()`, `alertCard()` | 最近 24h 提醒与规则原文 |
| DealFilters / Archive | `renderArchive()` | 搜索、品牌、平台、价格上限、范围、排序、分页 |
| DealDetail | `openDetail()`, `#dealDialog` | 真实字段详情；不画虚假趋势 |
| DataSourceInfo / Footer | `.site-footer`, `.truth-box` | 来源、独立声明、口径与审计提示 |
| Data contract | `tools/export_site_data.py`, `prototype/data/site-data.json` | 只读数据接口 |

### 7.5 必须继续保持的验收门槛

- 三品牌统计数字与同一份 `site-data.json` 一致；品牌切换后数字同步变化。
- 任何 “价格” 字样都对应真实 `price`，且注明“来源爆料价”；不把 `originalPrice` 当成现价。
- 没有真实价格历史时，不出现趋势图、历史低价筛选或“历史新低”营销词。原型仅在提醒原因中保留“同款新低”**规则原文**并在审计/规则区说明其局限。
- 所有来源链接来自数据而非硬编码，且仅在 `http/https` 下可点击。
- 断网/空数据/单品牌无命中/筛到 0 条都能看到明确状态；不显示示例价。
- 键盘操作、`aria-pressed`/`aria-current`、关闭弹层 ESC、触屏≥44px、`prefers-reduced-motion` 都要过实测。
- 页面无控制台错误、无 404、无横向溢出；懒加载图片在滚动到视口时能正常加载。

---

## 8. 本次已交付（未越界）

- 本审计文件（当前文件）。
- `tools/export_site_data.py`：只读导出器。
- `prototype/data/site-data.json` / `.js`：真实数据快照。
- `prototype/`：真实数据驱动的可运行视觉原型（原创 SVG 吉祥物/食物、官方 Logo、响应式布局、筛选/搜索/排序/详情）。
- `DEAL_RADAR_ART_DIRECTION.md`：第二阶段视觉规范。
- `prototype/QA_REPORT.md`：浏览器实测与截图证据（由阶段 2 附带完成）。

仍然**没有**做的事：

- 没有改任何爬虫、采集、清洗、阈值、提醒逻辑；
- 没有把原型接入 GitHub Pages 自动发布；
- 没有把示例数据写进真实数据；
- 没有实现价格历史或伪造趋势。
