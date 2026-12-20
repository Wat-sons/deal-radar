# DEAL RADAR · 视觉与上线 QA REPORT

> 日期：2026-12-20
> 对象：`prototype/` 可运行原型
> 数据快照：`data/site-data.json`（`generatedAt 15:10:11`，`lastScanAt 14:30:29`）
> 测试工具：Playwright 1.66.1 + Chrome 159.0.8154.59 + axe-core Playwright 4.14.1
> 验收脚本：`tests/verify-prototype.cjs`
> 机器可读结果：`evidence/qa-metrics.json`；完整日志：`evidence/qa-run.log`

## 1. 结论

**38 项自动检查全部 PASS。**
默认桌面态、桌面品牌筛选态、桌面详情弹层、默认移动态共 4 次 axe-core 扫描均为 **0 violations**。

本报告记录两段验证：§2–§7 是 **Phase 02 原型快照**的浏览器实测，§8 是 2026-12-20 上线后的 GitHub Pages 复核。它不是完整的 Phase 04 上线前验收：

- Phase 02 阶段最初没有部署；随后新版已接入 Actions 并发布到 GitHub Pages（见 §8）。
- 没有进行真人视觉评审、跨浏览器矩阵（Safari / Firefox / 真机）或正式压测。
- 没有逐条验证外部来源页面是否仍可访问；已确认外链存在且带安全属性。

## 2. 自动验收通过项

| 组 | 检查 | 结果 |
|---|---|---:|
| 基础 | 标题、初始加载、真实 24h 提醒数、在库数、第一张卡 | PASS |
| 基础 | 1440px 无页面横向溢出 | PASS |
| 基础 | 所有图片在滚动触发懒加载后有 `naturalWidth`（58 张） | PASS |
| 基础 | 6 个初始外部来源链接均 `target=_blank` + `rel=noopener noreferrer` | PASS |
| 基础 | 桌面正常流程 0 console error / 0 failed request | PASS |
| 品牌 | 点击肯德基 → 提醒 4 / 在库 228；品牌区、Hero、档案计数同步 | PASS |
| 品牌 | 塔斯汀无提醒 → 显示真空态，Hero 价格 `—`，不出现假价格 | PASS |
| 品牌 | 清除品牌 → 恢复全部品牌、提醒 5 / 在库 784 | PASS |
| 搜索 | Header 搜索入口 → 滚动到档案并聚焦搜索框 | PASS |
| 搜索 | 输入“帕尼尼” → 44 条；可见标题都包含关键词 | PASS |
| 搜索 | 输入不存在的词 → 空状态 → 清空筛选恢复 784 条 | PASS |
| 搜索 | 档案价格降序排序（“帕尼尼”结果） | PASS |
| 档案 | 收录范围 784 ↔ 全库历史 1,046；价格上限自动 50 ↔ 不限 | PASS |
| 档案 | 第 2 页/98 页切换，卡片变化并可切回 | PASS |
| 档案 | 用下拉筛选“肯德基”，再用区块顶部芯片清除 | PASS |
| 榜单 | 4+4 规格筛选 → 2 条，且都是 4+4 | PASS |
| 榜单 | 平台“美团” → 可见行都包含美团 | PASS |
| 榜单 | 价格降序：47.9 ≥ 46.9 ≥ 46.9 ≥ 45.9 ≥ 42.3 ≥ 41.9 | PASS |
| 榜单 | 展开/收起：6 ↔ 31 条，`aria-expanded` 同步 | PASS |
| 弹层 | 打开榜单详情，标题与列表一致，说明“不绘制价格趋势” | PASS |
| 弹层 | Esc 关闭 → 焦点回到触发按钮 | PASS |
| 弹层 | 打开提醒详情 → 出现“规则原文”；关闭按钮有效 | PASS |
| 无障碍 | axe-core：桌面默认态 / 桌面品牌筛选态 / 桌面详情态 / 移动默认态 = 0 violations | PASS |
| 移动 | 390px 无横向溢出；截图成功 | PASS |
| 移动 | 可见交互控件高度全部 ≥44px | PASS |
| 移动 | 菜单打开 / Esc 关闭 / 焦点回菜单按钮 / 锚点跳转（#alerts top=86px） | PASS |
| 移动 | 品牌选择器可横向滑动：scrollWidth 953 > clientWidth 366 | PASS |
| 移动 | 搜索入口仍聚焦搜索框 | PASS |
| 移动 | 详情弹窗宽 354px，左右边界在 390px 视口内 | PASS |
| 移动 | 档案品牌同步 → 麦当劳 306 条，再切回全部 | PASS |
| 移动 | 0 console error / 0 failed request | PASS |
| 多宽度 | 1440 / 1280 / 1041 / 1024 / 900 / 820 / 768 / 430 / 390 / 360 / 320 全部无横向溢出 | PASS |
| 动效 | `prefers-reduced-motion` 下 ticker/mascot 动画为 none，滚动即时，弹层仍可操作 | PASS |
| 错误 | 拦截两份数据文件 → 显示“雷达暂时没信号” + 重试按钮 | PASS |
| 空数据 | 商品和提醒都为空：Hero 价格 `—`、0 条、四个区块均显示空状态、页面无异常 | PASS |

### 2.1 各宽度文档高度（几何测量，不是性能结论）

| 宽度 | scrollWidth | 文档高度 |
|---:|---:|---:|
| 1440 | 1440 | 7,837 |
| 1280 | 1280 | 7,808 |
| 1041 | 1041 | 7,502 |
| 1024 | 1024 | 7,851 |
| 900 | 900 | 9,459 |
| 820 | 820 | 9,418 |
| 768 | 768 | 9,419 |
| 430 | 430 | 11,127 |
| 390 | 390 | 11,228 |
| 360 | 360 | 11,511 |
| 320 | 320 | 12,139 |

## 3. 视觉与截图证据

截图使用 Playwright 在实际 Chrome 中截取；为避免帧差，截图时使用 `animations: disabled`。原始测试截图：

| 文件 | 内容 |
|---|---|
| [before-live.png](evidence/before-live.png) | 改版前线上旧页面（1440px，全页） |
| [before-live-mobile.png](evidence/before-live-mobile.png) | 改版前旧页面（390px，全页） |
| [desktop-1440-hero.png](evidence/desktop-1440-hero.png) | 新版桌面首屏（1440×1000 视口） |
| [desktop-1440-full.png](evidence/desktop-1440-full.png) | 新版桌面全页 |
| [desktop-1440-detail.png](evidence/desktop-1440-detail.png) | 详情弹层打开 |
| [desktop-1440-tastien-empty.png](evidence/desktop-1440-tastien-empty.png) | 选择塔斯汀后的无提醒空状态 |
| [mobile-390-hero.png](evidence/mobile-390-hero.png) | 新版移动首屏 |
| [mobile-390-full.png](evidence/mobile-390-full.png) | 新版移动全页 |
| [mobile-390-dialog.png](evidence/mobile-390-dialog.png) | 移动端详情弹层 |

直接对比旧版与新版首屏：

[旧版全页](evidence/before-live.png) → [新版全页](evidence/desktop-1440-full.png)

**截图能证明的：** 布局真实渲染、颜色/字体/图片加载、交互后状态变化、原生弹窗、移动端不溢出。
**截图不能替代的：** 人眼对“是否好看、是否有食欲、品牌辨识是否足够”的最终审美判断。本报告不把自动检查冒充视觉审美 PASS；这一项需要用户/设计评审实际查看。

## 4. 性能与体积（原型阶段基线，不是上线结论）

在本地 Python `http.server` 上、1440px 新 context 实测一次首次加载：

| 项 | 数值 |
|---|---:|
| 资源请求数 | 55 |
| 传输总量 | 约 3.07 MB（未 gzip） |
| WOFF2 字体 | 37 个文件 / 约 1.83 MB |
| `site-data.json` | 约 0.89 MB |
| CSS | 约 177 KB（其中 fonts.css 83 KB） |
| JS | 约 64 KB |
| SVG + 官方 Logo | 约 110 KB |
| DOM 节点（loaded 后） | 约 1,005 |
| 本地 `domContentLoadedEventEnd` | 约 1.12 s |
| 本地 `loadEventEnd` | 约 2.76 s |
| 本地 first-contentful-paint | 约 3.6 s |

注意：

- 这是 Python 单线程 `http.server` + 全新浏览器 context 的数字，不等于生产 CDN 表现；首次加载也受 37 个字体分片影响。
- **首屏性能尚未优化到上线标准。** 若进入 Phase 03，应优先：压缩/合并字体（按页面固定文案做子集）、把档案数据延迟到滚动或打开时再加载、使用 gzip/brotli、把 `site-data.json` 拆成轻量首屏 + 全量 archive、去掉或延迟部分字体权重。
- 在原型报告里我们明确标注了这是未优化基线，而不是“PASS”。

## 5. 无障碍细节

- axe-core 默认规则覆盖：0 violations（4 个状态）。
- 键盘：Tab 可到跳过链接、导航、品牌贴纸、筛选、列表、分页和弹层；`Esc` 关闭移动菜单与 dialog；dialog 关闭后焦点返回触发元素。
- 颜色：对 `--tomato` 的对比度做了调整（从 `#E6412E` 到 `#CC3223`），确保小号纸色文字达到 AA；亮番茄只留给装饰色块。所有文字色维持 ≥4.5:1（小字）或正常大字对比。
- 触控：390px 下，所有可见 `a[href] / button / select / input / summary` 高度 ≥44px（规则加上 Footer 链接、Hero 爆炸贴按钮等）。
- 动态：`prefers-reduced-motion` 下 ticker/mascot 的 `animation-name` 为 `none`，`scroll-behavior: auto`，dialog 仍可打开/关闭。
- `<img alt>`: 食物装饰图为空 alt；品牌/吉祥物有描述；链接有可见文本 + 必要的 sr-only “在新窗口打开”。

## 6. 未验证 / 已知边界

| 项 | 状态 | 说明 |
|---|---|---|
| 人工视觉审美评审 | 待用户看 | 自动截图和几何检查不能判断“够不够潮、够不够好吃” |
| 生产部署 / GitHub Pages | 已进行 | 2026-12-20 新版前端上线，见 §8；不是完整 Phase 04 终验 |
| 采集 / 阈值规则变更 | 未改 | 原型只读快照 |
| `newCount` | 未显示 | 原系统不持久化，导出为 `null`，没有填 0 |
| 价格历史趋势 | 刻意不做 | `price_points` 每商品仅 1 条，不画假历史 |
| 外部来源链接有效 | 只验证 URL/属性 | 没有逐条打开 SMZDM 验证每个链接仍可访问 |
| `file://` 直接打开 | 部分可用 | 数据能读，但 Chrome 对本地字体有 CORS 限制，会退回系统字体；推荐 HTTP |
| 真机触摸 / Safari / Firefox | 未测 | 只在 Chrome 159 headless 做 viewport 模拟与触屏标志 |
| 视觉回归像素 diff | 未做 | 暂时没有基线比较系统；截图已归档 |
| 连续多次数据刷新 | 未完整观察 | 本地原型用静态快照；线上在每次 Actions 扫描后重建，首轮发布已成功（见 §8） |

## 7. 复跑（本地原型）

```powershell
cd "D:\Claude Code project\projects\团购雷达\prototype"
python -m http.server 5217 --bind 127.0.0.1
# 另一个终端
$env:PROTOTYPE_URL = "http://127.0.0.1:5217/"
$env:NODE_PATH = "D:\Claude Code project\projects\项目主站\node_modules"
node tests\verify-prototype.cjs
```

验收脚本对数据计数做了动态计算；重新导出一份 `site-data.json` 后，计数和品牌提醒分布改变时仍可复跑，但截图/`qa-metrics` 需要同步刷新。

## 8. 上线后复核（GitHub Pages）

**部署**

- 提交：`a36588c8dd21e20839175ef5f025f91c3379119b`（`feat: 接入新版前端自动发布`）
- Actions run：<https://github.com/Wat-sons/deal-radar/actions/runs/50606103005>（`push` 触发，`Test site build` 成功）
- 发布分支：`gh-pages` @ `c1c7529d6dd166d8e1846f37695f1b9dfdca5817`（`site update: deal radar frontend`）
- 线上地址：<https://wat-sons.github.io/deal-radar/>
- 复核时间：2026-12-20 17:15–17:17（Asia/Shanghai）；该次 Actions 扫描的 `lastScanAt = 2026-12-20T17:15:25`，发布数据 `generatedAt = 2026-12-20T17:15:25+08:00`

**线上数据（发布当时的真实值）**

| 项 | 值 |
|---|---:|
| 全库商品 | 1,097 |
| 报告口径收录 | 866 |
| 麦当劳 / 肯德基 / 塔斯汀 | 335 / 256 / 275 |
| 24h 提醒 | 5 |

**线上浏览器复核**

- 页面标题变为：`Deal Radar! 团购雷达 · 今天，哪家最划算？`。
- 1440px 视口加载成功：`#heroScopeCount = 866`、`#heroAlertCount = 5`、`#archiveCount = 筛出 866 条 · 第 1 / 109 页`；首张主推卡是当时真实的麦当劳 9.9 元提醒。
- 品牌筛选（麦当劳）：在库数切到 335、档案切到 `筛出 335 条 · 第 1 / 42 页`，`aria-pressed=true`。
- 搜索“帕尼尼”：切到 `筛出 66 条 · 第 1 / 9 页`；点击详情弹层打开，标题匹配；Esc 关闭；axe-core **0 violations**。
- 390px 移动端：`scrollWidth=390`、菜单可开/关并能让焦点回菜单按钮、搜索入口能聚焦、详情弹层宽 354px；无控制台错误、无 failed request、无 4xx/5xx 资源。
- 1440px 正常流程：0 console error、0 failed request、0 个 ≥400 的资源响应。

**复核截图**

- [live-deployed-1440.png](evidence/live-deployed-1440.png)
- [live-deployed-390.png](evidence/live-deployed-390.png)
- [live-deployed-390-dialog.png](evidence/live-deployed-390-dialog.png)

**仍然成立的限制**

- 这次上线后的 live 数据来自 GitHub Actions 的数据库缓存（1,097 / 866），与本目录 15:10 本地快照（1,046 / 784）不同；这是正常的双 DB 状态差，以线上 `lastScanAt` 为准。
- 后续每次扫描仍会更新数据，线上快照可能和本报告数值不同。
- Chrome 下已进一步复核 320–1440px 的 13 个手机/平板视口（见 §9）；Safari、Firefox、真机和正式性能压测仍待 Phase 04。

## 9. 手机 / 平板显示补充复核

2026-12-20 17:45 起，对线上 <https://wat-sons.github.io/deal-radar/> 用 Chrome 159 的设备模拟补查了 13 个视口：

| 设备档 | 视口（宽×高） |
|---|---|
| 手机竖屏 | 320×568、360×740、375×667、390×844、430×932 |
| 手机横屏 | 844×390 |
| 小平板 / 平板竖屏 | 600×960、768×1024、820×1180、900×1200 |
| 平板横屏 / 桌面 | 1024×768、1180×820、1440×1000 |

**结果**

- 13 个视口的 `document.scrollWidth` 全部等于 `innerWidth`，没有页面级横向滚动或内容挤出视口。
- 头部品牌/更新/搜索/菜单等可见兄弟控件之间无重叠；三张 Hero 品牌贴纸彼此不重叠，也不压住爆炸价签；爆炸价签内部文字全部在贴纸范围内。
- 主推卡标题与食物插画无重叠；榜单、档案、提醒的长标题会换行，不撑破卡片。
- 所有视口加载无 console error、无 failed request、无 4xx/5xx；字体与图片正常加载。
- **768 / 820px 平板**：菜单可展开（不产生横向溢出），点击“最近提醒”后菜单关闭、`aria-expanded=false`、目标区顶部距视口 102px；品牌选择器为横向滑动 `scrollWidth=1090 > clientWidth 728/780`，品牌卡 350×330。
- **320px 手机**：搜索“帕尼尼”→ 66 条；打开详情弹层宽度 284px，左右在视口内；`scrollWidth=320`，无溢出，关闭后恢复正常。
- **390px 手机**：菜单、搜索聚焦、详情弹层宽 354px，均通过；无控制台错误。

**截图**

- [tablet-820-check.png](evidence/tablet-820-check.png)
- [tablet-768-check.png](evidence/tablet-768-check.png)
- [mobile-320-check.png](evidence/mobile-320-check.png)
- [mobile-430-check.png](evidence/mobile-430-check.png)
- [mobile-320-dialog-check.png](evidence/mobile-320-dialog-check.png)

**边界**：以上是 Chrome headless 的 viewport + touch 模拟，不是 iPhone / iPad / Android 真机；Safari、Firefox、字体渲染差异和正式性能压测仍未验证。设备模拟下未发现“挤在一起、被裁掉、需要横向拖动整页、按钮被遮住”的显示问题。
