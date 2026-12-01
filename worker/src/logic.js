// Pure logic (no network): parsing, calculators, glossary lookup, message formatting. Unit-tested with Node.

const FA = "۰۱۲۳۴۵۶۷۸۹", AR = "٠١٢٣٤٥٦٧٨٩";

export function toAscii(s) {
  return String(s ?? "")
    .replace(/[۰-۹]/g, (d) => FA.indexOf(d))
    .replace(/[٠-٩]/g, (d) => AR.indexOf(d))
    .replace(/٫/g, ".").replace(/٬|،/g, ",");
}

export function num(s) {
  const t = toAscii(s).replace(/[$%]/g, "").replace(/,/g, "").trim();
  if (t === "" || !/^-?\d*\.?\d+(e-?\d+)?$/i.test(t)) return NaN;
  return Number(t);
}

export function fmt(n, d = 2) {
  if (!Number.isFinite(n)) return "?";
  const a = Math.abs(n);
  const digits = a >= 1000 ? 0 : a >= 1 ? d : a >= 0.01 ? 4 : 8;
  return n.toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: digits });
}

export const usd = (n) => "$" + fmt(n);
export const code = (s) => `<code>${s}</code>`;

export function parseCommand(text) {
  const m = /^\/([a-zA-Z_]+)(?:@\w+)?(?:\s+([\s\S]*))?$/.exec((text || "").trim());
  if (!m) return null;
  return { cmd: m[1].toLowerCase(), args: (m[2] || "").trim().split(/\s+/).filter(Boolean) };
}

// ---------------------------------------------------------------- calculators
export function calcSize(capital, riskPct, entry, stop) {
  if (![capital, riskPct, entry, stop].every((x) => Number.isFinite(x) && x > 0)) return { error: "bad_input" };
  if (riskPct > 100) return { error: "bad_input" };
  if (entry === stop) return { error: "same_price" };
  const riskAmount = (capital * riskPct) / 100;
  const dist = Math.abs(entry - stop);
  const units = riskAmount / dist;
  const value = units * entry;
  return { riskAmount, stopPct: (100 * dist) / entry, units, value, side: stop < entry ? "long" : "short",
           needsLeverage: value > capital, leverage: value / capital };
}

export function calcRR(entry, stop, target) {
  if (![entry, stop, target].every((x) => Number.isFinite(x) && x > 0)) return { error: "bad_input" };
  const long = stop < entry;
  const risk = Math.abs(entry - stop);
  const reward = long ? target - entry : entry - target;
  if (risk === 0) return { error: "same_price" };
  return { side: long ? "long" : "short", rr: reward / risk, riskPct: (100 * risk) / entry,
           rewardPct: (100 * reward) / entry, wrongSide: reward <= 0 };
}

export function calcPnl(entry, exit, amount, feePct = 0.1) {
  if (![entry, exit, amount].every((x) => Number.isFinite(x) && x > 0) || !Number.isFinite(feePct) || feePct < 0)
    return { error: "bad_input" };
  const units = amount / entry;
  const gross = (exit - entry) * units;
  const fees = ((amount + units * exit) * feePct) / 100;
  const net = gross - fees;
  return { units, gross, fees, net, netPct: (100 * net) / amount };
}

// rough isolated-margin estimate; exchanges use different maintenance-margin tables
export function calcLiq(entry, leverage, side = "long", mmrPct = 0.5) {
  if (![entry, leverage].every((x) => Number.isFinite(x) && x > 0) || leverage < 1) return { error: "bad_input" };
  const m = mmrPct / 100;
  const liq = side === "short" ? entry * (1 + 1 / leverage - m) : entry * (1 - 1 / leverage + m);
  return { liq, movePct: (100 * Math.abs(liq - entry)) / entry };
}

// ---------------------------------------------------------------- glossary
const norm = (s) => toAscii(s).toLowerCase().replace(/[\u200c\s_\-/&]+/g, "").replace(/ي/g, "ی").replace(/ك/g, "ک");

export function defineLookup(data, query) {
  const q = norm(query);
  if (q.length < 2) return null;
  let best = null;
  for (const e of data.terms) {
    for (const k of e.keys) {
      const nk = norm(k);
      if (nk === q) return e;
      if (!best && nk.length >= 3 && (nk.includes(q) || q.includes(nk))) best = e;
    }
  }
  return best;
}

// ---------------------------------------------------------------- formatting (Persian text, numbers in <code>)
export const HELP = [
  "🌙 <b>Moon Child Toolkit</b>",
  "",
  "🧰 <b>ابزارها</b>",
  "/calc size سرمایه ریسک% ورود حدضرر",
  "/calc rr ورود حدضرر هدف",
  "/calc pnl ورود خروج مبلغ [کارمزد%]",
  "/calc liq ورود اهرم [long|short]",
  "/convert 0.5 btc  یا  /convert 1000 usd eth",
  "/define حد ضرر",
  "/levels btc",
  "/signals",
  "/fear  /dominance",
  "",
  "این ابزارها مشاوره مالی نیستن؛ فقط محاسبه‌ان.",
].join("\n");

export function formatSize(r) {
  if (r.error === "same_price") return "قیمت ورود و حد ضرر نباید برابر باشن.";
  if (r.error) return "ورودی نامعتبره. مثال:\n" + code("/calc size 1000 1 67000 65000");
  const lines = [
    "📐 <b>حجم معامله</b>",
    `ریسک این معامله: ${code(usd(r.riskAmount))}`,
    `فاصله‌ی حد ضرر: ${code(fmt(r.stopPct) + "%")}`,
    `حجم پیشنهادی: ${code(fmt(r.units, 6))} واحد، معادل ${code(usd(r.value))}`,
  ];
  if (r.needsLeverage) lines.push(`⚠️ این حجم از سرمایه‌ات بزرگ‌تره و به اهرم حدود ${code(fmt(r.leverage, 1) + "x")} نیاز داره. بهتره ریسک یا فاصله‌ی حد ضرر رو بازبینی کنی.`);
  lines.push("", "مشاوره مالی نیست.");
  return lines.join("\n");
}

export function formatRR(r) {
  if (r.error) return "ورودی نامعتبره. مثال:\n" + code("/calc rr 67000 65000 71000");
  if (r.wrongSide) return "⚠️ هدف در جهت اشتباهه (برای این حد ضرر، هدف باید سمت دیگه‌ی قیمت ورود باشه).";
  return ["⚖️ <b>ریسک به ریوارد</b>", `ریسک: ${code(fmt(r.riskPct) + "%")}   پاداش: ${code(fmt(r.rewardPct) + "%")}`,
          `نسبت: ${code("1:" + fmt(r.rr, 2))}`].join("\n");
}

export function formatPnl(r) {
  if (r.error) return "ورودی نامعتبره. مثال:\n" + code("/calc pnl 67000 70000 1000 0.1");
  return ["💵 <b>سود و زیان</b>", `سود/زیان ناخالص: ${code(usd(r.gross))}`, `کارمزد (رفت و برگشت): ${code(usd(r.fees))}`,
          `خالص: ${code(usd(r.net))} (${code(fmt(r.netPct) + "%")})`].join("\n");
}

export function formatLiq(r, lev, side) {
  if (r.error) return "ورودی نامعتبره. مثال:\n" + code("/calc liq 67000 10 long");
  return ["🧨 <b>تخمین لیکوئید</b>", `قیمت تقریبی لیکوئید: ${code(usd(r.liq))}`,
          `فاصله تا ورود: ${code(fmt(r.movePct) + "%")} (اهرم ${code(lev + "x")}، ${side === "short" ? "شورت" : "لانگ"})`,
          "این فقط یه تخمینه؛ هر صرافی فرمول خودش رو داره."].join("\n");
}

export function formatDefine(e) {
  if (!e) return "این اصطلاح رو پیدا نکردم. یه اصطلاح دیگه امتحان کن، مثلاً: " + code("/define حد ضرر");
  return `🔑 <b>${e.title}</b>  ${code(e.term)}\n\n${e.text}`;
}

export function formatLevels(sym, lv) {
  if (!lv) return "برای این سکه سطحی ثبت نشده. سکه‌های موجود: BTC, ETH, SOL";
  const p = (arr) => arr.map((x) => code(usd(x))).join("  ");
  const trend = { Up: "صعودی", Down: "نزولی", Range: "خنثی" }[lv.trend] || lv.trend;
  return [`🧭 <b>${sym}</b> (4H)`, `قیمت: ${code(usd(lv.price))}   روند: ${trend}`, `حمایت: ${p(lv.supports)}`,
          `مقاومت: ${p(lv.resistances)}`, "", "مشاوره مالی نیست، فقط نظر ماست."].join("\n");
}

export function formatSignals(pub) {
  const lines = ["🎯 <b>ستاپ‌های باز</b>"];
  if (!pub.open?.length) lines.push("الان ستاپ بازی نداریم.");
  for (const s of pub.open || [])
    lines.push(`• ${s.sym} (${s.strategy}) ورود ${code(usd(s.entry))} | حد ضرر ${code(usd(s.stop))} | هدف‌ها ${code(usd(s.tp1))} / ${code(usd(s.tp2))}${s.status === "tp1" ? " ✅ هدف اول خورده" : ""}`);
  const st = pub.stats_30d;
  if (st && st.trades) lines.push("", `🧾 ۳۰ روز اخیر: ${code(st.trades)} ستاپ، نرخ برد ${code(st.win_rate + "%")}، خالص ${code((st.net_r >= 0 ? "+" : "") + st.net_r + "R")}`);
  lines.push("", "مشاوره مالی نیست. ضرر هم بخشی از معامله است.");
  return lines.join("\n");
}

export const CONTENT_MODULES = ["gm_moon", "moon_school", "the_read", "moonset", "moon_tea", "chart_crush", "orbit",
  "red_flag", "rekt_files", "receipts", "receipts_monthly"];
export const JOB_MODULES = ["scan", "analytics", "weekly_report", "backtest"];
export const ALL_RUNNABLE = [...CONTENT_MODULES, ...JOB_MODULES];
