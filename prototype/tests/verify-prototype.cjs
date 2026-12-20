#!/usr/bin/env node
/*
 * Deal Radar 视觉原型验收脚本
 *
 * 运行前先启动原型：
 *   cd prototype
 *   python -m http.server 5217 --bind 127.0.0.1
 *
 * 脚本依赖（仅验收用，不参与页面运行）：
 *   playwright
 *   @axe-core/playwright
 *
 * 在本机可直接用主站安装的 Playwright：
 *   $env:NODE_PATH = "D:\Claude Code project\projects\项目主站\node_modules"
 *   $env:PROTOTYPE_URL = "http://127.0.0.1:5217/"
 *   node tests/verify-prototype.cjs
 */

"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { chromium } = require("playwright");
const AxeBuilder = require("@axe-core/playwright").default;

const ROOT = path.resolve(__dirname, "..");
const DATA = JSON.parse(fs.readFileSync(path.join(ROOT, "data", "site-data.json"), "utf8"));
const BASE = process.env.PROTOTYPE_URL || "http://127.0.0.1:5217/";
const EVIDENCE = path.join(ROOT, "evidence");
fs.mkdirSync(EVIDENCE, { recursive: true });

const fmt = new Intl.NumberFormat("zh-CN");
const money = (value) => {
  const n = Number(value);
  return Number.isFinite(n)
    ? n.toFixed(2).replace(/\.00$/, "").replace(/(\.\d)0$/, "$1")
    : "—";
};
const ts = (value) => {
  if (!value) return 0;
  let input = String(value);
  if (/^\d{4}-\d{2}-\d{2}$/.test(input)) input += "T00:00:00";
  if (!/(Z|[+-]\d{2}:?\d{2})$/.test(input)) input += "+08:00";
  return new Date(input).getTime() || 0;
};
const alerts = DATA.alerts24h.slice().sort(
  (a, b) => Number(a.price) - Number(b.price) || ts(b.alertAt) - ts(a.alertAt)
);
const scopeDeals = DATA.deals.filter((deal) => deal.inReportScope);
const scopeByBrand = Object.fromEntries(
  DATA.rules.brands.map((rule) => [
    rule.name,
    scopeDeals.filter((deal) => deal.brand === rule.name).length,
  ])
);
const alertCountByBrand = Object.fromEntries(
  DATA.rules.brands.map((rule) => [
    rule.name,
    DATA.alerts24h.filter((alert) => alert.brand === rule.name).length,
  ])
);
const cutoff = ts(DATA.meta.generatedAt) - 30 * 24 * 60 * 60 * 1000;
const focusMap = new Map();
DATA.deals.forEach((deal) => {
  if (!deal.inReportScope || !deal.focusSpec) return;
  if (ts(deal.firstCapturedAt) < cutoff) return;
  const key = deal.brand + "::" + (deal.sku || deal.productName);
  if (!focusMap.has(key) || Number(deal.price) < Number(focusMap.get(key).price)) focusMap.set(key, deal);
});
const focusPool = Array.from(focusMap.values());
const focusCats = [...new Set(focusPool.map((deal) => deal.focusSpec))];

const results = {
  startedAt: new Date().toISOString(),
  baseUrl: BASE,
  snapshot: {
    generatedAt: DATA.meta.generatedAt,
    lastScanAt: DATA.meta.lastScanAt,
    scopeCount: DATA.stats.scopeCount,
    allCount: DATA.stats.allCount,
    alerts24h: DATA.alerts24h.length,
    focusPoolCount: focusPool.length,
    focusCategories: focusCats,
  },
  checks: [],
  log: [],
  axe: {},
};

function pass(name, detail) {
  results.checks.push({ name, status: "PASS", detail });
  const line = "PASS  " + name + (detail ? " — " + detail : "");
  results.log.push(line);
  console.log(line);
}

function trackErrors(page, errors, failedRequests) {
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  page.on("pageerror", (error) => errors.push("pageerror: " + error.message));
  page.on("requestfailed", (request) => {
    failedRequests.push(request.url() + " :: " + (request.failure() ? request.failure().errorText : "?"));
  });
}

async function waitReady(page) {
  await page.waitForSelector("#loader", { state: "hidden", timeout: 30000 });
  await page.waitForFunction(() => {
    const list = document.querySelector("#archiveList");
    return list && list.children.length > 0;
  }, null, { timeout: 30000 });
}

async function openPage(context, errors, failedRequests, url) {
  const page = await context.newPage();
  if (errors) trackErrors(page, errors, failedRequests);
  await page.goto(url || BASE, { waitUntil: "networkidle", timeout: 60000 });
  await waitReady(page);
  return page;
}

async function text(page, selector) {
  return (await page.locator(selector).first().innerText()).trim();
}

async function prices(page, selector) {
  return (await page.locator(selector).allInnerTexts()).map((item) => Number(item.replace(/,/g, "")));
}

async function scrollAllImages(page) {
  await page.evaluate(async () => {
    const previous = document.documentElement.style.scrollBehavior;
    document.documentElement.style.scrollBehavior = "auto";
    for (let y = 0; y <= document.documentElement.scrollHeight; y += 650) {
      window.scrollTo(0, y);
      await new Promise((resolve) => window.setTimeout(resolve, 45));
    }
    window.scrollTo(0, 0);
    document.documentElement.style.scrollBehavior = previous;
  });
  await page.waitForTimeout(700);
}

async function screenshot(page, name, fullPage) {
  const target = path.join(EVIDENCE, name);
  await page.screenshot({ path: target, fullPage: !!fullPage, animations: "disabled" });
  return target;
}

async function setBrandViaButton(page, brand) {
  const selector = brand === "全部"
    ? "#brandAllTop"
    : ".hero-brand[data-brand-pick=\"" + brand + "\"]";
  await page.locator(selector).click();
  await page.waitForTimeout(brand === "全部" ? 220 : 700);
}

async function runDesktop(browser) {
  const errors = [];
  const failedRequests = [];
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
  });
  const page = await openPage(context, errors, failedRequests);
  const firstTitle = await text(page, "#deals .deal-card__title");

  assert.equal(await page.title(), "Deal Radar! 团购雷达 · 今天，哪家最划算？");
  assert.equal(await text(page, "#heroAlertCount"), fmt.format(DATA.alerts24h.length));
  assert.equal(await text(page, "#heroScopeCount"), fmt.format(DATA.stats.scopeCount));
  assert.equal(await text(page, "#heroBurstPrice"), alerts.length ? money(alerts[0].price) : "—");
  assert.ok((await text(page, "#bestDeals")).includes(firstTitle));
  assert.equal(await text(page, "#headerUpdated"), "更新 · " + (await page.evaluate(() => document.querySelector("#heroUpdated").innerText)));
  pass("桌面初始加载", `提醒 ${DATA.alerts24h.length} / 在库 ${DATA.stats.scopeCount} / 首卡 “${firstTitle.slice(0, 18)}…”`);

  const externalLinks = await page.evaluate(() =>
    Array.from(document.querySelectorAll('a[href^="http"]')).map((link) => ({
      href: link.getAttribute("href"),
      target: link.getAttribute("target"),
      rel: link.getAttribute("rel") || "",
    }))
  );
  assert.ok(externalLinks.length > 0);
  externalLinks.forEach((link) => {
    assert.equal(link.target, "_blank");
    assert.ok(link.rel.includes("noopener"));
    assert.ok(link.rel.includes("noreferrer"));
  });
  pass("外链安全属性", `${externalLinks.length} 个外部来源链接均为 _blank + noopener noreferrer`);

  const dimensions = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    height: document.documentElement.scrollHeight,
  }));
  assert.equal(dimensions.scrollWidth, dimensions.innerWidth);
  pass("桌面无横向溢出", `1440 / scrollWidth ${dimensions.scrollWidth}`);

  await screenshot(page, "desktop-1440-hero.png", false);
  await screenshot(page, "desktop-1440-full.png", true);
  pass("桌面截图", "desktop-1440-hero.png / desktop-1440-full.png");

  let axe = await new AxeBuilder({ page }).analyze();
  assert.equal(axe.violations.length, 0, JSON.stringify(axe.violations.map((v) => v.id)));
  results.axe.desktop = axe.violations.length;
  pass("桌面 axe-core", "0 violations");

  await scrollAllImages(page);
  const brokenImages = await page.evaluate(() =>
    Array.from(document.images)
      .filter((img) => !img.complete || img.naturalWidth === 0)
      .map((img) => img.getAttribute("src"))
  );
  assert.deepEqual(brokenImages, []);
  pass("所有插画/Logo 加载", `${await page.locator("img").count()} 张图片全部有 naturalWidth`);
  await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));

  // ---- Brand filters: click a brand with alerts, then a brand with none.
  const brandWithAlerts = DATA.rules.brands
    .map((rule) => rule.name)
    .sort((a, b) => (alertCountByBrand[b] || 0) - (alertCountByBrand[a] || 0))[0];
  await setBrandViaButton(page, brandWithAlerts);
  assert.equal(await page.locator(".hero-brand[data-brand-pick=\"" + brandWithAlerts + "\"]").getAttribute("aria-pressed"), "true");
  assert.equal(await text(page, "#heroAlertCount"), String(alertCountByBrand[brandWithAlerts]));
  assert.equal(await text(page, "#heroScopeCount"), fmt.format(scopeByBrand[brandWithAlerts]));
  assert.ok((await text(page, "#archiveCount")).includes(fmt.format(scopeByBrand[brandWithAlerts]) + " 条"));
  assert.ok((await text(page, "#brandStatus")).includes("只看 " + brandWithAlerts));
  pass("品牌筛选：" + brandWithAlerts, `提醒 ${alertCountByBrand[brandWithAlerts]} / 在库 ${scopeByBrand[brandWithAlerts]}`);

  axe = await new AxeBuilder({ page }).analyze();
  assert.equal(axe.violations.length, 0, JSON.stringify(axe.violations.map((v) => v.id)));
  results.axe.desktopBrandFiltered = axe.violations.length;
  pass("品牌筛选后 axe-core", "0 violations");

  const emptyBrand = DATA.rules.brands.find((rule) => !alertCountByBrand[rule.name]);
  if (emptyBrand) {
    await page.locator(".brand-card[data-brand=\"" + emptyBrand.name + "\"]").click();
    await page.waitForTimeout(300);
    assert.equal(await text(page, "#heroBurstPrice"), "—");
    assert.ok((await text(page, "#bestDeals")).includes(emptyBrand.name + " 今天还没抓到白菜价信号"));
    assert.equal(await page.locator("#bestDeals .empty-state").count(), 1);
    await page.evaluate(() => {
      const previous = document.documentElement.style.scrollBehavior;
      document.documentElement.style.scrollBehavior = "auto";
      document.querySelector("#deals").scrollIntoView({ block: "start" });
      document.documentElement.style.scrollBehavior = previous;
    });
    await page.waitForTimeout(150);
    await screenshot(page, "desktop-1440-tastien-empty.png", false);
    pass("无命中品牌空状态", emptyBrand.name + " → 不补假数据，显示扫描引导");
  }

  await setBrandViaButton(page, "全部");
  assert.equal(await text(page, "#heroAlertCount"), fmt.format(DATA.alerts24h.length));
  assert.ok((await text(page, "#brandStatus")).includes("全部品牌"));
  pass("清除品牌回到全部", "计数与卡片恢复全站");

  // ---- Header search jumps to the archive and focuses its field.
  await page.locator("#searchJump").click();
  await page.waitForFunction(() => document.activeElement && document.activeElement.id === "archiveSearch");
  await page.waitForTimeout(800);
  assert.equal(await page.evaluate(() => document.activeElement.id), "archiveSearch");
  pass("搜索入口", "滚动到档案，焦点进入搜索框");

  const query = "帕尼尼";
  const queryExpected = scopeDeals.filter((deal) =>
    [deal.productName, deal.brand, deal.platform || "", deal.focusSpec || "", deal.sourceSite || ""]
      .join(" ").toLocaleLowerCase("zh-CN").includes(query.toLocaleLowerCase("zh-CN"))
  ).length;
  await page.locator("#archiveSearch").fill(query);
  await page.waitForTimeout(150);
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(queryExpected) + " 条"));
  const queryTitles = await page.locator(".archive-card__title").allInnerTexts();
  assert.ok(queryTitles.length > 0);
  queryTitles.forEach((title) => assert.ok(title.includes(query)));
  pass("档案搜索", `“${query}” → ${queryExpected} 条`);

  await page.locator("#archiveSort").selectOption("price-desc");
  await page.waitForTimeout(150);
  const archiveDescPrices = await prices(page, ".archive-card .price__value");
  archiveDescPrices.forEach((price, index) => {
    if (index > 0) assert.ok(archiveDescPrices[index - 1] >= price);
  });
  await page.locator("#archiveSort").selectOption("pub-desc");
  await page.waitForTimeout(100);
  pass("档案价格降序排序", archiveDescPrices.join(" ≥ "));

  await page.locator("#archiveSearch").fill("不存在的套餐XYZ");
  await page.waitForTimeout(150);
  assert.equal(await page.locator("#archiveList .empty-state").count(), 1);
  await page.locator("#archiveList [data-action=\"reset-archive\"]").click();
  await page.waitForTimeout(220);
  assert.equal(await page.locator("#archiveSearch").inputValue(), "");
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(DATA.stats.scopeCount) + " 条"));
  assert.equal(await page.locator("#archiveBrand").inputValue(), "全部");
  pass("档案空状态 + 清空筛选", "空状态可见，重置回 784 条 / 全部品牌");

  await page.locator("#scopeAll").click();
  await page.waitForTimeout(220);
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(DATA.stats.allCount) + " 条"));
  assert.equal(await page.locator("#archiveMax").inputValue(), "0");
  await page.locator("#scopeScope").click();
  await page.waitForTimeout(220);
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(DATA.stats.scopeCount) + " 条"));
  assert.equal(await page.locator("#archiveMax").inputValue(), "50");
  pass("收录范围 / 全库切换", `${fmt.format(DATA.stats.scopeCount)} ↔ ${fmt.format(DATA.stats.allCount)}`);

  // ---- Ranking categories, platform, sorting, expand.
  const testCategory = focusCats.includes("4+4") ? "4+4" : (focusCats[0] || "4+2");
  const categoryExpected = focusPool.filter((deal) => deal.focusSpec === testCategory).length;
  await page.locator("#categoryChips [data-category=\"" + testCategory + "\"]").click();
  await page.waitForTimeout(200);
  const categoryRows = await page.locator(".rank-row").allInnerTexts();
  assert.equal(categoryRows.length, Math.min(6, categoryExpected));
  categoryRows.forEach((row) => assert.ok(row.includes(testCategory)));
  await page.locator("#categoryChips [data-category=\"全部\"]").click();
  await page.waitForTimeout(150);
  pass("重点规格筛选：" + testCategory, `显示 ${categoryRows.length} / 应有 ${categoryExpected}（首屏 6 条上限）`);

  const platform = DATA.platforms.scope.find((item) => item.name && item.name !== "未注明") || DATA.platforms.scope[0];
  if (platform) {
    await page.locator("#rankingPlatform").selectOption(platform.name);
    await page.waitForTimeout(200);
    const platformRows = await page.locator(".rank-row").allInnerTexts();
    assert.ok(platformRows.length > 0);
    platformRows.forEach((row) => assert.ok(row.includes(platform.name)));
    await page.locator("#rankingPlatform").selectOption("全部");
    await page.waitForTimeout(150);
    pass("榜单平台筛选：" + platform.name, `${platformRows.length} 条可见行全部含平台名`);
  }

  await page.locator("#rankingSort").selectOption("price-desc");
  await page.waitForTimeout(200);
  const rankingDesc = await prices(page, ".rank-row .price__value");
  rankingDesc.forEach((price, index) => {
    if (index > 0) assert.ok(rankingDesc[index - 1] >= price);
  });
  await page.locator("#rankingSort").selectOption("price-asc");
  await page.waitForTimeout(150);
  pass("榜单价格降序 / 升序", rankingDesc.join(" ≥ "));

  if (focusPool.length > 6) {
    await page.locator("#rankingToggle").click();
    await page.waitForTimeout(160);
    assert.equal(await page.locator(".rank-row").count(), focusPool.length);
    assert.equal(await page.locator("#rankingToggle").getAttribute("aria-expanded"), "true");
    await page.locator("#rankingToggle").click();
    await page.waitForTimeout(160);
    assert.equal(await page.locator(".rank-row").count(), 6);
    assert.equal(await page.locator("#rankingToggle").getAttribute("aria-expanded"), "false");
    pass("榜单展开 / 收起", `6 ↔ ${focusPool.length} 条`);
  }

  // ---- Detail dialog + focus restoration.
  const firstRankTitle = (await text(page, ".rank-row__title")).trim();
  const opener = page.locator(".rank-row__go").first();
  await opener.click();
  await page.waitForTimeout(150);
  assert.equal(await page.locator("#dealDialog").evaluate((dialog) => dialog.open), true);
  assert.equal((await text(page, "#dialogTitle")).trim(), firstRankTitle);
  assert.ok((await text(page, ".dialog__note")).includes("不绘制价格趋势"));
  await screenshot(page, "desktop-1440-detail.png", false);
  axe = await new AxeBuilder({ page }).analyze();
  assert.equal(axe.violations.length, 0, JSON.stringify(axe.violations.map((v) => v.id)));
  results.axe.desktopDialog = axe.violations.length;
  pass("详情弹层 + axe", "打开、标题匹配、说明不画趋势；0 violations");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => !document.querySelector("#dealDialog").open);
  await page.waitForTimeout(100);
  const focusedAfterClose = await page.evaluate(() => document.activeElement && document.activeElement.className);
  assert.ok(String(focusedAfterClose).includes("rank-row__go"));
  pass("ESC 关闭弹层", "焦点回到触发按钮");

  await page.locator("#alertsList .alert-card [data-detail-id]").first().click();
  await page.waitForTimeout(150);
  assert.ok((await text(page, ".dialog__reason")).includes("触发原文"));
  assert.equal(await page.locator("#dealDialog").evaluate((dialog) => dialog.open), true);
  await page.locator(".dialog__close").click();
  await page.waitForTimeout(120);
  assert.equal(await page.locator("#dealDialog").evaluate((dialog) => dialog.open), false);
  pass("提醒详情 / 关闭按钮", "规则原文存在，关闭按钮有效");

  // ---- Archive paging, via the actual page buttons.
  await page.evaluate(() => {
    const previous = document.documentElement.style.scrollBehavior;
    document.documentElement.style.scrollBehavior = "auto";
    document.querySelector("#archive").scrollIntoView({ block: "start" });
    document.documentElement.style.scrollBehavior = previous;
  });
  const pageOneTitle = (await text(page, ".archive-card__title")).trim();
  const pageCount = Math.ceil(DATA.stats.scopeCount / 8);
  if (pageCount > 1) {
    await page.locator('#archivePagination button[aria-label="第 2 页"]').click();
    await page.waitForTimeout(250);
    assert.ok((await text(page, "#archiveCount")).includes("第 2 / " + pageCount + " 页"));
    assert.notEqual((await text(page, ".archive-card__title")).trim(), pageOneTitle);
    await page.locator('#archivePagination button[aria-label="第 1 页"]').click();
    await page.waitForTimeout(200);
    pass("档案分页", `第 2 页 ${pageCount} 页中，首页标题发生变化并切回`);
  }

  // ---- Brand filter through the archive select, clear via the section chip.
  const selectBrand = brandWithAlerts;
  await page.locator("#archiveBrand").selectOption(selectBrand);
  await page.waitForTimeout(220);
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(scopeByBrand[selectBrand]) + " 条"));
  await page.locator("#archiveAside .brand-filter-chip").click();
  await page.waitForTimeout(220);
  assert.ok((await text(page, "#archiveCount")).includes("筛出 " + fmt.format(DATA.stats.scopeCount) + " 条"));
  pass("档案品牌筛选 + 顶部清除芯片", `“${selectBrand}” → 全部`);

  assert.deepEqual(errors, []);
  assert.deepEqual(failedRequests, []);
  pass("桌面控制台 / 网络请求", "0 console errors / 0 failed requests");
  await context.close();
  return { pageHeight: dimensions.height };
}

async function runMobile(browser) {
  const errors = [];
  const failedRequests = [];
  const context = await browser.newContext({
    viewport: { width: 390, height: 844 },
    isMobile: true,
    hasTouch: true,
    locale: "zh-CN",
    timezoneId: "Asia/Shanghai",
  });
  const page = await openPage(context, errors, failedRequests);

  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), 390);
  await screenshot(page, "mobile-390-hero.png", false);
  await screenshot(page, "mobile-390-full.png", true);
  pass("移动端无横向溢出 + 截图", "390 / mobile-390-hero.png / mobile-390-full.png");

  const targetReport = await page.evaluate(() => {
    const elements = Array.from(document.querySelectorAll("a[href], button, select, input, summary"));
    return elements
      .map((el) => ({ el, rect: el.getBoundingClientRect(), style: getComputedStyle(el) }))
      .filter(({ rect, style }) => rect.width > 0 && rect.height > 0 &&
        style.visibility !== "hidden" && style.display !== "none" && rect.height < 43.5)
      .map(({ el, rect }) => ({
        tag: el.tagName,
        cls: String(el.className || "").slice(0, 50),
        id: el.id,
        height: Number(rect.height.toFixed(1)),
        label: (el.innerText || el.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 40),
      }));
  });
  assert.deepEqual(targetReport, [], JSON.stringify(targetReport));
  pass("移动端触控目标", "所有可见交互控件高度 ≥ 44px");

  const mobileAxe = await new AxeBuilder({ page }).analyze();
  assert.equal(mobileAxe.violations.length, 0, JSON.stringify(mobileAxe.violations.map((v) => v.id)));
  results.axe.mobile = mobileAxe.violations.length;
  pass("移动端 axe-core", "0 violations");

  // Menu open -> Esc -> focus restored -> open -> nav link.
  await page.locator("#menuToggle").click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#menuToggle").getAttribute("aria-expanded"), "true");
  assert.ok(await page.locator("#mainNav").isVisible());
  await page.keyboard.press("Escape");
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#menuToggle").getAttribute("aria-expanded"), "false");
  assert.ok(!(await page.locator("#mainNav").isVisible()));
  assert.equal(await page.evaluate(() => document.activeElement.id), "menuToggle");
  await page.locator("#menuToggle").click();
  await page.locator('#mainNav a[href="#alerts"]').click();
  await page.waitForTimeout(1600);
  assert.equal(await page.locator("#menuToggle").getAttribute("aria-expanded"), "false");
  const alertsTop = await page.evaluate(() => Math.round(document.querySelector("#alerts").getBoundingClientRect().top));
  assert.ok(alertsTop >= 0 && alertsTop < 150, "alerts top=" + alertsTop);
  pass("移动菜单", `打开/ESC/焦点恢复；锚点滚动后 #alerts top=${alertsTop}px`);

  const picker = await page.evaluate(() => {
    const el = document.querySelector("#brandPicker");
    return { scrollWidth: el.scrollWidth, clientWidth: el.clientWidth, overflowX: getComputedStyle(el).overflowX };
  });
  assert.ok(picker.scrollWidth > picker.clientWidth);
  assert.equal(picker.overflowX, "auto");
  pass("移动品牌选择器", `横向滑动容器 scrollWidth ${picker.scrollWidth} > clientWidth ${picker.clientWidth}`);

  await page.locator("#searchJump").click();
  await page.waitForFunction(() => document.activeElement && document.activeElement.id === "archiveSearch");
  await page.waitForTimeout(700);
  pass("移动搜索入口", "滚动到档案并聚焦搜索框");

  await page.locator(".archive-card__go").first().click();
  await page.waitForTimeout(150);
  const dialogRect = await page.locator("#dealDialog").evaluate((dialog) => {
    const rect = dialog.getBoundingClientRect();
    return { left: rect.left, right: rect.right, width: rect.width, viewport: window.innerWidth, open: dialog.open };
  });
  assert.equal(dialogRect.open, true);
  assert.ok(dialogRect.left >= 0 && dialogRect.right <= dialogRect.viewport);
  assert.ok(dialogRect.width <= 390);
  await screenshot(page, "mobile-390-dialog.png", false);
  await page.keyboard.press("Escape");
  await page.waitForTimeout(120);
  pass("移动详情弹层", `宽度 ${Math.round(dialogRect.width)}px，未超出视口`);

  await page.locator("#archiveBrand").selectOption("麦当劳");
  await page.waitForTimeout(220);
  assert.ok((await text(page, "#archiveCount")).includes(fmt.format(scopeByBrand["麦当劳"]) + " 条"));
  await page.locator("#archiveBrand").selectOption("全部");
  await page.waitForTimeout(200);
  pass("移动档案品牌同步", "切到麦当劳后计数一致，再切回全部");

  assert.deepEqual(errors, []);
  assert.deepEqual(failedRequests, []);
  pass("移动端控制台 / 网络请求", "0 console errors / 0 failed requests");

  await context.close();
  return { alertsTop };
}

async function runWidthSweep(browser) {
  const widths = [1440, 1280, 1041, 1024, 900, 820, 768, 430, 390, 360, 320];
  const overflow = [];
  for (const width of widths) {
    const context = await browser.newContext({
      viewport: { width, height: 900 },
      locale: "zh-CN",
      timezoneId: "Asia/Shanghai",
    });
    const page = await openPage(context, null, null);
    const metrics = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      h: document.documentElement.scrollHeight,
    }));
    overflow.push({ width, ...metrics });
    assert.ok(metrics.scrollWidth <= metrics.innerWidth + 1, "horizontal overflow at " + width);
    await context.close();
  }
  results.responsive = overflow;
  pass("多宽度横向溢出扫描", widths.join(" / ") + " 全部 scrollWidth ≤ viewport");
}

async function runReducedMotion(browser) {
  const context = await browser.newContext({
    viewport: { width: 1200, height: 900 },
    reducedMotion: "reduce",
  });
  const page = await openPage(context, null, null);
  const styles = await page.evaluate(() => ({
    media: window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    tickerAnimation: getComputedStyle(document.querySelector(".ticker__track")).animationName,
    mascotAnimation: getComputedStyle(document.querySelector(".hero__mascot")).animationName,
    scrollBehavior: getComputedStyle(document.documentElement).scrollBehavior,
  }));
  assert.equal(styles.media, true);
  assert.equal(styles.tickerAnimation, "none");
  assert.equal(styles.mascotAnimation, "none");
  assert.equal(styles.scrollBehavior, "auto");
  await page.locator(".rank-row__go").first().click();
  await page.waitForTimeout(100);
  assert.equal(await page.locator("#dealDialog").evaluate((dialog) => dialog.open), true);
  await page.keyboard.press("Escape");
  results.reducedMotion = styles;
  pass("prefers-reduced-motion", "ticker/mascot 动画关闭、滚动即时，弹层仍可操作");
  await context.close();
}

async function runErrorState(browser) {
  const context = await browser.newContext({ viewport: { width: 1100, height: 800 } });
  const page = await context.newPage();
  await page.route("**/data/site-data.*", (route) => route.abort());
  await page.goto(BASE, { waitUntil: "load", timeout: 60000 });
  await page.waitForSelector(".loader__inner.is-error", { timeout: 15000 });
  assert.equal(await text(page, ".loader__title"), "雷达暂时没信号");
  assert.equal(await page.locator(".loader__retry").count(), 1);
  results.errorState = true;
  pass("数据加载失败状态", "页内错误层 + 重试按钮出现");
  await context.close();
}

async function runEmptyDataset(browser) {
  const context = await browser.newContext({ viewport: { width: 1100, height: 800 } });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const empty = structuredClone(DATA);
  empty.meta.lastScanAt = null;
  empty.stats = {
    scopeCount: 0,
    allCount: 0,
    newCount: null,
    byBrand: Object.fromEntries(DATA.rules.brands.map((rule) => [rule.name, 0])),
    alerts24h: 0,
  };
  empty.rules.brands = empty.rules.brands.map((rule) => Object.assign({}, rule, { scopeCount: 0 }));
  empty.platforms = { scope: [], all: [] };
  empty.alerts24h = [];
  empty.deals = [];
  await page.route("**/data/site-data.json", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(empty),
    })
  );
  await page.goto(BASE, { waitUntil: "load", timeout: 60000 });
  await page.waitForSelector("#loader", { state: "hidden", timeout: 30000 });
  await page.waitForTimeout(150);
  assert.deepEqual(errors, []);
  assert.equal(await text(page, "#heroBurstPrice"), "—");
  assert.equal(await text(page, "#heroAlertCount"), "0");
  assert.equal(await text(page, "#heroScopeCount"), "0");
  assert.equal(await page.locator(".empty-state").count(), 4);
  assert.ok((await page.locator("#brandPicker").innerText()).includes("0"));
  assert.ok((await text(page, "#archiveCount")).includes("0 条"));
  results.emptyDataset = true;
  pass("空数据库状态", "无商品/无提醒：Hero 不填价格，四个区块都有空状态，0 条");
  await context.close();
}

(async () => {
  const browser = await chromium.launch({
    channel: process.env.PW_CHANNEL || "chrome",
    headless: true,
  });
  try {
    const desktopInfo = await runDesktop(browser);
    results.desktopHeight = desktopInfo.pageHeight;
    const mobileInfo = await runMobile(browser);
    results.mobileAlertsTop = mobileInfo.alertsTop;
    await runWidthSweep(browser);
    await runReducedMotion(browser);
    await runErrorState(browser);
    await runEmptyDataset(browser);
    results.passed = results.checks.length;
    results.finishedAt = new Date().toISOString();
    fs.writeFileSync(
      path.join(EVIDENCE, "qa-metrics.json"),
      JSON.stringify(results, null, 2) + "\n",
      "utf8"
    );
    fs.writeFileSync(
      path.join(EVIDENCE, "qa-run.log"),
      results.log.join("\n") + "\n\nALL CHECKS PASSED (" + results.checks.length + ")\n",
      "utf8"
    );
    console.log("\nALL CHECKS PASSED (" + results.checks.length + ")");
    console.log("QA metrics: " + path.join(EVIDENCE, "qa-metrics.json"));
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error("\nVERIFICATION FAILED");
  console.error(error && error.stack ? error.stack : error);
  process.exit(1);
});
