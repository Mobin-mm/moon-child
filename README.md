# Moon Child Crypto — autopilot engine

A free, serverless engine that runs the whole Moon Child Crypto Telegram channel (Persian, hosted by the AI
character Salina): scheduled content, live alerts, confirmed news, a risk-controlled signal bot, a public
tools bot, an admin bot, analytics and a self-tuning loop. No server: GitHub Actions + Cloudflare Workers + free LLM tiers.

> Not financial advice. Nothing here can promise profit. Read **"Signals: what is and isn't guaranteed"** before going live.

## Quick start (PyCharm terminal)

Open this folder in PyCharm (File → Open), let it create the virtual environment, then in the terminal at the bottom:

```
python bootstrap.py
```

It checks your PC, installs packages, runs the tests, then asks only for secrets (bot token, Gemini key). It detects your
Telegram ID and the channel itself, creates the GitHub repo, uploads all secrets, deploys the Cloudflare Worker, connects the
Telegram webhook and runs the first test posts into your **admin chat** (review mode, nothing public).
Missing a tool? It prints the exact install command. Failed halfway? Run the same command again; it continues.

When the drafts in your admin chat look good:

```
python bootstrap.py --go-live      # start posting to the channel (asks you to type LIVE)
python bootstrap.py --pause        # kill switch on   (--resume to turn it off)
python bootstrap.py --status       # settings + recent runs
python bootstrap.py --diagnose     # why did/didn't it post? mode, recent runs, next post times (Tehran)
```

The manual steps below are the same thing done by hand; you don't need them if the script works.

## Designed image cards

Every feature is rendered as a designed image (1080 px wide, one shared look: deep-violet night sky, silver text, pink accent,
Vazirmatn Persian font, Jalali date), sent as a photo with a short caption. Rendering is pure code, so it is free and instant.

| Feature | Card |
|---|---|
| GM Moon | price rows with sparklines, Fear & Greed gauge, top/weakest mover, BTC key levels |
| Moonset | day mood, price rows, gauge, mood summary |
| The Read / Chart Crush | candlestick chart, trend / RSI / price tiles, support and resistance, invalidation |
| Moon School / Red Flag | lesson card: title, term, numbered points, example, mistake or protection |
| Moon Tea | numbered confirmed stories with source chips |
| Rekt Files | case file: what happened, what failed, lesson, source |
| Orbit | week calendar grouped by day, hot events highlighted, busy/quiet badge |
| Receipts | net R, win-rate donut, tiles, all-time strip, latest results |
| Moon Setup | price ladder (TP2 / TP1 / entry / stop), R:R, status ribbon; **re-rendered and edited in place** at TP1 / TP2 / stop / expiry |
| Moon Alert | headline, big number (+ sparkline), data rows, context note |

- Preview them all with sample data: `python scripts/preview_cards.py` (writes `out/preview/`).
- Switch cards off: `cards: enabled: false` in `config/settings.yaml` (classic text posts with tables).
- Cards need Pillow's Raqm text engine for correct Persian. GitHub's Linux runners have it. If it is missing (some Windows installs) the engine
  automatically posts the text version instead; it never draws Persian incorrectly. If any single card fails to render, only that post falls back.
- Design lives in `engine/cards/theme.py` (colors, fonts, widgets) and `engine/cards/compose.py` (one builder per feature).

## How it runs (laptop off is fine)

Nothing runs on your computer. GitHub Actions runs the schedule and Cloudflare runs the bot commands. Your laptop is only needed
for `python bootstrap.py ...`.

Default posting times (Tehran): 08:00 GM Moon, 10:35 and 19:22 Moon Tea, 12:07 Moon School, 14:53 The Read, 16:11 Chart Crush,
21:41 Moonset, 23:33 analytics; Mon 08:40 Orbit; Wed 12:50 Red Flag; Fri 12:50 Rekt Files; Sun 20:10 Receipts. Signals and alerts
are checked every 15 minutes. GitHub starts scheduled jobs a few minutes late (sometimes 20-30 min at busy times).
**In review mode (the default after setup) every post arrives in your bot chat as a draft with Publish / Skip buttons; nothing
reaches the channel until you tap Publish or run `python bootstrap.py --go-live`.** Run `python bootstrap.py --diagnose` any time.

## What it does

| Segment / job | When (Tehran) | What |
|---|---|---|
| **GM Moon** | daily 08:00 | prices (USDT), Fear & Greed, top/weakest mover, BTC key levels, short commentary |
| **Moon Tea** | daily 10:35 and 19:22 | top news, **only stories reported by 2+ outlets**, each line checked by the quality gate |
| **Moon School** | daily 12:07 | 25-lesson curriculum, rotates, no repeats |
| **The Read** | daily 14:53 | BTC 4H technical read + chart card |
| **Chart Crush** | daily 16:11 | chart of the day, rotating BTC / ETH-BTC / ETH / SOL (1D) |
| **Moonset** | daily 21:41 | evening recap |
| **Orbit** | Mon 08:40 | week ahead: high-impact US macro events (Tehran time) + your manual events |
| **Red Flag** | Wed 12:50 | scam-of-the-week from 12 seeds |
| **Rekt Files** | Fri 12:50 | post-mortem of a new incident (rekt.news), link to the source |
| **Receipts** | Sun 20:10 (+ monthly) | public signal results, wins AND losses, after fees |
| **Moon Alert** | every 15 min | volatility, key-level break, funding extremes, stablecoin depeg, multi-source hack news |
| **Moon Setup** | on a new closed 4H candle | trade signals with entry / stop / TP1 / TP2, edited live as they play out |
| analytics, weekly report, optimizer | nightly / Sun | members, views, strategy status, auto-tuning (admin chat only) |
| **Tools bot** (Worker) | on demand | `/calc size|rr|pnl|liq` `/convert` `/define` `/levels` `/signals` `/fear` `/dominance` |
| **Admin bot** (Worker) | on demand | `/pause` `/resume` `/mode` `/run` `/status` + **Publish / Skip** buttons on review drafts |

Community features (XP, leagues, moderation) were intentionally left out.

## Safety design (why autopilot is reasonable here)

1. **Numbers come from code, words from the AI.** Prices, levels, RSI, funding go in `<pre>` tables. The LLM only sees words ("کمی صعودی") and may not write digits.
2. **Quality gate** on every LLM text (`engine/gate/validator.py`): no digits (except ones present in the source seed/headlines), banned phrases (`config/banned.txt`), English words only from an allow-list and only at line start/end, length and emoji caps. Rejected text is rewritten with the reasons (3 rounds).
3. **Never unchecked text.** Market posts fall back to template sentences in Salina's voice. News, Rekt Files and Receipts **skip** instead of posting anything that failed the gate. Missing BTC data fails the job and alerts you instead of posting.
4. **Review mode is the default.** Until you set `MODE=live`, drafts go to your private admin chat with Publish / Skip buttons.
5. **Kill switch:** `/pause` from the admin bot, or set repo variable `PAUSED=true`. Failed jobs message you.
6. **Bidi-safe formatting** (`engine/gate/bidi.py`): RTL marks keep mixed Persian/English readable.

## Signals: what is and isn't guaranteed

**No strategy is "safe", and none is guaranteed to profit.** Most simple retail strategies lose after fees. What this engine gives you is *honesty and automatic risk limits*:

- Three simple, long-only **spot** strategies (EMA20 reclaim in an uptrend, Donchian breakout with volume, Bollinger/RSI bounce in a range), 4H, BTC/ETH/SOL, **no leverage advice**, suggested risk 0.5-1%.
- **One implementation of the trade rules** for the backtester and live tracking. Conservative: entry at signal close, stop assumed first if a candle touches both stop and target, gap-through-stop fills at the open, fees + slippage (0.15%/side default) charged in R.
- A unit test proves the strategies have **no look-ahead** (signals on truncated history equal signals on full history).
- **Release gate** (`engine/signals/gate.py`). A strategy posts publicly only if ALL hold: you set `publish: true` in `config/strategies.yaml`; the **out-of-sample backtest** passes (`state/backtest.json`; thresholds in the same file); **paper trading** shows enough trades/days with positive expectancy after fees; it was not auto-disabled. **Everything starts in silent paper mode.**
- **Risk gate** on every signal: min blended R:R 1.5, risk 0.5-8%, max 3 open, 1 per coin, cooldown after a loss, macro blackout around high-impact US events, stale-candle and price-drift checks.
- **Circuit breaker:** 3 straight losses or -3R in 24h pauses new signals for 24h. **Auto-disable:** rolling expectancy below -0.1R over 20 trades turns a strategy off and tells you.
- **Receipts** publishes every closed public signal, losses included, from candle data, not self-reported.

Expect that some or all strategies will **fail** the real-data backtest. That is the system working. Run the backtest on real data before deciding anything. Signal services can be regulated depending on where you and your audience are: check before publishing.

## Setup (manual alternative to bootstrap.py)

### A. Telegram + keys (10 min)
1. @BotFather → `/newbot` → token. Create the channel, add the bot as **admin who can post**. Public channel: use `@username`. Private: the `-100…` id.
2. Your numeric user id (message the bot, open `https://api.telegram.org/bot<TOKEN>/getUpdates`) = **admin chat id**.
3. Free LLM keys: Gemini (aistudio.google.com) required; Groq and OpenRouter optional fallbacks.

### B. GitHub (10 min)
1. New **public** repo (free unlimited Actions minutes; `scan.yml` runs every 15 min and would exceed the free allowance in a private repo). Push this folder.
2. Settings → Actions → General → Workflow permissions → **Read and write**.
3. Secrets: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHANNEL_ID`, `TELEGRAM_ADMIN_CHAT_ID`, `GEMINI_API_KEY` (+ optional `GROQ_API_KEY`, `OPENROUTER_API_KEY`).
   Variables (optional): `TELEGRAM_CHANNEL_USERNAME` (enables view stats for public channels), `GEMINI_MODEL`, `BACKTEST_YEARS`.
4. **Dry test:** Actions → *moon-child-post* → Run workflow → `gm_moon`, mode `dry`, read the log. Then mode `review`: the draft arrives in your admin chat.
5. **Backtest on real data:** run `backtest` (mode `review`). The result goes to your admin chat and into `state/backtest.json`.

### C. Cloudflare Worker (tools + admin bot, 10 min)
1. Edit `worker/wrangler.toml` (`CHANNEL_ID`, `ADMIN_ID`, `REPO`, `PUBLIC_STATE_URL`).
2. `cd worker && npm install && npx wrangler login`
3. `npx wrangler secret put BOT_TOKEN`, `WEBHOOK_SECRET` (any random string), `GITHUB_TOKEN` (fine-grained PAT on this repo: **Actions: read/write**, **Variables: read/write**).
4. `npx wrangler deploy` → note the `*.workers.dev` URL.
5. `BOT_TOKEN=… WEBHOOK_SECRET=… ./scripts/set_webhook.sh https://moonchild-bot.<you>.workers.dev`
6. In Telegram, message the bot: `/start`. As admin try `/status`.
   `/define` data comes from `worker/src/data.json`; regenerate with `python scripts/build_worker_data.py` after editing lessons.

### D. Going live
1. Run every segment in `review` for a few days; check Persian/English layout on iOS, Android, Desktop.
2. Set `MODE=live` (`/mode live` in the admin bot, or repo variable).
3. Signals stay silent until they pass the release gate above. Check `weekly_report` (Sundays) for each strategy's status and why.

## Operating it
- `/pause` and `/resume`, `/mode live|review`, `/run <module> [dry|review|live]`, `/status` (admin bot).
- Change behaviour without code: `config/persona.md`, `settings.yaml`, `glossary.yaml`, `banned.txt`, `strategies.yaml`, `events.yaml` (manual Orbit events, unlocks), `blackout.yaml` (manual no-signal windows), `curriculum/*.yaml`.
- Auto-disabled strategy: delete its entry in `state/strategies.json` to re-enable.
- **Self-tuning** (weekly): if a reducible segment (Moon School, Chart Crush, Moon Tea, Red Flag) gets under 60% of the average views it drops to every other day; it restores above 90%. If members fall 2% in 7 days the alert cap drops to 3/day. It only ever *reduces* automatically and tells you what it changed. Core posts are never touched.

## Tests
```bash
pip install -r requirements.txt pytest && python -m pytest -q        # 79 tests
cd worker && node --test test/logic.test.mjs test/worker.test.mjs     # 20 tests
python run.py gm_moon --offline          # print a post with sample data (also: the_read, moon_tea, scan, backtest …)
```
CI (`.github/workflows/tests.yml`) runs both on every push.

## Not verified in the build environment
The sandbox had no access to exchanges, Telegram, LLM providers, GitHub or Cloudflare. These were tested with mocks and fixtures only; expect to confirm them in your first dry/review runs:
- live responses of OKX, CoinGecko, Binance market-data, alternative.me, the news RSS feeds (URLs in `settings.yaml` may change), rekt.news RSS and the **unofficial** faireconomy calendar feed (if it fails, Orbit skips; use `events.yaml`)
- real LLM output quality in Persian and free-tier model names/limits (set `GEMINI_MODEL` if needed)
- real Telegram rendering of the Persian/English layout, `copyMessage` for the Publish button, edit/reply on signals
- the t.me/s view-count scraping (public channels only) and `getChatMemberCount`
- the GitHub Actions and Wrangler deployments themselves
- backtests on synthetic data only prove the machinery, not that any strategy makes money
- GitHub disables scheduled workflows after 60 days with no repo activity; the bot's state commits normally count, but check after a month

## Layout
```
config/        persona, settings, glossary, banned phrases, strategies, events, blackout
curriculum/    lessons.yaml (Moon School), red_flags.yaml
engine/
  data/        market (OKX), sentiment, news (RSS + clustering), calendar
  brain/       LLM router (Gemini→Groq→OpenRouter→template), buckets, fallbacks
  gate/        validator (quality gate), bidi (Persian/English)
  render/      post builder, chart cards (Pillow/Raqm for Persian)
  modules/     one file per segment
  signals/     strategies, trade rules, risk gate, backtest, live engine, setup-post rendering
  alerts.py  analytics.py  jobs.py  publisher.py  state.py
worker/        Cloudflare Worker: tools + admin bot (+ Node tests)
state/         JSON the bot commits (posts, signals, alerts, analytics, tuning, public.json)
.github/workflows/  post.yml (schedule), scan.yml (15 min), tests.yml
```
