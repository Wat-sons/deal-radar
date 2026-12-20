# DEAL RADAR! · 美食情报局

新版团购雷达前端的源文件：最初作为 Phase 02 的卡通视觉原型制作，现在由 `tools/build_site.py` 接入生产发布。

- 线上地址：<https://wat-sons.github.io/deal-radar/>。
- 本目录的 `data/site-data.json` 是本地开发快照；每次正式发布时，Actions 会用扫描后的 SQLite 重新导出 `public/data/site-data.json`。
- 没有修改采集、清洗、判定、阈值或提醒逻辑。
- 没有示例价格：所有卡片、计数、提醒、榜单、档案都由 `data/site-data.json` 驱动。

## 运行

```powershell
cd "D:\Claude Code project\projects\团购雷达\prototype"
python -m http.server 5217 --bind 127.0.0.1
```

打开 <http://127.0.0.1:5217/>。

建议使用本地 HTTP 预览。直接双击 `index.html` 能通过 `data/site-data.js` 读到数据，但 Chrome 对 `file://` 字体会报 CORS，视觉会退回系统字体，因此只作为离线兜底。

## 重新生成数据快照

在仓库根目录：

```powershell
python tools\export_site_data.py
```

当前原型快照：`generatedAt = 2026-12-20T15:10:11`，`lastScanAt = 2026-12-20T14:30:29`，1,046 条商品 / 784 条报告口径 / 5 条 24h 提醒。数据库若继续被定时任务更新，需要重新导出后复核页面数字。

## 生产构建与发布

在仓库根目录：

```powershell
python -m unittest tests.test_site_build -v
python tools\build_site.py --out public
```

`build_site.py` 会复制本目录的 `index.html / css / js / assets`（不复制 `evidence / tests / 文档 / 旧快照`），从 `data/radar.db` 重新导出 `site-data.json` 与 `site-data.js`，再写入 `public/`。`.github/workflows/radar.yml` 在以下情况运行：

- 每小时定时扫描（cron）；
- 手动 `workflow_dispatch`；
- `main` 上改动前端、构建脚本、导出器、`radar/` 或 `config.json` 时 push。

Actions 的顺序是：恢复 SQLite 缓存 → 单元测试 → 采集 → 保存缓存 → 重新构建 `public/` → 发布 `gh-pages`。`public/` 是构建产物，已在 `.gitignore` 中忽略。

导出器固定使用 Asia/Shanghai 计算 24 小时窗口；即使 runner 的 host 时区是 UTC，`generatedAt` 也带 `+08:00`。

## 已实现的能力

- Hero：原创小雷达员（兴奋态）+ 三品牌官方 Logo 贴纸 + 真实最低提醒价爆炸贴。
- 今日白菜价：最近 24 小时提醒中价格最低的 3 条；选中的品牌没有提醒时显示真空状态。
- 品牌专区：官方 Logo 的品牌选择器，点击后全站统计、榜单、提醒、档案同步过滤。
- 重点套餐榜：全部规格 / 4+2 / 3+2 / 4+4 / 2+4（按数据动态生成）；品牌、平台、排序、展开/收起。
- 降价情报站：最近 24 小时提醒时间线 + 规则原文 + 来源链接。
- 团购档案：搜索、品牌、平台、价格上限、收录范围/全库、排序、分页。
- 详情弹层：真实字段、提醒价与当前档案价差异提示、来源外链、无虚假价格趋势。
- 价格规则：品牌线、重点线、触发逻辑、全局门槛、自定义线与数据诚实说明。
- 加载状态、错误层（可重试）、空状态、骨架式「扫描」界面。
- 响应式：320–1440px，无页面横向溢出；移动端品牌卡横向滑动；触控目标 ≥44px。
- 键盘：Tab 焦点、Enter/Space 操作、Esc 关闭菜单/弹层、弹层关闭后焦点返回触发按钮。
- `prefers-reduced-motion`：关闭走马灯/吉祥物常驻动画，取消平滑滚动。

数据口径、限制与后续建议见 `../DEAL_RADAR_AUDIT.md`；视觉规范见 `../DEAL_RADAR_ART_DIRECTION.md`。

## 验收

启动服务后，在已安装 Playwright 的环境里运行：

```powershell
cd "D:\Claude Code project\projects\团购雷达\prototype"
$env:PROTOTYPE_URL = "http://127.0.0.1:5217/"
node tests\verify-prototype.cjs
```

本机执行时，验收脚本复用了主站已安装的依赖：

```powershell
$env:NODE_PATH = "D:\Claude Code project\projects\项目主站\node_modules"
```

另一台机器需要可用的 `playwright` 与 `@axe-core/playwright`；脚本默认用本机 Chrome（可用 `PW_CHANNEL` 指定 Playwright channel）。验收结果与截图在 `evidence/`，说明见 `QA_REPORT.md`。

## 文件地图

```text
prototype/
├─ index.html
├─ css/
│  ├─ fonts.css                 自托管 @font-face（unicode-range 分片）
│  └─ main.css                  设计 tokens + 组件 + 响应式 + reduced motion
├─ js/
│  ├─ utils.js                  转义 / 日期 / 价格 / URL 校验
│  └─ app.js                    数据加载、全部渲染、筛选、搜索、详情、菜单
├─ data/
│  ├─ site-data.json            HTTP 读取的真实快照
│  └─ site-data.js              file:// fallback
├─ assets/
│  ├─ brand-mark.svg
│  ├─ mascot-idle.svg
│  ├─ mascot-excited.svg
│  ├─ mascot-scan.svg
│  ├─ food-*.svg                7 个原创食物/券图形
│  ├─ burst-yellow.svg
│  ├─ logos/                    官方 Logo 原始文件 + SOURCES.md
│  └─ fonts/                    WOFF2 分片 + OFL 许可证
├─ tests/
│  └─ verify-prototype.cjs      Playwright + axe 验收脚本
└─ evidence/                    对比截图、验收截图、qa-metrics.json
```

## 已知边界

- **不宣称历史最低。** `price_points` 每商品只有一个点；规则原文里的“同款新低”实际上是同款其他爆料最低价，页面规则区有说明，详情不画价格走势。
- **“今日”指最近 24 小时提醒记录**，不是自然日完整扫描；无提醒不代表该品牌没有在库套餐。
- **`newCount` 不显示。** 原系统没有持久化每轮新增数，导出器因此写 `null`，不用 0 或示例数字填充。
- **本地快照与线上数据可能不同。** 本目录的 `data/` 是离线开发快照；线上由 Actions 每次从自己的缓存数据库重新导出，因此数字以线上 `lastScanAt` 为准。
- **仍不是 Phase 04 终验。** 已接入生产发布并做了上线后浏览器复核，但没有真人视觉评审、跨浏览器矩阵或正式压测。
- 官方 Logo 来自品牌官网，仅用于商品来源识别；与三品牌无官方关联。
