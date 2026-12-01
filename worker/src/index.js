// Moon Child Crypto: Cloudflare Worker (free tier).
//   - public tools bot: /calc /convert /define /levels /signals /fear /dominance
//   - admin controls (admin id only): /pause /resume /mode /run /status + Publish/Skip buttons on review drafts
import DATA from "./data.json";
import * as L from "./logic.js";

const TG = (env) => `https://api.telegram.org/bot${env.BOT_TOKEN}`;
const jget = async (url) => {
  const r = await fetch(url, { headers: { "User-Agent": "moonchild-worker" }, cf: { cacheTtl: 20 } });
  if (!r.ok) throw new Error(`${url} -> ${r.status}`);
  return r.json();
};

async function tg(env, method, body) {
  const r = await fetch(`${TG(env)}/${method}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  return r.json();
}
const say = (env, chat_id, text, extra = {}) =>
  tg(env, "sendMessage", { chat_id, text, parse_mode: "HTML", disable_web_page_preview: true, ...extra });

// ------------------------------------------------------------------ GitHub (admin controls)
async function gh(env, path, method = "GET", body) {
  return fetch(`https://api.github.com/repos/${env.REPO}${path}`, {
    method,
    headers: { Authorization: `Bearer ${env.GITHUB_TOKEN}`, Accept: "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "moonchild-worker", "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
}
async function setVar(env, name, value) {
  let r = await gh(env, `/actions/variables/${name}`, "PATCH", { name, value });
  if (r.status === 404) r = await gh(env, "/actions/variables", "POST", { name, value });
  return r.ok;
}
async function getVar(env, name) {
  const r = await gh(env, `/actions/variables/${name}`);
  return r.ok ? (await r.json()).value : null;
}

// ------------------------------------------------------------------ price helper
async function okxPrice(sym) {
  const d = await jget(`https://www.okx.com/api/v5/market/ticker?instId=${sym.toUpperCase()}-USDT`);
  const p = Number(d?.data?.[0]?.last);
  if (!Number.isFinite(p)) throw new Error("no price");
  return p;
}

// ------------------------------------------------------------------ commands
async function publicCommand(env, chat, cmd, args) {
  switch (cmd) {
    case "start":
    case "help":
      return say(env, chat, L.HELP);
    case "calc": {
      const sub = (args[0] || "").toLowerCase(), n = args.slice(1).map(L.num);
      if (sub === "size") return say(env, chat, L.formatSize(L.calcSize(n[0], n[1], n[2], n[3])));
      if (sub === "rr") return say(env, chat, L.formatRR(L.calcRR(n[0], n[1], n[2])));
      if (sub === "pnl") return say(env, chat, L.formatPnl(L.calcPnl(n[0], n[1], n[2], Number.isNaN(n[3]) ? 0.1 : n[3])));
      if (sub === "liq") {
        const side = (args[3] || "long").toLowerCase() === "short" ? "short" : "long";
        return say(env, chat, L.formatLiq(L.calcLiq(n[0], n[1], side), n[1], side));
      }
      return say(env, chat, L.HELP);
    }
    case "convert": {
      const a = L.num(args[0]);
      if (!Number.isFinite(a) || a <= 0 || args.length < 2) return say(env, chat, "مثال: <code>/convert 0.5 btc</code> یا <code>/convert 1000 usd eth</code>");
      try {
        if ((args[1] || "").toLowerCase() === "usd" && args[2]) {
          const p = await okxPrice(args[2]);
          return say(env, chat, `💱 ${L.code(L.usd(a))} ≈ ${L.code(L.fmt(a / p, 6))} ${args[2].toUpperCase()}\nقیمت: ${L.code(L.usd(p))}`);
        }
        const p = await okxPrice(args[1]);
        return say(env, chat, `💱 ${L.code(L.fmt(a, 6))} ${args[1].toUpperCase()} ≈ ${L.code(L.usd(a * p))}\nقیمت: ${L.code(L.usd(p))}`);
      } catch { return say(env, chat, "قیمت این سکه رو پیدا نکردم. نماد درست (مثل btc یا eth) بنویس."); }
    }
    case "define":
      return say(env, chat, L.formatDefine(L.defineLookup(DATA, args.join(" "))));
    case "levels": {
      const sym = (args[0] || "btc").toUpperCase();
      try { const pub = await jget(env.PUBLIC_STATE_URL); return say(env, chat, L.formatLevels(sym, pub.levels?.[sym])); }
      catch { return say(env, chat, "الان به داده‌ی سطوح دسترسی ندارم. کمی بعد دوباره امتحان کن."); }
    }
    case "signals": {
      try { return say(env, chat, L.formatSignals(await jget(env.PUBLIC_STATE_URL))); }
      catch { return say(env, chat, "الان به داده‌ی ستاپ‌ها دسترسی ندارم. کمی بعد دوباره امتحان کن."); }
    }
    case "fear": {
      try {
        const d = (await jget("https://api.alternative.me/fng/?limit=1")).data[0];
        return say(env, chat, `🧠 شاخص ترس و طمع: ${L.code(d.value)} (${L.code(d.value_classification)})`);
      } catch { return say(env, chat, "الان شاخص در دسترس نیست."); }
    }
    case "dominance": {
      try {
        const d = (await jget("https://api.coingecko.com/api/v3/global")).data.market_cap_percentage;
        return say(env, chat, `📊 دامیننس بیت‌کوین: ${L.code(L.fmt(d.btc, 1) + "%")}   اتریوم: ${L.code(L.fmt(d.eth, 1) + "%")}`);
      } catch { return say(env, chat, "الان داده‌ی دامیننس در دسترس نیست."); }
    }
    default:
      return null;
  }
}

async function adminCommand(env, chat, cmd, args) {
  switch (cmd) {
    case "pause": return say(env, chat, (await setVar(env, "PAUSED", "true")) ? "⏸ Paused. Nothing will post until /resume." : "❌ Could not set the variable (check GITHUB_TOKEN permissions).");
    case "resume": return say(env, chat, (await setVar(env, "PAUSED", "false")) ? "▶️ Resumed." : "❌ Could not set the variable.");
    case "mode": {
      const m = (args[0] || "").toLowerCase();
      if (!["live", "review"].includes(m)) return say(env, chat, "Usage: /mode live | review");
      return say(env, chat, (await setVar(env, "MODE", m)) ? `✅ MODE = ${m}` : "❌ Could not set the variable.");
    }
    case "run": {
      const mod = (args[0] || "").toLowerCase(), mode = (args[1] || "review").toLowerCase();
      if (!L.ALL_RUNNABLE.includes(mod) || !["dry", "review", "live"].includes(mode))
        return say(env, chat, `Usage: /run <module> [dry|review|live]\nModules: ${L.ALL_RUNNABLE.join(", ")}`);
      const r = await gh(env, "/actions/workflows/post.yml/dispatches", "POST",
        { ref: env.BRANCH || "main", inputs: { module: mod, mode, force: "true" } });
      return say(env, chat, r.ok ? `🚀 Started ${mod} (${mode}). Review drafts arrive here.` : `❌ Dispatch failed (${r.status}).`);
    }
    case "status": {
      const [paused, mode] = await Promise.all([getVar(env, "PAUSED"), getVar(env, "MODE")]);
      let sig = "n/a";
      try { const p = await jget(env.PUBLIC_STATE_URL); sig = `${p.open?.length ?? 0} open, 30d: ${p.stats_30d?.trades ?? 0} trades, net ${p.stats_30d?.net_r ?? 0}R`; } catch {}
      return say(env, chat, `<b>Status</b>\nPAUSED: <code>${paused ?? "unset"}</code>\nMODE: <code>${mode ?? "unset (review)"}</code>\nPublic signals: ${sig}`);
    }
    default: return null;
  }
}

async function callback(env, cq) {
  const isAdmin = String(cq.from.id) === String(env.ADMIN_ID);
  if (!isAdmin) return tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text: "Admin only", show_alert: true });
  const msg = cq.message;
  if (cq.data === "pub") {
    const r = await tg(env, "copyMessage", { chat_id: env.CHANNEL_ID, from_chat_id: msg.chat.id, message_id: msg.message_id });
    if (!r.ok) return tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text: `Failed: ${r.description}`, show_alert: true });
    await tg(env, "editMessageReplyMarkup", { chat_id: msg.chat.id, message_id: msg.message_id,
      reply_markup: { inline_keyboard: [[{ text: "✅ Published", callback_data: "noop" }]] } });
    return tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text: "Published to the channel" });
  }
  if (cq.data === "skip") {
    await tg(env, "editMessageReplyMarkup", { chat_id: msg.chat.id, message_id: msg.message_id,
      reply_markup: { inline_keyboard: [[{ text: "⏭ Skipped", callback_data: "noop" }]] } });
    return tg(env, "answerCallbackQuery", { callback_query_id: cq.id, text: "Skipped" });
  }
  return tg(env, "answerCallbackQuery", { callback_query_id: cq.id });
}

async function handle(env, update) {
  if (update.callback_query) return callback(env, update.callback_query);
  const m = update.message;
  if (!m?.text) return;
  const parsed = L.parseCommand(m.text);
  if (!parsed) return;
  const isAdmin = String(m.from?.id) === String(env.ADMIN_ID);
  if (isAdmin) { const r = await adminCommand(env, m.chat.id, parsed.cmd, parsed.args); if (r) return r; }
  return publicCommand(env, m.chat.id, parsed.cmd, parsed.args);
}

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (req.method === "GET") return new Response("moonchild ok");
    if (url.pathname !== "/webhook") return new Response("not found", { status: 404 });
    if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) return new Response("forbidden", { status: 403 });
    const update = await req.json();
    ctx.waitUntil(handle(env, update).catch((e) => console.log("handler error", e?.message)));
    return new Response("ok");
  },
};
