/* global window, document */
(function () {
  "use strict";

  const U = window.DR;
  if (!U) {
    console.error("DEAL RADAR: utils.js 未加载。");
    return;
  }

  const esc = U.escapeHtml;
  const $ = function (selector, root) {
    return (root || document).querySelector(selector);
  };
  const $$ = function (selector, root) {
    return Array.prototype.slice.call((root || document).querySelectorAll(selector));
  };

  const PAGE_SIZE = 8;
  const RANKING_PREVIEW = 6;
  const ALL = "全部";
  const UNKNOWN_PLATFORM = "未注明";

  const BRAND_META = {
    "麦当劳": {
      logo: "assets/logos/mcdonalds-official.jpg",
      width: 320,
      height: 320,
      square: true,
      role: "金色价格侦察员",
      index: "BRAND 01",
    },
    "肯德基": {
      logo: "assets/logos/kfc-official.png",
      width: 179,
      height: 67,
      square: false,
      role: "炸鸡情报员",
      index: "BRAND 02",
    },
    "塔斯汀": {
      logo: "assets/logos/tastien-official-logo.png",
      width: 801,
      height: 801,
      square: true,
      role: "中式汉堡探险家",
      index: "BRAND 03",
    },
  };

  const TRIGGER_STICKER = {
    floor: "sticker--red",
    sku_low: "sticker--green",
    discount: "sticker--yellow",
    custom: "sticker--ink",
    focus: "sticker--ink",
    portion_low: "sticker--green",
    unknown: "sticker--ink",
  };

  const SORT_LABELS = {
    "price-asc": "价格从低到高",
    "price-desc": "价格从高到低",
    "pub-desc": "最新发布",
    "seen-desc": "最新采集",
  };

  const FOOD_MAP = {
    burger: "assets/food-burger.svg",
    fries: "assets/food-fries.svg",
    chicken: "assets/food-chicken.svg",
    wrap: "assets/food-wrap.svg",
    tart: "assets/food-tart.svg",
    cup: "assets/food-cup.svg",
    coupon: "assets/food-coupon.svg",
  };

  const STATE = {
    brand: ALL,
    category: ALL,
    rankingPlatform: ALL,
    rankingSort: "price-asc",
    rankingExpanded: false,
    archive: {
      query: "",
      platform: ALL,
      maxPrice: 50,
      sort: "pub-desc",
      scope: "scope",
      page: 1,
    },
  };

  let DATA = null;
  let DEAL_INDEX = new Map();
  let lastHeroBest = null;
  let lastDialogOpener = null;
  let toastTimer = 0;

  function brandMeta(brand) {
    return BRAND_META[brand] || {
      logo: "",
      width: 1,
      height: 1,
      square: true,
      role: "价格线索",
      index: "BRAND",
    };
  }

  function ruleFor(brand) {
    if (!DATA || !DATA.rules) return null;
    return DATA.rules.brands.find(function (rule) {
      return rule.name === brand;
    }) || null;
  }

  function brandLogoImg(brand, className, altText) {
    const meta = brandMeta(brand);
    if (!meta.logo) return "";
    return (
      '<img class="' + esc(className || "") + '" src="' + esc(meta.logo) +
      '" width="' + meta.width + '" height="' + meta.height +
      '" alt="' + esc(altText || "") +
      '" loading="lazy" decoding="async">'
    );
  }

  function brandTag(brand) {
    const meta = brandMeta(brand);
    return (
      '<span class="brand-tag">' +
      brandLogoImg(brand, "brand-tag__logo" + (meta.square ? " brand-tag__logo--square" : ""), "") +
      "<span>" + esc(brand) + "</span></span>"
    );
  }

  function brandInline(brand) {
    const meta = brandMeta(brand);
    return (
      '<span class="brand-inline">' +
      brandLogoImg(brand, meta.square ? "brand-inline__square" : "", "") +
      "<span>" + esc(brand) + "</span></span>"
    );
  }

  function foodFor(title) {
    const text = String(title || "");
    if (/优惠券|代金券|兑换券|券/.test(text)) return FOOD_MAP.coupon;
    if (/薯条|薯霸|薯饼|脆薯/.test(text)) return FOOD_MAP.fries;
    if (/蛋挞|葡挞/.test(text)) return FOOD_MAP.tart;
    if (/卷|帕尼尼|卷饼/.test(text)) return FOOD_MAP.wrap;
    if (/咖啡|饮品|饮料|可乐|奶茶|气泡|酸梅汤|拿铁/.test(text)) return FOOD_MAP.cup;
    if (/汉堡|堡/.test(text)) return FOOD_MAP.burger;
    if (/鸡|翅|炸|桶/.test(text)) return FOOD_MAP.chicken;
    return FOOD_MAP.coupon;
  }

  function triggerStickerClass(code) {
    return TRIGGER_STICKER[code] || "sticker--ink";
  }

  function priceMarkup(price, originalPrice, extraClass, label) {
    const n = Number(price);
    if (!Number.isFinite(n)) return "";
    const orig = originalPrice == null ? null : Number(originalPrice);
    const showOriginal = orig != null && Number.isFinite(orig) && orig > n;
    const ariaLabel = (label || "来源爆料价") + " " + U.money(n) + " 元" +
      (showOriginal ? "，原价 " + U.money(orig) + " 元" : "");
    return (
      '<div class="price ' + (extraClass || "") + '" role="group" aria-label="' + esc(ariaLabel) + '">' +
      '<span class="price__label">' + esc(label || "来源爆料价") + "</span>" +
      '<span class="price__currency" aria-hidden="true">¥</span>' +
      '<strong class="price__value">' + esc(U.money(n)) + "</strong>" +
      (showOriginal
        ? '<span class="price__original" aria-hidden="true">原 ¥' + esc(U.money(orig)) + "</span>"
        : "") +
      "</div>"
    );
  }

  function detailAttrs(dealId, alertId) {
    return 'data-detail-id="' + esc(dealId) + '"' +
      (alertId ? ' data-alert-id="' + esc(alertId) + '"' : "");
  }

  function sourceLink(url, label, className) {
    const href = U.safeUrl(url);
    if (!href) return '<span class="source-missing">来源链接缺失</span>';
    return (
      '<a class="' + esc(className || "text-link") + '" href="' + esc(href) +
      '" target="_blank" rel="noopener noreferrer">' + esc(label || "来源页") +
      ' <span aria-hidden="true">↗</span><span class="sr-only">（在新窗口打开）</span></a>'
    );
  }

  function emptyState(title, body, actionsHtml) {
    return (
      '<div class="empty-state">' +
      '<img class="empty-state__art" src="assets/mascot-scan.svg" width="600" height="680" alt="" loading="lazy">' +
      "<h3>" + esc(title) + "</h3>" +
      "<p>" + esc(body) + "</p>" +
      (actionsHtml ? '<div class="empty-state__actions">' + actionsHtml + "</div>" : "") +
      "</div>"
    );
  }

  function sectionAside(el, countText) {
    if (!el) return;
    const chip = STATE.brand !== ALL
      ? '<button type="button" class="brand-filter-chip" data-brand-pick="全部">仅看 ' +
        esc(STATE.brand) + ' <span aria-hidden="true">×</span></button>'
      : "";
    el.innerHTML =
      '<div class="section-head__note"><span class="section-head__count">' +
      esc(countText) + "</span>" + chip + "</div>";
  }

  function getFilteredAlerts() {
    if (!DATA) return [];
    return DATA.alerts24h.filter(function (alert) {
      return STATE.brand === ALL || alert.brand === STATE.brand;
    });
  }

  function getScopedDeals(deals) {
    return (deals || DATA.deals).filter(function (deal) {
      return deal.inReportScope && (STATE.brand === ALL || deal.brand === STATE.brand);
    });
  }

  function getPicks(alerts) {
    return alerts.slice().sort(function (a, b) {
      const diff = Number(a.price) - Number(b.price);
      if (diff !== 0) return diff;
      return U.timeValue(b.alertAt) - U.timeValue(a.alertAt);
    }).slice(0, 3);
  }

  function sortDeals(list, sort) {
    const arr = list.slice();
    const timestamp = function (value) {
      return U.timeValue(value);
    };
    if (sort === "price-asc") {
      return arr.sort(function (a, b) {
        return Number(a.price) - Number(b.price) ||
          timestamp(b.publishedAt || b.firstCapturedAt) - timestamp(a.publishedAt || a.firstCapturedAt);
      });
    }
    if (sort === "price-desc") {
      return arr.sort(function (a, b) {
        return Number(b.price) - Number(a.price) ||
          timestamp(b.publishedAt || b.firstCapturedAt) - timestamp(a.publishedAt || a.firstCapturedAt);
      });
    }
    if (sort === "seen-desc") {
      return arr.sort(function (a, b) {
        return timestamp(b.firstCapturedAt) - timestamp(a.firstCapturedAt) ||
          Number(a.price) - Number(b.price);
      });
    }
    return arr.sort(function (a, b) {
      return timestamp(b.publishedAt || b.firstCapturedAt) - timestamp(a.publishedAt || a.firstCapturedAt) ||
        Number(a.price) - Number(b.price);
    });
  }

  function getFocusPool() {
    const cutoff = U.timeValue(DATA.meta.generatedAt) - 30 * 24 * 60 * 60 * 1000;
    const map = new Map();
    DATA.deals.forEach(function (deal) {
      if (!deal.inReportScope || !deal.focusSpec) return;
      if (cutoff && U.timeValue(deal.firstCapturedAt) < cutoff) return;
      const key = deal.brand + "::" + (deal.sku || deal.productName);
      const current = map.get(key);
      if (!current || Number(deal.price) < Number(current.price)) map.set(key, deal);
    });
    return Array.from(map.values());
  }

  function alphabeticalCategories(pool) {
    const order = ["4+2", "3+2", "4+4", "2+4"];
    const present = Array.from(new Set(pool.map(function (deal) {
      return deal.focusSpec;
    }).filter(Boolean)));
    return [
      ALL,
      ...order.filter(function (item) { return present.indexOf(item) !== -1; }),
      ...present.filter(function (item) { return order.indexOf(item) === -1; }).sort(),
    ];
  }

  function categoryLabel(category) {
    return category === ALL ? "全部规格" : category;
  }

  function buildCategoryChips() {
    const container = $("#categoryChips");
    if (!container) return;
    const categories = alphabeticalCategories(getFocusPool());
    if (categories.indexOf(STATE.category) === -1) STATE.category = ALL;
    container.innerHTML = categories.map(function (category) {
      return (
        '<button type="button" class="filter-chip" data-category="' + esc(category) +
        '" aria-pressed="' + (category === STATE.category ? "true" : "false") + '">' +
        esc(categoryLabel(category)) + "</button>"
      );
    }).join("");
  }

  function updateCategoryChips(counts) {
    $$("#categoryChips [data-category]").forEach(function (button) {
      const category = button.dataset.category;
      const count = Number(counts && counts[category]) || 0;
      const label = categoryLabel(category);
      button.innerHTML = "<span>" + esc(label) + '</span><span class="chip-count">' +
        esc(U.formatNumber(count)) + "</span>";
      button.setAttribute("aria-pressed", category === STATE.category ? "true" : "false");
    });
  }

  /* ------------------------------------------------------------------------
     Hero
     ------------------------------------------------------------------------ */

  function renderHero() {
    const alerts = getFilteredAlerts();
    const best = getPicks(alerts)[0] || null;
    const scoped = getScopedDeals();
    const brandText = STATE.brand === ALL ? "全部品牌" : STATE.brand;
    const burst = $("#heroBurst");
    const burstBtn = $("#heroBurstBtn");
    const yen = $(".hero__yen", burst);
    const mascot = $("#heroMascot");
    const scanText = $("#heroScanningText");

    $("#heroAlertCount").textContent = U.formatNumber(alerts.length);
    $("#heroScopeCount").textContent = U.formatNumber(scoped.length);

    if (best) {
      $("#heroBurstPrice").textContent = U.money(best.price);
      $("#heroBurstBrand").textContent = best.brand + " · " + best.triggerLabel;
      $("#heroBurstBrand").title = best.productName;
      $("#heroBurstKicker").textContent = "TODAY'S BEST";
      yen.hidden = false;
      burstBtn.hidden = false;
      burstBtn.dataset.detailId = best.dealId;
      burstBtn.dataset.alertId = best.id;
      if (mascot.getAttribute("src") !== "assets/mascot-excited.svg") {
        mascot.src = "assets/mascot-excited.svg";
      }
      mascot.alt = "原创吉祥物小雷达员举着放大镜庆祝发现好价";
      scanText.textContent = STATE.brand === ALL
        ? "小雷达员抓到 " + alerts.length + " 条好价信号"
        : "小雷达员在 " + brandText + " 抓到 " + alerts.length + " 条信号";
      const bestKey = best.id + "|" + best.alertAt;
      if (lastHeroBest !== null && lastHeroBest !== bestKey && !U.prefersReducedMotion()) {
        burst.classList.remove("is-popping");
        void burst.offsetWidth;
        burst.classList.add("is-popping");
      } else if (lastHeroBest === null && !U.prefersReducedMotion()) {
        burst.classList.remove("is-popping");
        void burst.offsetWidth;
        burst.classList.add("is-popping");
      }
      lastHeroBest = bestKey;
    } else {
      $("#heroBurstPrice").textContent = "—";
      $("#heroBurstBrand").textContent = STATE.brand === ALL
        ? "等下一份信号"
        : STATE.brand + " · 信号待续";
      $("#heroBurstKicker").textContent = "SCANNING…";
      yen.hidden = true;
      burstBtn.hidden = true;
      delete burstBtn.dataset.detailId;
      delete burstBtn.dataset.alertId;
      if (mascot.getAttribute("src") !== "assets/mascot-scan.svg") {
        mascot.src = "assets/mascot-scan.svg";
      }
      mascot.alt = "原创吉祥物小雷达员正在认真扫描价格信号";
      scanText.textContent = STATE.brand === ALL
        ? "小雷达员正在扫描 3 家品牌"
        : "小雷达员还在盯 " + brandText + " 的价";
      lastHeroBest = "none";
    }
  }

  /* ------------------------------------------------------------------------
     01 / Today's deals
     ------------------------------------------------------------------------ */

  function renderDeals() {
    const alerts = getFilteredAlerts();
    const aside = $("#dealsAside");
    const container = $("#bestDeals");
    sectionAside(aside, "最近 24 小时 · " + alerts.length + " 份");

    if (!alerts.length) {
      const actions =
        '<button type="button" class="btn btn--small btn--primary" data-goto="archive">看全部套餐 <span aria-hidden="true">↓</span></button>' +
        (STATE.brand !== ALL
          ? '<button type="button" class="text-link text-link--dark" data-action="clear-brand">看全部品牌提醒</button>'
          : "");
      container.innerHTML = emptyState(
        STATE.brand === ALL ? "今天还没有白菜价信号" : STATE.brand + " 今天还没抓到白菜价信号",
        STATE.brand === ALL
          ? "最近 24 小时没有提醒记录。可以切到别的品牌，或者去档案里翻翻在库套餐。"
          : "最近 24 小时没有这家品牌的提醒记录。仍有 " +
            U.formatNumber(getScopedDeals().length) +
            " 份套餐可以慢慢筛，也可以切回全部品牌看看。",
        actions
      );
      return;
    }

    const picks = getPicks(alerts);
    const feature = picks[0];
    const rest = picks.slice(1);
    const tip = picks.length < 3
      ? '<aside class="side-tip">' +
          '<p class="side-tip__eyebrow">NEXT SIGNAL / 顺手一翻</p>' +
          '<h3 class="side-tip__title">白菜价不多？<br>去榜单接着翻。</h3>' +
          '<p class="side-tip__copy">当前范围还有 <strong>' +
          esc(U.formatNumber(getScopedDeals().length)) +
          "</strong> 份在库套餐，可按品牌、平台和价格慢慢筛。</p>" +
          '<a class="btn btn--small btn--primary side-tip__btn" href="#ranking">重点套餐榜 <span aria-hidden="true">↓</span></a>' +
          '<img class="side-tip__mascot" src="assets/mascot-idle.svg" width="600" height="680" alt="" loading="lazy">' +
        "</aside>"
      : "";

    const featureMarkup =
      '<article class="deal-card deal-card--feature" data-deal-id="' + esc(feature.dealId) + '">' +
        '<div class="deal-card__top">' +
          brandTag(feature.brand) +
          '<span class="sticker sticker--yellow">HOT DEAL! 今日必看</span>' +
        "</div>" +
        '<h3 class="deal-card__title">' + esc(feature.productName) + "</h3>" +
        '<div class="deal-card__reason"><span class="reason-pill">' + esc(feature.reason) + "</span></div>" +
        '<img class="deal-card__art" src="' + esc(foodFor(feature.productName)) +
          '" width="240" height="240" alt="" loading="lazy">' +
        priceMarkup(feature.price, feature.originalPrice, "deal-card__price price--feature", "来源爆料价") +
        '<div class="deal-card__foot">' +
          '<div class="deal-card__meta"><span>' + esc(feature.platform || "平台未注明") +
            '</span><span><time datetime="' + esc(feature.alertAt || "") + '">' +
            esc(U.formatShortDateTime(feature.alertAt)) + " 提醒</time></span></div>" +
          '<div class="deal-card__actions">' +
            sourceLink(feature.sourceUrl, "来源页") +
            '<button type="button" class="card-detail-btn" ' + detailAttrs(feature.dealId, feature.id) +
              ' aria-label="查看 ' + esc(feature.productName) + ' 的情报详情">情报详情 <span aria-hidden="true">→</span></button>' +
          "</div>" +
        "</div>" +
      "</article>";

    const smallMarkup = rest.map(function (alert) {
      return (
        '<article class="deal-card deal-card--small" data-deal-id="' + esc(alert.dealId) + '">' +
          '<div class="deal-card__top">' +
            brandTag(alert.brand) +
            '<span class="sticker ' + triggerStickerClass(alert.triggerCode) + '">' +
              esc(alert.triggerLabel) + "</span>" +
          "</div>" +
          '<h3 class="deal-card__title" title="' + esc(alert.productName) + '">' +
            esc(alert.productName) + "</h3>" +
          '<img class="deal-card__art" src="' + esc(foodFor(alert.productName)) +
            '" width="240" height="240" alt="" loading="lazy">' +
          priceMarkup(alert.price, alert.originalPrice, "deal-card__price price--small", "爆料价") +
          '<p class="deal-card__reasonline" title="' + esc(alert.reason) + '">' +
            esc(alert.reason) + "</p>" +
          '<div class="deal-card__foot">' +
            '<div class="deal-card__meta"><span>' + esc(alert.platform || "平台未注明") +
              '</span><span><time datetime="' + esc(alert.alertAt || "") + '">' +
              esc(U.formatShortDateTime(alert.alertAt)) + "</time></span></div>" +
            '<div class="deal-card__actions">' +
              '<button type="button" class="card-detail-btn" ' + detailAttrs(alert.dealId, alert.id) +
                ' aria-label="查看 ' + esc(alert.productName) + ' 的情报详情">详情 <span aria-hidden="true">→</span></button>' +
            "</div>" +
          "</div>" +
        "</article>"
      );
    }).join("");

    container.innerHTML = featureMarkup +
      '<div class="deals-side' + (picks.length === 1 ? " deals-side--single" : "") + '">' +
      smallMarkup + tip + "</div>";
  }

  /* ------------------------------------------------------------------------
     03 / Focus combo leaderboard
     ------------------------------------------------------------------------ */

  function updateRankingToggle(total, expanded) {
    const toggle = $("#rankingToggle");
    if (!toggle) return;
    const show = total > RANKING_PREVIEW;
    toggle.hidden = !show;
    toggle.setAttribute("aria-expanded", expanded ? "true" : "false");
    toggle.innerHTML = expanded
      ? "收起到前 " + RANKING_PREVIEW + " 份 <span aria-hidden=\"true\">↑</span>"
      : "展开全部 " + U.formatNumber(total) + " 份 <span aria-hidden=\"true\">↓</span>";
  }

  function rankRow(deal, index) {
    const rule = ruleFor(deal.brand);
    const floor = rule ? Number(rule.floor) : 0;
    const belowFloor = floor > 0 && Number(deal.price) <= floor;
    return (
      '<article class="rank-row">' +
        '<span class="rank-row__num" aria-hidden="true">' + String(index + 1).padStart(2, "0") + "</span>" +
        '<span class="rank-row__art" aria-hidden="true"><img src="' + esc(foodFor(deal.productName)) +
          '" width="240" height="240" alt="" loading="lazy"></span>' +
        '<div class="rank-row__body">' +
          '<div class="rank-row__meta">' +
            brandLogoImg(deal.brand, "rank-row__brand-logo", "") +
            '<span class="rank-row__brand-name">' + esc(deal.brand) + "</span>" +
            "<span>" + esc(deal.platform || "平台未注明") + "</span>" +
            "<span>" + esc(U.formatShortDate(deal.publishedAt) || "时间未注明") + "</span>" +
          "</div>" +
          '<h3 class="rank-row__title">' + esc(deal.productName) + "</h3>" +
          '<div class="rank-row__tags">' +
            '<span class="spec-tag">' + esc(deal.focusSpec) + " 重点规格</span>" +
            (belowFloor
              ? '<span class="line-tag" title="仅表示价格与白菜线的关系，不代表通过了完整提醒判定">≤ 白菜线 ¥' +
                esc(U.money(floor)) + "</span>"
              : "") +
          "</div>" +
        "</div>" +
        priceMarkup(deal.price, deal.originalPrice, "rank-row__price price--rank", "来源爆料价") +
        '<button type="button" class="rank-row__go" ' + detailAttrs(deal.id) +
          ' aria-label="查看 ' + esc(deal.productName) + ' 详情"><span aria-hidden="true">→</span></button>' +
      "</article>"
    );
  }

  function renderRanking() {
    if (!$("#rankingList")) return;
    const pool = getFocusPool();
    const byBrandPlatform = pool.filter(function (deal) {
      return (STATE.brand === ALL || deal.brand === STATE.brand) &&
        (STATE.rankingPlatform === ALL || (deal.platform || UNKNOWN_PLATFORM) === STATE.rankingPlatform);
    });

    const counts = { "全部": byBrandPlatform.length };
    byBrandPlatform.forEach(function (deal) {
      counts[deal.focusSpec] = (counts[deal.focusSpec] || 0) + 1;
    });
    updateCategoryChips(counts);

    const filtered = STATE.category === ALL
      ? byBrandPlatform
      : byBrandPlatform.filter(function (deal) { return deal.focusSpec === STATE.category; });
    const sorted = sortDeals(filtered, STATE.rankingSort);
    const total = sorted.length;
    sectionAside($("#rankingAside"), "筛出 " + U.formatNumber(total) + " 份");

    if (!total) {
      $("#rankingList").innerHTML = emptyState(
        "这个组合暂时没信号",
        "换一个品牌、平台或套餐类别，再扫一遍。",
        '<button type="button" class="btn btn--small btn--primary" data-action="reset-ranking">重置筛选，重新扫描</button>'
      );
      updateRankingToggle(0, false);
      $("#rankingFootnote").textContent = "当前筛选没有找到符合条件的重点规格套餐。";
      return;
    }

    const shown = STATE.rankingExpanded ? sorted : sorted.slice(0, RANKING_PREVIEW);
    $("#rankingList").innerHTML = shown.map(rankRow).join("");
    updateRankingToggle(total, STATE.rankingExpanded);
    $("#rankingFootnote").textContent =
      "共 " + U.formatNumber(total) + " 份符合筛选 · 排序：" + SORT_LABELS[STATE.rankingSort] +
      (total > RANKING_PREVIEW && !STATE.rankingExpanded ? " · 先展示前 " + RANKING_PREVIEW + " 份" : "");
  }

  /* ------------------------------------------------------------------------
     04 / Alert timeline
     ------------------------------------------------------------------------ */

  function alertCard(alert) {
    return (
      '<article class="alert-card">' +
        '<div class="alert-card__head">' +
          '<time class="alert-time" datetime="' + esc(alert.alertAt || "") + '">' +
            esc(U.formatShortDateTime(alert.alertAt)) + "</time>" +
          brandInline(alert.brand) +
          '<span class="sticker ' + triggerStickerClass(alert.triggerCode) + '">' +
            esc(alert.triggerLabel) + "</span>" +
        "</div>" +
        '<h3 class="alert-card__title">' + esc(alert.productName) + "</h3>" +
        '<p class="alert-card__reason"><span class="alert-card__rule-label">规则原文</span>' +
          "<span>" + esc(alert.reason) + "</span></p>" +
        '<div class="alert-card__foot">' +
          priceMarkup(alert.price, alert.originalPrice, "alert-card__price", "提醒时价格") +
          '<span class="alert-card__meta">' + esc(alert.platform || "平台未注明") +
            " · 发布 " + esc(U.formatSourceDate(alert.publishedAt) || "未注明") + "</span>" +
          '<div class="alert-card__links">' +
            sourceLink(alert.sourceUrl, "来源详情") +
            '<button type="button" class="card-detail-btn" ' + detailAttrs(alert.dealId, alert.id) +
              ' aria-label="查看 ' + esc(alert.productName) + ' 的情报详情">情报详情 <span aria-hidden="true">→</span></button>' +
          "</div>" +
        "</div>" +
      "</article>"
    );
  }

  function renderAlerts() {
    const container = $("#alertsList");
    if (!container) return;
    const alerts = getFilteredAlerts();
    sectionAside($("#alertsAside"), "最近 24 小时 · " + alerts.length + " 条");

    if (!alerts.length) {
      const actions = STATE.brand !== ALL
        ? '<button type="button" class="btn btn--small btn--primary" data-brand-pick="全部">切回全部品牌</button>' +
          '<button type="button" class="text-link text-link--dark" data-goto="archive">去档案看看</button>'
        : '<button type="button" class="btn btn--small btn--primary" data-goto="archive">去档案看看</button>';
      container.innerHTML = emptyState(
        "最近 24 小时没有新提醒",
        "这不代表没有套餐，只是还没有新的规则命中记录。可以切回全部品牌，或者去档案里找找。",
        actions
      );
      return;
    }

    container.innerHTML = alerts.slice().sort(function (a, b) {
      return U.timeValue(b.alertAt) - U.timeValue(a.alertAt);
    }).map(alertCard).join("");
  }

  /* ------------------------------------------------------------------------
     05 / Archive
     ------------------------------------------------------------------------ */

  function paginationItems(current, pages) {
    if (pages <= 7) {
      return Array.from({ length: pages }, function (_, index) { return index + 1; });
    }
    const wanted = new Set([1, pages, current, current - 1, current + 1]);
    if (current <= 3) [2, 3, 4].forEach(function (n) { wanted.add(n); });
    if (current >= pages - 2) [pages - 3, pages - 2, pages - 1].forEach(function (n) { wanted.add(n); });
    const numbers = Array.from(wanted).filter(function (n) { return n >= 1 && n <= pages; }).sort(function (a, b) { return a - b; });
    const items = [];
    numbers.forEach(function (n, index) {
      if (index > 0 && n - numbers[index - 1] > 1) items.push("ellipsis");
      items.push(n);
    });
    return items;
  }

  function paginationMarkup(current, pages) {
    if (pages <= 1) return "";
    const items = paginationItems(current, pages).map(function (item) {
      if (item === "ellipsis") return '<span class="pagination__ellipsis" aria-hidden="true">…</span>';
      const isCurrent = item === current;
      return (
        '<button type="button" class="page-btn" data-page="' + item + '"' +
        (isCurrent ? ' aria-current="page"' : "") +
        ' aria-label="第 ' + item + ' 页">' + item + "</button>"
      );
    }).join("");
    return (
      '<button type="button" class="page-btn" data-page="' + (current - 1) + '"' +
        (current <= 1 ? " disabled" : "") + ' aria-label="上一页">← 上一页</button>' +
      items +
      '<button type="button" class="page-btn" data-page="' + (current + 1) + '"' +
        (current >= pages ? " disabled" : "") + ' aria-label="下一页">下一页 →</button>'
    );
  }

  function archiveCard(deal) {
    const rule = ruleFor(deal.brand);
    const floor = rule ? Number(rule.floor) : 0;
    const belowFloor = floor > 0 && Number(deal.price) <= floor;
    return (
      '<article class="archive-card">' +
        '<span class="archive-card__art" aria-hidden="true"><img src="' + esc(foodFor(deal.productName)) +
          '" width="240" height="240" alt="" loading="lazy"></span>' +
        '<div class="archive-card__body">' +
          '<div class="archive-card__top">' +
            '<span class="archive-card__brand">' +
              brandLogoImg(deal.brand, metaSquareClass(deal.brand, "archive-card__brand-square"), "") +
              "<span>" + esc(deal.brand) + "</span></span>" +
            '<span class="archive-card__platform">' + esc(deal.platform || "平台未注明") + "</span>" +
            "<span>" + esc(U.formatSourceDate(deal.publishedAt) || "发布时间未注明") + "</span>" +
          "</div>" +
          '<h3 class="archive-card__title">' + esc(deal.productName) + "</h3>" +
          '<div class="archive-card__tags">' +
            (deal.focusSpec
              ? '<span class="spec-tag spec-tag--soft">' + esc(deal.focusSpec) + " 重点规格</span>"
              : "") +
            (belowFloor
              ? '<span class="line-tag" title="仅表示价格与白菜线的关系，不代表通过了完整提醒判定">≤ 白菜线 ¥' +
                esc(U.money(floor)) + "</span>"
              : "") +
          "</div>" +
        "</div>" +
        '<div class="archive-card__side">' +
          priceMarkup(deal.price, deal.originalPrice, "archive-card__price price--archive", "来源爆料价") +
          '<button type="button" class="archive-card__go" ' + detailAttrs(deal.id) +
            ' aria-label="查看 ' + esc(deal.productName) + ' 详情"><span aria-hidden="true">→</span></button>' +
        "</div>" +
      "</article>"
    );
  }

  function metaSquareClass(brand, className) {
    return brandMeta(brand).square ? className : "";
  }

  function renderArchive() {
    if (!$("#archiveList")) return;
    const archive = STATE.archive;
    const pool = archive.scope === "all" ? DATA.deals : DATA.deals.filter(function (deal) {
      return deal.inReportScope;
    });

    const query = archive.query.trim().toLocaleLowerCase("zh-CN");
    const filtered = pool.filter(function (deal) {
      if (STATE.brand !== ALL && deal.brand !== STATE.brand) return false;
      if (archive.platform !== ALL && (deal.platform || UNKNOWN_PLATFORM) !== archive.platform) return false;
      if (archive.maxPrice > 0 && Number(deal.price) > archive.maxPrice) return false;
      if (query) {
        const haystack = [
          deal.productName,
          deal.brand,
          deal.platform || "",
          deal.focusSpec || "",
          deal.sourceSite || "",
        ].join(" ").toLocaleLowerCase("zh-CN");
        if (haystack.indexOf(query) === -1) return false;
      }
      return true;
    });
    const sorted = sortDeals(filtered, archive.sort);
    const total = sorted.length;
    const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
    archive.page = Math.min(Math.max(1, archive.page), pages);
    const start = (archive.page - 1) * PAGE_SIZE;
    const shown = sorted.slice(start, start + PAGE_SIZE);

    $$(".scope-switch [data-scope]").forEach(function (button) {
      button.setAttribute("aria-pressed", button.dataset.scope === archive.scope ? "true" : "false");
    });
    sectionAside($("#archiveAside"), "当前 " + U.formatNumber(total) + " 条");
    $("#archiveCount").textContent = total
      ? "筛出 " + U.formatNumber(total) + " 条 · 第 " + archive.page + " / " + pages + " 页"
      : "0 条 · 换个搜索词试试";

    if (!total) {
      $("#archiveList").innerHTML = emptyState(
        "没有找到这份套餐",
        "换个关键词，或者把品牌、平台、价格上限放宽一点。",
        '<button type="button" class="btn btn--small btn--primary" data-action="reset-archive">清空筛选，重新扫描</button>'
      );
      $("#archivePagination").innerHTML = "";
      return;
    }

    $("#archiveList").innerHTML = shown.map(archiveCard).join("");
    $("#archivePagination").innerHTML = paginationMarkup(archive.page, pages);
  }

  /* ------------------------------------------------------------------------
     06 / Rules
     ------------------------------------------------------------------------ */

  function renderRules() {
    const grid = $("#rulesBrandGrid");
    if (!grid || !DATA.rules) return;
    grid.innerHTML = DATA.rules.brands.map(function (rule) {
      const meta = brandMeta(rule.name);
      const patterns = rule.focusPatterns || [];
      return (
        '<article class="rule-card" data-brand="' + esc(rule.name) + '">' +
          '<div class="rule-card__head">' +
            '<h3 class="rule-card__name">' + esc(rule.name) + "</h3>" +
            brandLogoImg(rule.name, "rule-card__logo" + (meta.square ? " rule-card__logo--square" : ""),
              rule.name + "官方标志") +
          "</div>" +
          '<p class="rule-card__label">品牌白菜线</p>' +
          '<p class="rule-card__floor"><span>≤</span><strong>¥' + esc(U.money(rule.floor)) + "</strong></p>" +
          '<p class="rule-card__focus">' +
            patterns.map(function (pattern) { return '<span class="spec-tag">' + esc(pattern) + "</span>"; }).join("") +
            "<span>" + (Number(rule.focusCeiling) > 0
              ? "重点线 ≤ ¥" + esc(U.money(rule.focusCeiling))
              : "未设置重点线") + "</span></p>" +
          '<p class="rule-card__count">' + esc(U.formatNumber(rule.scopeCount)) + " 份套餐在收录范围</p>" +
        "</article>"
      );
    }).join("");

    const detect = DATA.rules.detect || {};
    const floors = DATA.rules.brands.map(function (rule) { return rule.name + " ¥" + U.money(rule.floor); }).join(" · ");
    const steps = [
      {
        title: "品牌白菜线",
        text: "现价 ≤ 对应品牌线：" + floors,
      },
      {
        title: "高折扣",
        text: "原价存在，且现价 ≤ 原价的 " + (Number(detect.discount_ratio) * 10) + " 折（比例 " + detect.discount_ratio + "）",
      },
      {
        title: "同款新低",
        text: "同款其他爆料 ≥ " + detect.sku_min_samples + " 条，且现价低于它们的最低价",
      },
      {
        title: "重点规格线",
        text: "标题写有 4+2 等规格，且现价 ≤ 该规格线",
      },
      {
        title: "自定义商品线",
        text: customWatchText() || "当前没有配置自定义商品线",
      },
    ];
    $("#rulesFlow").innerHTML = steps.map(function (step, index) {
      return (
        '<div class="rule-step">' +
          '<span class="rule-step__num" aria-hidden="true">' + (index + 1) + "</span>" +
          "<div><strong>" + esc(step.title) + "</strong><span>" + esc(step.text) + "</span></div>" +
        "</div>"
      );
    }).join("");

    const scopeRows = [
      ["只收套餐组合", detect.only_combo ? "是" : "否"],
      ["需要像一顿饭", detect.require_meal ? "是" : "否"],
      ["全局价格上限", Number(detect.max_price) > 0 ? "≤ ¥" + U.money(detect.max_price) : "不限"],
      ["忽略超低价", Number(detect.min_price) > 0 ? "低于 ¥" + U.money(detect.min_price) + " 跳过" : "未开启"],
      ["只看新鲜爆料", Number(detect.max_age_days) > 0 ? "最近 " + detect.max_age_days + " 天" : "不限"],
      ["同款冷却", (detect.cooldown_hours || 0) + " 小时"],
      ["再次降幅触发", "≥ " + Math.round(Number(detect.price_drop_retrigger || 0) * 100) + "%"],
      ["同档分位规则", Number(detect.portion_percentile) > 0 ? "开启" : "关闭"],
    ];
    $("#rulesScope").innerHTML = scopeRows.map(function (row) {
      return '<div class="scope-row"><span>' + esc(row[0]) + "</span><strong>" + esc(row[1]) + "</strong></div>";
    }).join("");
    $("#rulesWatch").textContent = customWatchText()
      ? "自定义线优先于全局上限：" + customWatchText() + "。"
      : "当前没有配置自定义商品线。同档分位规则默认关闭。";
  }

  function customWatchText() {
    const watch = (DATA && DATA.rules && DATA.rules.watch) || [];
    return watch.map(function (item) {
      return (item.brand ? item.brand + " " : "") + "「" + item.contains + "」≤ ¥" + U.money(item.maxPrice);
    }).join("；");
  }

  /* ------------------------------------------------------------------------
     Static/dynamic sync and metadata
     ------------------------------------------------------------------------ */

  function syncBrandButtons() {
    $$("[data-brand-pick]").forEach(function (button) {
      button.setAttribute("aria-pressed", button.dataset.brandPick === STATE.brand ? "true" : "false");
    });
    $$(".brand-card").forEach(function (card) {
      const active = card.dataset.brand === STATE.brand;
      const cta = $(".brand-card__cta", card);
      if (cta) {
        cta.innerHTML = active
          ? '正在看这个品牌'
          : '点我看这个品牌 <span aria-hidden="true">→</span>';
      }
    });

    const status = $("#brandStatus");
    if (status) {
      if (STATE.brand === ALL) {
        status.innerHTML =
          '<span class="brand-status__text">当前显示 <strong>全部品牌</strong> · ' +
          esc(U.formatNumber(DATA.stats.scopeCount)) +
          " 份在库套餐 · 三家一起看。</span>" +
          '<span class="brand-status__hint">点任意品牌贴纸，全站同步切换。</span>';
      } else {
        const count = DATA.rules.brands.find(function (rule) { return rule.name === STATE.brand; });
        status.innerHTML =
          '<span class="brand-status__text">当前只看 <strong>' + esc(STATE.brand) + "</strong> · " +
          esc(U.formatNumber(count ? count.scopeCount : 0)) +
          " 份在库套餐 · 下方各区已同步。</span>" +
          '<button type="button" class="brand-status__clear" data-action="clear-brand">切回全部品牌 ×</button>';
      }
    }
  }

  function syncFilterControls() {
    if (!DATA) return;
    const controls = [
      ["rankingBrand", STATE.brand],
      ["archiveBrand", STATE.brand],
      ["rankingPlatform", STATE.rankingPlatform],
      ["archivePlatform", STATE.archive.platform],
      ["rankingSort", STATE.rankingSort],
      ["archiveSort", STATE.archive.sort],
      ["archiveMax", String(STATE.archive.maxPrice)],
    ];
    controls.forEach(function (entry) {
      const el = document.getElementById(entry[0]);
      if (el) el.value = entry[1];
    });
  }

  function renderAll() {
    renderHero();
    renderDeals();
    renderRanking();
    renderAlerts();
    renderArchive();
    syncBrandButtons();
    syncFilterControls();
  }

  function updateMetaDisplay() {
    const meta = DATA.meta || {};
    const lastScan = meta.lastScanAt;
    const short = lastScan ? U.formatShortDateTime(lastScan) : "暂无";
    const full = lastScan ? U.formatFullDateTime(lastScan) : "暂无";
    $("#headerUpdated").textContent = "更新 · " + short;
    $("#headerUpdated").title = lastScan ? "最近扫描入库：" + full : "暂无扫描记录";
    $("#heroUpdated").textContent = short;
    $("#footerUpdated").textContent = "数据更新 " + full;
    const year = String(meta.generatedAt || "").slice(0, 4);
    $("#footerYear").textContent = /^\d{4}$/.test(year) ? year : String(new Date().getFullYear());
  }

  function populatePlatforms() {
    const names = (DATA.platforms && DATA.platforms.all ? DATA.platforms.all : []).map(function (item) {
      return item.name;
    }).filter(Boolean);
    if (!names.length) {
      names.push.apply(names, Array.from(new Set(DATA.deals.map(function (deal) {
        return deal.platform || UNKNOWN_PLATFORM;
      }))));
    }
    const options = '<option value="全部">全部平台</option>' + names.map(function (name) {
      return '<option value="' + esc(name) + '">' + esc(name) + "</option>";
    }).join("");
    ["rankingPlatform", "archivePlatform"].forEach(function (id) {
      const select = document.getElementById(id);
      if (select) select.innerHTML = options;
    });
  }

  function renderBrandCards() {
    const container = $("#brandPicker");
    if (!container) return;
    container.innerHTML = DATA.rules.brands.map(function (rule) {
      const meta = brandMeta(rule.name);
      const focus = rule.focusPatterns && rule.focusPatterns.length
        ? "重点 " + rule.focusPatterns.join(" / ") + " ≤ ¥" + U.money(rule.focusCeiling)
        : "未设置重点规格";
      return (
        '<button type="button" class="brand-card" data-brand="' + esc(rule.name) +
          '" data-brand-pick="' + esc(rule.name) + '" aria-pressed="false">' +
          '<span class="brand-card__head">' +
            '<span class="brand-card__index">' + esc(meta.index) + "</span>" +
            '<span class="brand-card__role">' + esc(meta.role) + "</span>" +
          "</span>" +
          '<span class="brand-card__logo">' +
            '<img src="' + esc(meta.logo) + '" width="' + meta.width + '" height="' + meta.height +
              '" alt="" loading="lazy" decoding="async">' +
          "</span>" +
          '<span class="brand-card__footer">' +
            "<span>" +
              '<span class="brand-card__name">' + esc(rule.name) + "</span>" +
              '<span class="brand-card__rule">白菜线 ≤ ¥' + esc(U.money(rule.floor)) + " · " + esc(focus) + "</span>" +
            "</span>" +
            '<span class="brand-card__count"><strong>' + esc(U.formatNumber(rule.scopeCount)) +
              '</strong><span>份套餐在库</span></span>' +
          "</span>" +
          '<span class="brand-card__cta">点我看这个品牌 <span aria-hidden="true">→</span></span>' +
        "</button>"
      );
    }).join("");
  }

  function setupStaticLabels() {
    const stats = DATA.stats || {};
    const scopeButton = $("#scopeScope");
    const allButton = $("#scopeAll");
    if (scopeButton) scopeButton.textContent = "收录范围 · " + U.formatNumber(stats.scopeCount);
    if (allButton) allButton.textContent = "全库历史 · " + U.formatNumber(stats.allCount);
  }

  /* ------------------------------------------------------------------------
     Detail dialog
     ------------------------------------------------------------------------ */

  function findAlertForDeal(dealId, alertId) {
    if (alertId) {
      return DATA.alerts24h.find(function (alert) { return alert.id === alertId; }) || null;
    }
    return DATA.alerts24h.find(function (alert) { return alert.dealId === dealId; }) || null;
  }

  function openDetail(dealId, alertId, opener) {
    const deal = DEAL_INDEX.get(dealId);
    const dialog = $("#dealDialog");
    if (!deal || !dialog) return;
    const alert = findAlertForDeal(dealId, alertId);
    const rule = ruleFor(deal.brand);
    const displayPrice = alert ? alert.price : deal.price;
    const displayOriginal = alert ? alert.originalPrice : deal.originalPrice;
    const sourceUrl = U.safeUrl(deal.sourceUrl);
    const buyUrl = U.safeUrl(deal.buyUrl);
    const priceChanged = alert && Math.abs(Number(alert.price) - Number(deal.price)) > 0.005;
    const ruleText = rule
      ? "白菜线 ≤ ¥" + U.money(rule.floor) + " · 重点线 " +
        (rule.focusPatterns || []).join(" / ") + " ≤ ¥" + U.money(rule.focusCeiling)
      : "未找到当前品牌规则";

    const reasonMarkup = alert
      ? '<p class="dialog__reason"><strong>触发原文</strong> ' + esc(alert.reason) + "</p>"
      : '<p class="dialog__reason dialog__reason--quiet"><strong>档案条目</strong> 暂无最近 24 小时提醒记录，这里只展示来源字段。</p>';

    const facts = [
      ["购买平台", deal.platform || UNKNOWN_PLATFORM],
      ["信息来源", deal.sourceSite || "未知来源"],
      ["来源发布", U.formatSourceDate(deal.publishedAt) || "来源未注明"],
      ["首次入库", U.formatFullDateTime(deal.firstCapturedAt) || "未记录"],
      ["最近抓取", U.formatFullDateTime(deal.lastSeenAt) || "未记录"],
      ["关注规格", deal.focusSpec || "无标题规格命中"],
      ["品牌规则", ruleText],
      ["提醒时间", alert ? U.formatFullDateTime(alert.alertAt) : "暂无 24 小时提醒"],
    ];
    if (priceChanged) {
      facts.splice(2, 0, ["提醒时价格", "¥" + U.money(alert.price)]);
      facts.splice(3, 0, ["当前档案价", "¥" + U.money(deal.price)]);
    }

    $("#dialogContent").innerHTML =
      '<div class="dialog__bar">' +
        '<span class="dialog__eyebrow">' +
          (alert ? "PRICE ALERT / 提醒档案" : "DEAL FILE / 团购档案") +
        "</span>" +
        '<button type="button" class="dialog__close" autofocus aria-label="关闭情报详情">×</button>' +
      "</div>" +
      '<div class="dialog__body">' +
        '<div class="dialog__head">' +
          brandTag(deal.brand) +
          '<span class="sticker ' + (alert ? triggerStickerClass(alert.triggerCode) : "sticker--ink") + '">' +
            esc(alert ? alert.triggerLabel : "档案条目") + "</span>" +
        "</div>" +
        '<h2 class="dialog__title" id="dialogTitle">' + esc(deal.productName) + "</h2>" +
        '<img class="dialog__art" src="' + esc(foodFor(deal.productName)) +
          '" width="240" height="240" alt="" loading="lazy">' +
        priceMarkup(displayPrice, displayOriginal, "dialog__price", "来源爆料价") +
        reasonMarkup +
        '<dl class="dialog__facts">' +
          facts.map(function (fact) {
            return (
              '<div class="fact">' +
                "<dt>" + esc(fact[0]) + "</dt><dd>" + esc(fact[1]) + "</dd></div>"
            );
          }).join("") +
        "</dl>" +
        '<div class="dialog__actions">' +
          (sourceUrl
            ? '<a class="btn btn--small btn--primary" href="' + esc(sourceUrl) +
              '" target="_blank" rel="noopener noreferrer">看来源页详情 <span aria-hidden="true">↗</span></a>'
            : '<span class="source-missing">来源链接缺失</span>') +
          (buyUrl && buyUrl !== sourceUrl
            ? '<a class="btn btn--small" href="' + esc(buyUrl) +
              '" target="_blank" rel="noopener noreferrer">来源提供的直达链接 <span aria-hidden="true">↗</span></a>'
            : "") +
        "</div>" +
        '<p class="dialog__note">' +
          esc((DATA.priceSemantics && DATA.priceSemantics.price) || "价格为来源爆料标价。") + " " +
          esc((DATA.priceSemantics && DATA.priceSemantics.originalPrice) || "") +
          " 本面板不绘制价格趋势：当前快照没有提供可用于画图的连续价格序列。" +
        "</p>" +
      "</div>";

    lastDialogOpener = opener || document.activeElement;
    if (typeof dialog.showModal === "function") {
      if (!dialog.open) dialog.showModal();
    } else {
      dialog.setAttribute("open", "");
    }
  }

  function bindDialog() {
    const dialog = $("#dealDialog");
    if (!dialog) return;
    dialog.addEventListener("click", function (event) {
      if (event.target.closest(".dialog__close")) {
        dialog.close();
        return;
      }
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener("close", function () {
      if (lastDialogOpener && document.contains(lastDialogOpener)) {
        lastDialogOpener.focus({ preventScroll: true });
      }
    });
  }

  /* ------------------------------------------------------------------------
     Loader
     ------------------------------------------------------------------------ */

  function hideLoader() {
    const loader = $("#loader");
    if (loader) loader.hidden = true;
    document.documentElement.classList.remove("is-loading");
  }

  function showLoadError(error) {
    const loader = $("#loader");
    document.documentElement.classList.remove("is-loading");
    if (!loader) return;
    loader.setAttribute("role", "alert");
    loader.setAttribute("aria-label", "数据读取失败");
    loader.innerHTML =
      '<div class="loader__inner is-error">' +
        '<img src="assets/brand-mark.svg" width="72" height="72" alt="">' +
        '<p class="loader__eyebrow">DEAL RADAR! / NO SIGNAL</p>' +
        '<p class="loader__title">雷达暂时没信号</p>' +
        '<p class="loader__sub">没有读到真实数据快照。请通过本地 HTTP 服务器打开原型；如果仍失败，检查 data/site-data.json。</p>' +
        '<button type="button" class="loader__retry">重新加载</button>' +
      "</div>";
    const retry = $(".loader__retry", loader);
    if (retry) retry.addEventListener("click", function () { window.location.reload(); });
    console.error("Deal Radar 数据加载失败：", error);
  }

  async function loadData() {
    if (window.location.protocol !== "file:") {
      try {
        const response = await fetch("data/site-data.json", { cache: "no-store" });
        if (response.ok) return await response.json();
        console.warn("site-data.json 读取失败，尝试使用同源脚本快照。", response.status);
      } catch (error) {
        console.warn("site-data.json 请求失败，尝试使用同源脚本快照。", error);
      }
    }
    if (window.DEAL_RADAR_DATA) return window.DEAL_RADAR_DATA;
    await new Promise(function (resolve, reject) {
      const script = document.createElement("script");
      script.src = "data/site-data.js";
      script.onload = resolve;
      script.onerror = function () { reject(new Error("site-data.js 加载失败")); };
      document.head.appendChild(script);
    });
    if (!window.DEAL_RADAR_DATA) throw new Error("数据快照里没有 DEAL_RADAR_DATA");
    return window.DEAL_RADAR_DATA;
  }

  function validateData(data) {
    if (!data || data.schemaVersion !== 1) throw new Error("不支持的数据 schemaVersion");
    if (!Array.isArray(data.deals) || !Array.isArray(data.alerts24h)) throw new Error("缺少 deals / alerts24h");
    if (!data.meta || !data.rules || !data.stats) throw new Error("缺少 meta / rules / stats");
    if (!Array.isArray(data.rules.brands)) throw new Error("缺少品牌规则");
  }

  /* ------------------------------------------------------------------------
     Events
     ------------------------------------------------------------------------ */

  function prefersReduced() {
    return U.prefersReducedMotion();
  }

  function scrollToId(id) {
    const target = document.getElementById(id);
    if (!target) return;
    target.scrollIntoView({ behavior: prefersReduced() ? "auto" : "smooth", block: "start" });
  }

  function showToast(message) {
    const toast = $("#toast");
    if (!toast) return;
    window.clearTimeout(toastTimer);
    toast.textContent = message;
    toast.classList.add("is-visible");
    toastTimer = window.setTimeout(function () {
      toast.classList.remove("is-visible");
    }, 2600);
  }

  function setBrand(brand) {
    if (!DATA) return;
    const known = brand === ALL || DATA.rules.brands.some(function (rule) { return rule.name === brand; });
    if (!known) return;
    STATE.brand = brand;
    STATE.archive.page = 1;
    STATE.rankingExpanded = false;
    renderAll();
    if (brand === ALL) {
      showToast("已切回全部品牌，整页已更新。");
    } else {
      const rule = DATA.rules.brands.find(function (item) { return item.name === brand; });
      showToast("已切到 " + brand + " · " + (rule ? rule.scopeCount : 0) + " 份在库套餐。");
    }
  }

  function closeMenu(returnFocus) {
    const header = $("#siteHeader");
    const toggle = $("#menuToggle");
    if (!header || !toggle || !header.classList.contains("nav-open")) return;
    header.classList.remove("nav-open");
    toggle.setAttribute("aria-expanded", "false");
    if (returnFocus) toggle.focus({ preventScroll: true });
  }

  function openMenu() {
    const header = $("#siteHeader");
    const toggle = $("#menuToggle");
    if (!header || !toggle) return;
    header.classList.add("nav-open");
    toggle.setAttribute("aria-expanded", "true");
    const first = $("#mainNav a");
    if (first) first.focus({ preventScroll: true });
  }

  function bindInteractions() {
    const header = $("#siteHeader");
    const toggle = $("#menuToggle");
    const searchJump = $("#searchJump");
    const searchInput = $("#archiveSearch");

    if (toggle) {
      toggle.addEventListener("click", function () {
        if (header.classList.contains("nav-open")) closeMenu(true);
        else openMenu();
      });
    }

    const nav = $("#mainNav");
    if (nav) {
      nav.addEventListener("click", function (event) {
        if (event.target.closest("a")) closeMenu(true);
      });
    }

    if (searchJump) {
      searchJump.addEventListener("click", function () {
        closeMenu(false);
        if (searchInput) searchInput.focus({ preventScroll: true });
        scrollToId("archive");
      });
    }

    document.addEventListener("click", function (event) {
      if (header && header.classList.contains("nav-open") && !event.target.closest("#siteHeader")) {
        closeMenu(false);
      }

      const brandButton = event.target.closest("[data-brand-pick]");
      if (brandButton) {
        const fromHero = !!brandButton.closest(".hero__brand");
        const next = brandButton.dataset.brandPick;
        if (next && next !== STATE.brand) setBrand(next);
        if (fromHero) {
          window.setTimeout(function () { scrollToId("deals"); }, 50);
        }
        return;
      }

      const detailButton = event.target.closest("[data-detail-id]");
      if (detailButton) {
        openDetail(detailButton.dataset.detailId, detailButton.dataset.alertId || null, detailButton);
        return;
      }

      const gotoButton = event.target.closest("[data-goto]");
      if (gotoButton) {
        scrollToId(gotoButton.dataset.goto);
        if (gotoButton.dataset.goto === "archive" && searchInput) {
          window.setTimeout(function () { searchInput.focus({ preventScroll: true }); }, 150);
        }
        return;
      }

      const actionButton = event.target.closest("[data-action]");
      if (actionButton) {
        const action = actionButton.dataset.action;
        if (action === "clear-brand") {
          setBrand(ALL);
        } else if (action === "reset-ranking") {
          STATE.brand = ALL;
          STATE.category = ALL;
          STATE.rankingPlatform = ALL;
          STATE.rankingExpanded = false;
          renderAll();
          showToast("已重置重点榜筛选。");
        } else if (action === "reset-archive") {
          STATE.brand = ALL;
          STATE.archive.query = "";
          STATE.archive.platform = ALL;
          STATE.archive.maxPrice = STATE.archive.scope === "all" ? 0 : 50;
          STATE.archive.sort = "pub-desc";
          STATE.archive.page = 1;
          if (searchInput) searchInput.value = "";
          renderAll();
          showToast("已清空档案筛选，重新扫描。");
        }
        return;
      }

      const categoryButton = event.target.closest("#categoryChips [data-category]");
      if (categoryButton) {
        const category = categoryButton.dataset.category;
        if (STATE.category !== category) {
          STATE.category = category;
          STATE.rankingExpanded = false;
          renderAll();
          showToast(category === ALL ? "已看全部重点规格。" : "只看 " + category + " 重点规格。");
        }
        return;
      }

      const scopeButton = event.target.closest(".scope-switch [data-scope]");
      if (scopeButton) {
        const scope = scopeButton.dataset.scope;
        if (scope !== STATE.archive.scope) {
          STATE.archive.scope = scope;
          STATE.archive.page = 1;
          STATE.archive.maxPrice = scope === "all" ? 0 : 50;
          renderAll();
          showToast(scope === "all" ? "已切换到全库历史。" : "已切回收录范围。");
        }
        return;
      }

      const pageButton = event.target.closest("[data-page]");
      if (pageButton && !pageButton.disabled) {
        const page = Number(pageButton.dataset.page);
        if (Number.isFinite(page) && page >= 1) {
          STATE.archive.page = page;
          renderAll();
          scrollToId("archive");
          window.setTimeout(function () {
            const current = $("#archivePagination [aria-current=\"page\"]");
            if (current) current.focus({ preventScroll: true });
          }, 30);
        }
        return;
      }
    });

    document.addEventListener("change", function (event) {
      const target = event.target;
      if (!target || !target.id) return;
      switch (target.id) {
        case "rankingBrand":
        case "archiveBrand":
          setBrand(target.value);
          break;
        case "rankingPlatform":
          STATE.rankingPlatform = target.value;
          STATE.rankingExpanded = false;
          renderAll();
          break;
        case "archivePlatform":
          STATE.archive.platform = target.value;
          STATE.archive.page = 1;
          renderAll();
          break;
        case "archiveMax":
          STATE.archive.maxPrice = Number(target.value);
          STATE.archive.page = 1;
          renderAll();
          break;
        case "rankingSort":
          STATE.rankingSort = target.value;
          STATE.rankingExpanded = false;
          renderAll();
          break;
        case "archiveSort":
          STATE.archive.sort = target.value;
          STATE.archive.page = 1;
          renderAll();
          break;
        default:
          break;
      }
    });

    if (searchInput) {
      searchInput.addEventListener("input", function () {
        const nextQuery = searchInput.value.trim().toLocaleLowerCase("zh-CN");
        if (nextQuery === STATE.archive.query) return;
        STATE.archive.query = nextQuery;
        STATE.archive.page = 1;
        renderAll();
      });
    }

    const rankingToggle = $("#rankingToggle");
    if (rankingToggle) {
      rankingToggle.addEventListener("click", function () {
        STATE.rankingExpanded = !STATE.rankingExpanded;
        renderAll();
        const again = $("#rankingToggle");
        if (again) again.focus({ preventScroll: true });
      });
    }

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && header && header.classList.contains("nav-open")) {
        closeMenu(true);
      }
    });

    const desktop = window.matchMedia("(min-width: 1041px)");
    if (desktop && typeof desktop.addEventListener === "function") {
      desktop.addEventListener("change", function (event) {
        if (event.matches) closeMenu(false);
      });
    }

    bindDialog();
  }

  /* ------------------------------------------------------------------------
     Boot
     ------------------------------------------------------------------------ */

  function setupData() {
    populatePlatforms();
    setupStaticLabels();
    buildCategoryChips();
    renderBrandCards();
    renderRules();
    updateMetaDisplay();
  }

  async function init() {
    document.documentElement.classList.remove("no-js");
    try {
      const payload = await loadData();
      validateData(payload);
      DATA = payload;
      DEAL_INDEX = new Map(DATA.deals.map(function (deal) {
        return [deal.id, deal];
      }));
      const fontReady = document.fonts && document.fonts.ready
        ? document.fonts.ready
        : Promise.resolve();
      await Promise.race([
        fontReady,
        new Promise(function (resolve) { window.setTimeout(resolve, 1800); }),
      ]);
      setupData();
      bindInteractions();
      renderAll();
      hideLoader();
      setupHeroObserver();
    } catch (error) {
      showLoadError(error);
    }
  }

  function setupHeroObserver() {
    const stage = $(".hero__stage");
    if (!stage) return;
    if (!("IntersectionObserver" in window)) {
      stage.classList.add("is-playing");
      return;
    }
    const observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        stage.classList.toggle("is-playing", entry.isIntersecting);
      });
    }, { threshold: 0.12 });
    observer.observe(stage);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
