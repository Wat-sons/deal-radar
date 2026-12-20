# 团购雷达

**在线看新版：<https://wat-sons.github.io/deal-radar/>**（卡通前端，Actions 定时扫描后自动发布）

> **2026-12-20：Phase 01–03 已完成，新版前端已上线。**
> 工程与数据审计见 [DEAL_RADAR_AUDIT.md](DEAL_RADAR_AUDIT.md)；
> 卡通视觉规范见 [DEAL_RADAR_ART_DIRECTION.md](DEAL_RADAR_ART_DIRECTION.md)；
> 新版前端源码与本地预览见 [prototype/README.md](prototype/README.md)；
> 上线后的浏览器复核结果见 [prototype/QA_REPORT.md](prototype/QA_REPORT.md)。采集与判定逻辑未改。

盯麦当劳 / 肯德基 / 塔斯汀的美团团购套餐，**50 元以内、价格跌破你自己定的「白菜线」就弹通知**。

- 数据：什么值得买（SMZDM）本地生活频道，聚合了美团、抖音、淘宝的团购爆料；标题是商品名，`price` 取自 `article_price`（爆料标价，不等同于经核验的最终实付价）
- 判定：白菜线 / 同款其他爆料最低 / 原价 5 折以下（可选：同品类分位）——当前实现与“历史新低”的语义差异见审计报告
- 通知：Windows 桌面 toast、企业微信 / 钉钉 / 飞书 / Server酱 / Telegram、邮件
- 新版前端：源文件在 `prototype/`，由 `tools/build_site.py` 从 SQLite 重新导出快照后构建；Actions 在定时任务、手动触发或前端相关文件 push 时发布到 `gh-pages`
- 产物：`reports/latest.html`（卡片式报告），`data/radar.db`（含 `price_points` 表；当前每个商品仅一个价格点，实际“同款新低”比较读取 `deals`，并非时间序列）

## 快速开始

```powershell
cd "D:\Claude Code project\projects\团购雷达"
python radar.py init          # 生成 config.json
python radar.py scan --open   # 扫一轮，弹通知并打开报告
```

第一次跑会自动「建库」：每个品牌 8~9 个关键词 × 最多 3 页，约 90 秒，能拿 500~700 条。

后续可以只跑增量：

```powershell
python radar.py scan          # 常规扫一轮
python radar.py stats         # 看收录了多少、各家最低价
python radar.py report --open # 用已有数据重生成报告
python radar.py watch --interval 20   # 常驻，每 20 分钟一轮
```

## 让它自己跑：注册计划任务

```powershell
powershell -ExecutionPolicy Bypass -File .\install_task.ps1           # 默认每 60 分钟
powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Interval 30
powershell -ExecutionPolicy Bypass -File .\install_task.ps1 -Remove   # 卸载
```

用 `pythonw.exe` 静默运行，日志追加到 `logs\scan.log`（超过 1MB 自动轮转成 `scan.old.log`），
异常堆栈写 `logs\error.log`。

夜间默认免打扰（23:00–07:00 只扫描写报告，不弹窗），改 `config.json`：

```json
"notify": { "quiet_hours": [23, 7] }
```

设成 `[]` 就是全天推送。

## 网页查看

报告本身就是个自包含的 HTML：双击 `reports\latest.html` 就能看。

新版卡通前端（线上同款）：`prototype/` 是源码，本机预览方法见 [prototype/README.md](prototype/README.md)。

想用浏览器一直开着当面板：

```powershell
python serve.py --lan      # 或双击 serve.bat
```

- 本机：<http://127.0.0.1:8765/>
- 手机（同一个 Wi-Fi）：`http://<本机局域网IP>:8765/`，比如 `http://192.168.1.202:8765/`
- 每次 `scan` 跑完 `latest.html` 会被覆盖，网页刷新一下就是最新数据

这只是**局域网**页面，外网打不开。要公网访问得自己加一层：Cloudflare Tunnel（`cloudflared tunnel --url http://127.0.0.1:8765`）、
frp、或者把 `reports\latest.html` 传到静态托管（GitHub Pages / 对象存储）都行。

## 部署到 GitHub Actions（可选）

这台机器关机也想继续抓，可以放到 GitHub 跑。仓库里已经带好 `.github/workflows/radar.yml`：

- 每小时第 7 分钟跑一次 `python radar.py scan`（`workflow_dispatch` 或前端/配置相关文件的 push 也会触发）
- 价格历史库用 Actions 缓存跨轮保留（缓存被回收就重新建库，不影响用）
- 扫描后由 `tools/build_site.py --out public` 重新导出 DB 快照并构建新版前端，再发布到 **GitHub Pages** 的 `gh-pages` 分支，得到一个公网地址，手机随时看
- 旧的 `reports/latest.html` 仍供本机 `serve.py` 使用，不再发布到 Pages
- 通知走 webhook（服务器上没有 Windows toast）

### 步骤

1. 新建一个仓库（**public**，Actions 免费额度才不受限），把本目录推上去：

```powershell
cd "D:\Claude Code project\projects\团购雷达"
git init
git add .
git commit -m "deal radar"
git branch -M main
git remote add origin https://github.com/<你的用户名>/<仓库名>.git
git push -u origin main
```

2. 仓库 → Settings → **Pages** → Source 选 **GitHub Actions**
3. 仓库 → Settings → Secrets and variables → Actions，加两个 secret：
   - `RADAR_WEBHOOK_URL`：企业微信/钉钉/飞书/Server酱的 webhook 地址
   - `RADAR_WEBHOOK_TYPE`：`wecom` / `dingtalk` / `feishu` / `serverchan`
4. 仓库 → Actions → deal-radar → **Run workflow** 手动跑一次，看日志

### 注意事项

- **cron 不精确**：GitHub 的高峰期会延迟 5~15 分钟，偶尔跳过；一小时一次够用
- **60 天无提交会自动停用**：定时任务会被 GitHub 暂停，去 Actions 点一下重新启用即可
- **境外 IP 可能被值得买风控**：runner 在美国，第一次跑要看日志里 `smzdm` 那几行有没有报错；
  如果被拦，退回本机跑（`install_task.ps1`）或换国内 VPS
- **缓存不是长期存储**：7 天不跑就会被清，届时重新建库
- 别把 `browser_profile/` 提交上去；`config.json` 已跟踪但可能包含 webhook 私密地址，公开仓库里不要填真实 key（`.gitignore` 只排掉了前者）

### 在网页上改（不用敲命令）

```powershell
python serve.py --lan      # 或双击 serve.bat
```

打开 <http://127.0.0.1:8765/>，右下角有个 **⚙ 阈值** 按钮，点进去就是设置页：

- 品牌线：每个品牌的白菜线 + 重点规格线，直接填数字
- 全局：`max_price` / `min_price`
- 指定商品线：每行一条 `关键词|品牌|价格`
- **保存** → 写进 `config.json`，下一轮扫描生效
- **保存并同步到 GitHub** → 顺手 commit + push，云端下一轮按新阈值跑

手机连同一个 Wi-Fi 也能开：`http://<本机IP>:8765/settings`。

> GitHub Pages 上的新版前端是只读静态页，只能看不能改；要改阈值走本机这个页面。

## 判定规则

一条商品命中任意一条就提醒：

| 规则 | 含义 | 默认 |
|---|---|---|
| `focus` | 命中品牌重点规格（4+2 / 3+2 / 4+4 …）且够便宜 | 麦当劳 4+2≤42、肯德基 4+2≤35、塔斯汀 3+2·4+4·4+2·2+4≤30 |
| `floor` | 现价 ≤ 品牌白菜线 | 麦当劳 15、肯德基 15、塔斯汀 14 |
| `sku_low` | 同款商品比历史最低还低 | 自动，需 ≥2 条历史 |
| `discount` | 现价 ≤ 原价 × 0.5 | 自动 |
| `portion_low` | 现价 ≤ 同品牌同份量档最低 20% | **默认关闭**，`portion_percentile>0` 才开 |

去噪：

- `max_price`：**只看 50 元以内的套餐**（默认 50，设 0 不限）；超过的直接不提醒、不进报告列表
- `only_combo`：只认套餐/组合（有「餐/套/件/桶/1+1」），单点薯条不提醒
- `require_meal`：还要像一顿饭（有堡/饭/卷/粥/帕尼尼/麦满分/桶/1+1），纯小食拼盘不提醒
- 同款多条爆料只留最便宜的一条；同一商品 24h 内只提醒一次，除非再降 3%

改预算或白菜线直接改 `config.json`：

```json
"detect": { "max_price": 50.0 },
"brands": [
  {"name": "麦当劳", "keyword": "麦当劳", "floor": 15.0,
   "focus": {"patterns": ["4+2"], "ceiling": 42.0}}
]
```

### 重点关注款（4+2 / 3+2 / 4+4）

每个品牌可以配一组「重点规格」：标题里命中 `pattern`（空格、全角 ＋ 都会归一化）
就算重点款，按 `ceiling` 这条独立的线判定，命中后会：

- 加 2 分权重，排在提醒最前面
- 通知和卡片上打 ⭐ 标记
- 报告里单独一个「⭐ 重点关注款」表格，列出最近 30 天所有该类商品（不管有没有触发提醒），方便你自己扫一眼

默认配的是：麦当劳 `4+2`（≤42）、肯德基 `4+2`（≤35）、塔斯汀 `3+2 / 4+4 / 4+2 / 2+4`（≤30）。
`ceiling` 设 0 就是「只打标不额外提醒」。想加别的规格（比如 `4+4+4`、`6+6`）直接往数组里塞。

## 自己调价格阈值

不用手改 JSON，一条命令就能看/改，改完下一轮扫描立即生效（计划任务不用重启）。

**最省事：交互式向导**，按数字选就行：

```powershell
python radar.py threshold -i
```

```
==================================================
  1. 麦当劳  白菜线 ≤¥15  重点 4+2 ≤¥42
  2. 肯德基  白菜线 ≤¥15  重点 4+2 ≤¥35
  3. 塔斯汀  白菜线 ≤¥14  重点 3+2/4+4/4+2/2+4 ≤¥30
  4. 全局上限（现在 ¥50）
  5. 加一条「指定商品」线
  0. 退出
选一个改：_
```

**或者直接带参数**：

```powershell
python radar.py threshold                                  # 看当前所有阈值
python radar.py threshold --brand 麦当劳 --floor 13.5        # 改白菜线
python radar.py threshold --brand 塔斯汀 --focus 4+4 --ceiling 28   # 加重点规格
python radar.py threshold --brand 肯德基 --focus 4+2 --ceiling 32   # 改已有规格的线
python radar.py threshold --max 45                          # 改全局上限
python radar.py threshold --add "随心配4+2" --price 30 --brand 麦当劳  # 按商品名单独设线
python radar.py threshold --rm 1                            # 删掉第 1 条自定义阈值
```

四层阈值，从细到粗：

| 层级 | 作用 | 例子 |
|---|---|---|
| 自定义阈值 `watch` | 标题含某词的商品，单独一条线，**优先于全局上限** | 「随心配4+2」≤30，哪怕全局设了 50 也按 30 判 |
| 重点规格 `focus` | 4+2 / 3+2 / 4+4 这类规格，一条线 | 麦当劳 4+2 ≤42 |
| 白菜线 `floor` | 品牌级别的底价 | 麦当劳 ≤15 |
| 全局 `max_price` | 超过就不看 | ≤50 |

报告顶部会把当前阈值打出来（`阈值：麦当劳 ≤¥15（4+2 ≤42） · …`），一眼能看到现在按什么在判。

**也可以直接改 `config.json`**（改完同样下一轮生效）：

```json
"detect": {"max_price": 50, "min_price": 3},
"brands": [
  {"name": "麦当劳", "floor": 15.0,
   "focus": {"patterns": ["4+2"], "ceiling": 42.0}},
  {"name": "肯德基", "floor": 15.0,
   "focus": {"patterns": ["4+2"], "ceiling": 35.0}},
  {"name": "塔斯汀", "floor": 14.0,
   "focus": {"patterns": ["3+2", "4+4", "4+2", "2+4"], "ceiling": 30.0}}
],
"watch": [
  {"contains": "随心配4+2", "brand": "麦当劳", "max_price": 30}
]
```

字段含义：

| 字段 | 含义 | 写 0 会怎样 |
|---|---|---|
| `brands[].floor` | 这个品牌的白菜线 | 不按品牌底价判 |
| `brands[].focus.patterns` | 重点规格关键词（空格/全角＋会自动归一） | 空数组 = 没有重点规格 |
| `brands[].focus.ceiling` | 重点规格的价线 | 只打 ⭐ 不额外提醒 |
| `detect.max_price` | 全局上限 | 不限 |
| `detect.min_price` | 保底价，低于它视为代金券凑数 | 不过滤 |
| `watch[].max_price` | 指定商品的线，**优先于全局上限** | 该条失效 |

## 通知渠道

默认只弹 Windows toast（无需任何账号）。要推到手机：

```json
"notify": {
  "toast": true,
  "webhook": {"enabled": true, "type": "wecom", "url": "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"}
}
```

`type` 支持：

| type | url 填什么 |
|---|---|
| `wecom` | 企业微信群机器人 webhook |
| `dingtalk` | 钉钉群机器人 webhook |
| `feishu` | 飞书群机器人 webhook |
| `serverchan` | `https://sctapi.ftqq.com/<SENDKEY>.send` |
| `telegram` | `https://api.telegram.org/bot<TOKEN>/sendMessage`，另配 `"chat_id": "123"` |
| 其他 | 直接把 `{title, text}` POST 过去 |

也可以用环境变量临时覆盖，不把 key 写进文件：

```powershell
$env:RADAR_WEBHOOK_TYPE="wecom"
$env:RADAR_WEBHOOK_URL="https://qyapi.weixin.qq.com/..."
python radar.py scan
```

邮件：`notify.email` 里填 SMTP 信息并 `"enabled": true`（QQ 邮箱用授权码，`smtp_host` 写 `smtp.qq.com`，端口 465）。

自检通知通道：

```powershell
python radar.py test-notify
```

## 数据源说明（重要）

### 为什么走值得买，而不是直接爬美团/抖音

这些是我逐个实测过的结论，不是猜的：

| 通道 | 实测结果 |
|---|---|
| `www.meituan.com` | 已经变成**企业官网**，`/s/麦当劳` 直接 404；消费端入口 `i.meituan.com` 跳 `verify.meituan.com` 滑块 |
| 大众点评 PC/H5 | 302 到 `verify.meituan.com`（滑块）或 `mlogin`（登录） |
| 美团直达 `meituan.com/code=xxx` | 404，值得买里存的旧直达链接已失效 |
| 抖音 Web 搜索 | `status_code=2483：请先登录，再继续搜索吧` |
| 抖音团购商品页 `haohuo.jinritemai.com` | 「检测到当前环境存在安全风险，请进入抖音查看」 |
| 微博 / 小红书 / 京东搜索 | 登录墙或风控页 |
| 券妈妈「麦肯券」 | 只有优惠券海报图，没有结构化价格 |
| 慢慢买「卡券本地」 | 能渲染，但关键词搜索不生效，返回的是无关白菜价 |

值得买的本地生活频道是人工搬运的好价爆料：标题就是「麦当劳 随心配1+1三件套」，
价格是实付价，正文写明「美团网此款目前活动售价…」，部分条目直接标注「KFC抖音团购优惠兑换券」。
所以它同时覆盖美团、抖音、淘宝、京东，且没有反爬对抗成本。

### 覆盖是怎么堆上去的

单个关键词在值得买最多翻到第 3 页（约 45 条）就空了，所以**广度靠关键词矩阵，不靠翻页**：

```
麦当劳  8 个：麦当劳 / 团购 / 套餐 / 优惠券 / 好价 / 1+1 / 4+2 / 抖音团购
肯德基  8 个：肯德基 / 团购 / 套餐 / 优惠券 / 好价 / 疯狂星期四 / 4+2 / 抖音团购
塔斯汀  9 个：塔斯汀 / 团购 / 套餐 / 优惠券 / 好价 / 3+2 / 4+4 / 4+2 / 抖音团购
```

实测：2 个关键词只能拿到 238 条，扩到 8~9 个后拿到 **677 条**（其中 ≤50 元套餐 535 条），
麦当劳 214 / 塔斯汀 177 / 肯德基 144。每轮扫描约 90 秒、25 个请求，一小时一次完全够。

### 想接平台官方 API（需要账号）

如果真要「平台侧全量、实时」的价格，只能走官方开放平台，都需要企业/服务商资质或推广位：

- 美团联盟（CPS）：推广链接、订单查询，需要 APPKey + 签名密钥 ——
  <https://page.meituan.net/html/1716446577234_dda68e/index.html>
- 抖音生活服务开放平台：商品查询/发布接口，面向商家和服务商 ——
  <https://partner.open-douyin.com/docs/resource/zh-CN/local-life/develop/capability/basic/goods-introduce>
- 第三方转售（如 ecapi.cn 的美团闪购 CPS）：要买 key

框架已经留好：`sources/base.py` 的 `Source.fetch(keyword, pages)` 返回 `Deal` 列表即可，
去重、基线、提醒、报告都不用改。拿到 key 之后照着 `sources/smzdm.py` 抄一个类，
在 `config.json` 的 `sources` 里打开就行。

### 想接抖音登录态（自己扫码）

1. 用持久化 profile 扫一次码：
   `python -c "from playwright.sync_api import sync_playwright as p; p().chromium.launch_persistent_context(r'.\browser_profile\douyin', channel='chrome', headless=False)"`
2. 之后用同一个 `user_data_dir` 无头启动，`page.on("response")` 拦
   `/aweme/v1/web/general/search/single/` 的 JSON，取 `data[].aweme_info.anchor_info` 里的团购商品；
3. 包成 `Deal` 返回。

代价：账号有被封/限流的风险，而且登录态会过期，需要不定期重扫。

## 目录

```
团购雷达\
├─ radar.py              入口
├─ config.json           配置（init 生成）
├─ radar\
│  ├─ cli.py             命令与扫描编排
│  ├─ models.py          Deal / 品牌识别 / 套餐判定
│  ├─ sources\smzdm.py   值得买采集器
│  ├─ detect.py          白菜价判定
│  ├─ db.py              SQLite
│  ├─ notify.py          toast / webhook / 邮件
│  └─ report.py          HTML 报告
├─ data\radar.db         价格历史
├─ reports\latest.html   最新报告
├─ prototype\            新版前端源码（视觉规范与本地预览见其 README）
├─ tools\build_site.py   新版前端构建脚本（扫描后写入 public\）
├─ tests\                新版前端的构建/时区测试
├─ logs\scan.log         定时任务日志
├─ run_scan.bat          手动跑一轮（带日志）
└─ install_task.ps1      注册计划任务
```

## 已知限制

- 值得买的价格取自 `article_price` 的**爆料标价**（不等同于经核验的最终实付价），可能已失效/限地区/需用券，下单前点进详情核对
- 美团团购价随城市、账号（新人券/会员）浮动，报告里的价格是爆料人的价格
- 同一商品不同爆料人价格不同，程序只留最低那条
- 塔斯汀在值得买上的爆料量比麦当劳/肯德基少，命中会稀疏一些
- **淘宝直播的代下单券**也会被抓进来（价格确实低，但要加客服代拍），不想要可以按 `platform` 过滤
- `price_points` 当前每商品只有一个点；「同款新低」实际比较其他爆料的最低价，并非完整时间序列（详见 `DEAL_RADAR_AUDIT.md`）
