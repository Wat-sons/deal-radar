/* global window */
(function (global) {
  "use strict";

  const TIME_ZONE = "Asia/Shanghai";
  const formatter = new Intl.DateTimeFormat("zh-CN", {
    timeZone: TIME_ZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
  const numberFormatter = new Intl.NumberFormat("zh-CN");
  const ESCAPES = {
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  };

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return ESCAPES[char];
    });
  }

  // 数据来自 SQLite 的 naive +08:00 时间；显式补上偏移，避免客户端时区影响展示。
  function parseDate(value) {
    if (!value) return null;
    let input = String(value).trim();
    if (!input) return null;
    if (/^\d{4}-\d{2}-\d{2}$/.test(input)) input += "T00:00:00";
    if (!/(Z|[+-]\d{2}:?\d{2})$/.test(input)) input += "+08:00";
    const date = new Date(input);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function parts(value) {
    const date = parseDate(value);
    if (!date) return null;
    const out = {};
    formatter.formatToParts(date).forEach(function (part) {
      if (part.type !== "literal") out[part.type] = part.value;
    });
    return out;
  }

  function timeValue(value) {
    const date = parseDate(value);
    return date ? date.getTime() : 0;
  }

  function isMidnight(value) {
    const p = parts(value);
    return !!p && p.hour === "00" && p.minute === "00";
  }

  function formatShortDate(value) {
    const p = parts(value);
    return p ? p.month + "." + p.day : "";
  }

  function formatShortDateTime(value) {
    const p = parts(value);
    return p ? p.month + "." + p.day + " " + p.hour + ":" + p.minute : "";
  }

  function formatFullDateTime(value) {
    const p = parts(value);
    return p ? p.year + "." + p.month + "." + p.day + " " + p.hour + ":" + p.minute : "";
  }

  function formatDate(value, includeYear) {
    const p = parts(value);
    if (!p) return "";
    return includeYear ? p.year + "." + p.month + "." + p.day : p.month + "." + p.day;
  }

  // 来源只给到日期时（被解析成 00:00），就不凭空显示一个“凌晨”时间。
  function formatSourceDate(value) {
    const p = parts(value);
    if (!p) return "";
    return p.year + "." + p.month + "." + p.day + (isMidnight(value) ? "" : " " + p.hour + ":" + p.minute);
  }

  function formatNumber(value) {
    const n = Number(value);
    return Number.isFinite(n) ? numberFormatter.format(n) : "—";
  }

  function money(value) {
    if (value == null || value === "") return "—";
    const n = Number(value);
    if (!Number.isFinite(n)) return "—";
    return n
      .toFixed(2)
      .replace(/\.00$/, "")
      .replace(/(\.\d)0$/, "$1");
  }

  function safeUrl(value) {
    if (!value) return "";
    try {
      const url = new URL(String(value), global.location.href);
      return url.protocol === "http:" || url.protocol === "https:" ? url.href : "";
    } catch (error) {
      return "";
    }
  }

  function prefersReducedMotion() {
    return !!(
      global.matchMedia &&
      global.matchMedia("(prefers-reduced-motion: reduce)").matches
    );
  }

  global.DR = {
    escapeHtml: escapeHtml,
    parseDate: parseDate,
    timeValue: timeValue,
    isMidnight: isMidnight,
    formatShortDate: formatShortDate,
    formatShortDateTime: formatShortDateTime,
    formatFullDateTime: formatFullDateTime,
    formatDate: formatDate,
    formatSourceDate: formatSourceDate,
    formatNumber: formatNumber,
    money: money,
    safeUrl: safeUrl,
    prefersReducedMotion: prefersReducedMotion,
  };
})(window);
