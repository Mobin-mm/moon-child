import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as L from "../src/logic.js";

const DATA = JSON.parse(readFileSync(new URL("../src/data.json", import.meta.url), "utf8"));
const close = (a, b, eps = 1e-6) => assert.ok(Math.abs(a - b) < eps, `${a} !~ ${b}`);

test("Persian digits and separators parse", () => {
  assert.equal(L.num("۱۲۳٫۵"), 123.5);
  assert.equal(L.num("۶۷,۰۰۰"), 67000);
  assert.equal(L.num("$1,000"), 1000);
  assert.ok(Number.isNaN(L.num("abc")));
  assert.ok(Number.isNaN(L.num("")));
});

test("command parsing", () => {
  assert.deepEqual(L.parseCommand("/calc@MoonBot size 1000 1 67000 65000"), { cmd: "calc", args: ["size", "1000", "1", "67000", "65000"] });
  assert.equal(L.parseCommand("hello"), null);
});

test("position size matches the Moon School worked example", () => {
  const r = L.calcSize(1000, 1, 100, 95);         // lesson: 1000 capital, 1% risk, 5% stop -> 200 position
  close(r.riskAmount, 10); close(r.value, 200); close(r.stopPct, 5); assert.equal(r.needsLeverage, false);
  assert.equal(r.side, "long");
});

test("size flags leverage need and rejects bad input", () => {
  assert.equal(L.calcSize(1000, 5, 100, 99).needsLeverage, true);
  assert.equal(L.calcSize(1000, 1, 100, 100).error, "same_price");
  assert.equal(L.calcSize(-5, 1, 100, 99).error, "bad_input");
  assert.equal(L.calcSize(1000, 150, 100, 90).error, "bad_input");
});

test("short side sizing", () => {
  const r = L.calcSize(1000, 1, 100, 105);
  assert.equal(r.side, "short"); close(r.value, 200);
});

test("risk/reward long, short and wrong-side target", () => {
  close(L.calcRR(100, 95, 110).rr, 2);
  close(L.calcRR(100, 105, 90).rr, 2);
  assert.equal(L.calcRR(100, 95, 90).wrongSide, true);
});

test("pnl includes round-trip fees", () => {
  const r = L.calcPnl(100, 110, 1000, 0.1);       // 10 units, gross 100, fees (1000+1100)*0.1% = 2.1
  close(r.gross, 100); close(r.fees, 2.1); close(r.net, 97.9);
});

test("liquidation estimate", () => {
  const long = L.calcLiq(100, 10, "long"); close(long.liq, 100 * (1 - 0.1 + 0.005));
  const short = L.calcLiq(100, 10, "short"); close(short.liq, 100 * (1 + 0.1 - 0.005));
  assert.equal(L.calcLiq(100, 0.5).error, "bad_input");
});

test("glossary lookup by Persian title, English term, partial", () => {
  assert.equal(L.defineLookup(DATA, "حد ضرر").term, "Stop Loss");
  assert.equal(L.defineLookup(DATA, "stop loss").title, "حد ضرر");
  assert.equal(L.defineLookup(DATA, "RSI").title, "شاخص قدرت نسبی");
  assert.equal(L.defineLookup(DATA, "xyzzy"), null);
  assert.equal(L.defineLookup(DATA, "a"), null);
});

test("formatters produce Persian text with LTR code spans", () => {
  const t = L.formatSize(L.calcSize(1000, 1, 100, 95));
  assert.match(t, /حجم معامله/); assert.match(t, /<code>\$10<\/code>/); assert.match(t, /<code>\$200<\/code>/);
  assert.match(L.formatSize({ error: "bad_input" }), /ورودی نامعتبره/);
  assert.match(L.formatSignals({ open: [], stats_30d: { trades: 0 } }), /ستاپ بازی نداریم/);
  assert.match(L.formatLevels("BTC", null), /سطحی ثبت نشده/);
});

test("runnable modules list covers every content module and job", () => {
  for (const m of ["gm_moon", "moon_tea", "receipts", "scan", "backtest", "weekly_report"]) assert.ok(L.ALL_RUNNABLE.includes(m), m);
});
