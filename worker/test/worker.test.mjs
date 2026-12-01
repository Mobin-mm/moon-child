import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, writeFileSync, rmSync } from "node:fs";

// Load src/index.js with its JSON import swapped for a file read (Node vs wrangler import differences).
const srcDir = new URL("../src/", import.meta.url);
const code = readFileSync(new URL("index.js", srcDir), "utf8").replace(
  'import DATA from "./data.json";',
  `import { readFileSync as __r } from "node:fs"; const DATA = JSON.parse(__r(new URL("./data.json", import.meta.url), "utf8"));`);
const tmp = new URL("_index_under_test.mjs", srcDir);
writeFileSync(tmp, code);
const worker = (await import(tmp.href)).default;
rmSync(tmp);

const ENV = { BOT_TOKEN: "TOKEN", WEBHOOK_SECRET: "sec", ADMIN_ID: "42", CHANNEL_ID: "@chan", REPO: "me/moon-child",
              BRANCH: "main", GITHUB_TOKEN: "ghp", PUBLIC_STATE_URL: "https://state/public.json" };

function harness(routes = {}) {
  const calls = [];
  globalThis.fetch = async (url, opts = {}) => {
    const body = opts.body ? JSON.parse(opts.body) : undefined;
    calls.push({ url: String(url), method: opts.method || "GET", body, headers: opts.headers });
    for (const [k, v] of Object.entries(routes)) if (String(url).includes(k)) return new Response(JSON.stringify(v.body ?? { ok: true }), { status: v.status ?? 200 });
    return new Response(JSON.stringify({ ok: true, result: {} }), { status: 200 });
  };
  return calls;
}
async function send(update, secret = "sec") {
  const pending = [];
  const res = await worker.fetch(new Request("https://w/webhook", { method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": secret }, body: JSON.stringify(update) }),
    ENV, { waitUntil: (p) => pending.push(p) });
  await Promise.all(pending);
  return res;
}
const msg = (text, uid = 7) => ({ message: { text, chat: { id: uid }, from: { id: uid } } });
const tgCalls = (calls, method) => calls.filter((c) => c.url.includes(`/${method}`));

test("rejects wrong webhook secret and unknown paths", async () => {
  harness();
  assert.equal((await send(msg("/start"), "bad")).status, 403);
  const r = await worker.fetch(new Request("https://w/other", { method: "POST" }), ENV, { waitUntil() {} });
  assert.equal(r.status, 404);
});

test("public /calc size replies in Persian with the right numbers", async () => {
  const calls = harness();
  await send(msg("/calc size 1000 1 100 95"));
  const m = tgCalls(calls, "sendMessage")[0].body;
  assert.equal(m.chat_id, 7); assert.equal(m.parse_mode, "HTML");
  assert.match(m.text, /<code>\$200<\/code>/);
});

test("/define works from the generated glossary", async () => {
  const calls = harness();
  await send(msg("/define حد ضرر"));
  assert.match(tgCalls(calls, "sendMessage")[0].body.text, /Stop Loss/);
});

test("/convert uses OKX price", async () => {
  const calls = harness({ "okx.com": { body: { data: [{ last: "50000" }] } } });
  await send(msg("/convert 0.5 btc"));
  assert.match(tgCalls(calls, "sendMessage")[0].body.text, /\$25,000/);
});

test("/signals and /levels read the public state file", async () => {
  const state = { levels: { BTC: { price: 67000, trend: "Up", supports: [65000], resistances: [70000] } },
                  open: [{ sym: "BTC", strategy: "trend", entry: 67000, stop: 65000, tp1: 70000, tp2: 73000, status: "open" }],
                  stats_30d: { trades: 3, win_rate: 66.7, net_r: 2.1 } };
  const calls = harness({ "state/public.json": { body: state } });
  await send(msg("/signals")); await send(msg("/levels btc"));
  const texts = tgCalls(calls, "sendMessage").map((c) => c.body.text);
  assert.match(texts[0], /BTC \(trend\)/); assert.match(texts[1], /<code>\$65,000<\/code>/);
});

test("admin commands are ignored for non-admins", async () => {
  const calls = harness();
  await send(msg("/pause", 7));
  assert.equal(calls.filter((c) => c.url.includes("api.github.com")).length, 0);
});

test("admin /pause sets PAUSED=true (PATCH, falls back to POST on 404)", async () => {
  const calls = harness({ "/actions/variables/PAUSED": { status: 404, body: {} } });
  await send(msg("/pause", 42));
  const gh = calls.filter((c) => c.url.includes("api.github.com"));
  assert.equal(gh[0].method, "PATCH"); assert.equal(gh[1].method, "POST");
  assert.deepEqual(gh[1].body, { name: "PAUSED", value: "true" });
  assert.equal(gh[0].headers.Authorization, "Bearer ghp");
});

test("admin /run dispatches the workflow, validates the module", async () => {
  const calls = harness();
  await send(msg("/run gm_moon dry", 42)); await send(msg("/run nonsense", 42));
  const d = calls.filter((c) => c.url.includes("/dispatches"));
  assert.equal(d.length, 1);
  assert.deepEqual(d[0].body, { ref: "main", inputs: { module: "gm_moon", mode: "dry", force: "true" } });
});

test("Publish button copies the draft to the channel; non-admin is refused", async () => {
  const cq = (uid, data) => ({ callback_query: { id: "cb1", from: { id: uid }, data, message: { message_id: 55, chat: { id: 42 } } } });
  let calls = harness();
  await send(cq(42, "pub"));
  const copy = tgCalls(calls, "copyMessage")[0].body;
  assert.deepEqual(copy, { chat_id: "@chan", from_chat_id: 42, message_id: 55 });
  assert.equal(tgCalls(calls, "editMessageReplyMarkup").length, 1);
  calls = harness();
  await send(cq(7, "pub"));
  assert.equal(tgCalls(calls, "copyMessage").length, 0);
  assert.equal(tgCalls(calls, "answerCallbackQuery")[0].body.show_alert, true);
  calls = harness();
  await send(cq(42, "skip"));
  assert.equal(tgCalls(calls, "copyMessage").length, 0);
});
