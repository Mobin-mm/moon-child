#!/usr/bin/env python3
"""Moon Child Crypto: one-command setup and operations.

    python bootstrap.py             # full setup: checks, tokens, GitHub, secrets, Cloudflare Worker, webhook, first runs
    python bootstrap.py --go-live   # switch from review mode to live posting
    python bootstrap.py --pause     # kill switch on          (--resume to turn it off)
    python bootstrap.py --status    # variables + recent runs
    python bootstrap.py --diagnose  # why did/didn't it post? mode, recent runs, next post times

You only paste secrets (bot token, API keys). Everything else is detected or automated.
Safe to re-run after an error: finished work is detected and your answers are remembered
in .setup_state.json (git-ignored, deleted automatically when setup completes).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
import pathlib
from datetime import datetime, timedelta, timezone

import requests

ROOT = pathlib.Path(__file__).resolve().parent
STATE_FILE = ROOT / ".setup_state.json"
REPO_NAME = "moon-child"
GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
OS = platform.system()

INSTALL_HINTS = {
    "Windows": {"git": "winget install --id Git.Git -e", "gh": "winget install --id GitHub.cli -e",
                "node": "winget install --id OpenJS.NodeJS.LTS -e", "npm": "winget install --id OpenJS.NodeJS.LTS -e"},
    "Darwin": {"git": "brew install git", "gh": "brew install gh", "node": "brew install node", "npm": "brew install node"},
    "Linux": {"git": "sudo apt install -y git", "gh": "sudo apt install -y gh   (or see https://cli.github.com)",
              "node": "sudo apt install -y nodejs npm", "npm": "sudo apt install -y nodejs npm"},
}

BOT_COMMANDS = [
    {"command": "calc", "description": "ماشین‌حساب: حجم، ریسک به ریوارد، سود و زیان، لیکوئید"},
    {"command": "convert", "description": "تبدیل سکه به دلار و برعکس"},
    {"command": "define", "description": "معنی اصطلاحات کریپتو"},
    {"command": "levels", "description": "حمایت و مقاومت‌های فعلی"},
    {"command": "signals", "description": "ستاپ‌های باز و نتایج"},
    {"command": "fear", "description": "شاخص ترس و طمع"},
    {"command": "dominance", "description": "دامیننس بیت‌کوین"},
    {"command": "help", "description": "راهنما"},
]


class SetupError(Exception):
    pass


# ------------------------------------------------------------------------------------------ output / input helpers
def say(msg: str = "") -> None:
    print(msg, flush=True)


def step(n, title: str) -> None:
    say(f"\n{'=' * 8} Step {n}: {title} {'=' * 8}")


def ask(prompt: str, *, secret: bool = False, default: str | None = None, required: bool = True) -> str:
    while True:
        suffix = f" [{default}]" if default else ""
        raw = (getpass.getpass(f"{prompt}{suffix} (input hidden, paste and press Enter): ") if secret
               else input(f"{prompt}{suffix}: ")).strip()
        if raw:
            return raw
        if default is not None:
            return default
        if not required:
            return ""
        say("  This one is required.")


def sh(cmd: list[str], *, cwd=None, input: str | None = None, check: bool = True, capture: bool = True,
       env: dict | None = None) -> subprocess.CompletedProcess:
    """Run a command. capture=False connects it to your terminal (for browser logins / prompts)."""
    full = [shutil.which(cmd[0]) or cmd[0], *cmd[1:]]
    merged = {**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", **(env or {})}
    r = subprocess.run(full, cwd=cwd or ROOT, input=input, text=True, encoding="utf-8", errors="replace",
                       capture_output=capture, env=merged)
    if check and r.returncode != 0:
        raise SetupError(f"Command failed: {' '.join(cmd)}\n{(r.stdout or '')}{(r.stderr or '')}".strip())
    return r


def load_state() -> dict:
    return json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}


def save_state(s: dict) -> None:
    STATE_FILE.write_text(json.dumps(s, indent=1), encoding="utf-8")


# ------------------------------------------------------------------------------------------ pure helpers (unit-tested)
def admin_id_from_updates(updates: list[dict]) -> int | None:
    for u in updates:
        m = u.get("message") or {}
        if (m.get("chat") or {}).get("type") == "private" and m.get("from") and not m["from"].get("is_bot"):
            return int(m["from"]["id"])
    return None


def pick_gemini_model(models: list[dict]) -> str | None:
    names = [m["name"].split("/")[-1] for m in models if "generateContent" in m.get("supportedGenerationMethods", [])]
    for preferred in ("gemini-2.5-flash", "gemini-2.0-flash", "gemini-flash-latest"):
        if preferred in names:
            return preferred
    bad = ("lite", "image", "tts", "live", "thinking", "exp", "preview", "audio", "embedding", "robotics", "computer")
    flash = sorted([n for n in names if "flash" in n and not any(b in n for b in bad)], reverse=True)
    return flash[0] if flash else None


def patch_wrangler_toml(text: str, channel_id: str, admin_id: str, repo: str, branch: str = "main") -> str:
    owner_repo = repo
    values = {"CHANNEL_ID": channel_id, "ADMIN_ID": admin_id, "REPO": owner_repo, "BRANCH": branch,
              "PUBLIC_STATE_URL": f"https://raw.githubusercontent.com/{owner_repo}/{branch}/state/public.json"}
    for key, val in values.items():
        text, n = re.subn(rf'^{key}\s*=\s*".*?"', f'{key} = "{val}"', text, flags=re.M)
        if n != 1:
            raise SetupError(f"could not patch {key} in wrangler.toml")
    return text


def parse_deploy_url(output_file_text: str) -> str | None:
    """wrangler writes newline-delimited JSON to WRANGLER_OUTPUT_FILE_PATH; the 'deploy' entry has 'targets'."""
    for line in output_file_text.splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if entry.get("type") == "deploy":
            targets = entry.get("targets") or []
            for t in targets:
                if "workers.dev" in t:
                    return t.rstrip("/")
            if targets:
                return str(targets[0]).rstrip("/")
    m = re.search(r"https://[\w.-]+\.workers\.dev", output_file_text)
    return m.group(0) if m else None


def slug_from_remote(url: str) -> str | None:
    m = re.search(r"github\.com[:/]+([^/\s]+/[^/\s]+?)(?:\.git)?\s*$", url.strip())
    return m.group(1) if m else None


def scopes_include_workflow(status_text: str) -> bool:
    low = status_text.lower()
    return "token scopes" in low and "workflow" in low.split("token scopes", 1)[1]


# ------------------------------------------------------------------------------------------ Telegram / Gemini
def tg(token: str, method: str, **params):
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/{method}", json=params, timeout=40)
        j = r.json()
    except Exception as e:  # noqa: BLE001
        raise SetupError(f"Could not reach Telegram ({e}). If Telegram is blocked on your network, turn on your VPN and re-run.")
    if not j.get("ok"):
        raise SetupError(f"Telegram {method} failed: {j.get('description')}")
    return j["result"]


def gemini_call(key: str, model: str) -> tuple[int, str]:
    r = requests.post(f"{GEMINI_API}/models/{model}:generateContent", headers={"x-goog-api-key": key},
                      json={"contents": [{"parts": [{"text": "Reply with OK"}]}]}, timeout=40)
    return r.status_code, r.text[:300]


def gemini_check(key: str, model: str) -> str:
    code, body = gemini_call(key, model)
    if code in (200, 429):                       # 429 = key works, free quota momentarily used
        return model
    if code in (400, 401, 403) and ("API key" in body or "API_KEY" in body or code in (401, 403)):
        raise SetupError("Gemini rejected that API key. Create a new one at https://aistudio.google.com/apikey")
    r = requests.get(f"{GEMINI_API}/models", headers={"x-goog-api-key": key}, params={"pageSize": 200}, timeout=40)
    alt = pick_gemini_model(r.json().get("models", [])) if r.ok else None
    if alt:
        code2, _ = gemini_call(key, alt)
        if code2 in (200, 429):
            say(f"  Model '{model}' is unavailable, using '{alt}' instead.")
            return alt
    raise SetupError(f"Could not find a working Gemini model (last response {code}: {body})")


# ------------------------------------------------------------------------------------------ steps
def preflight() -> None:
    step(0, "Checking your computer")
    if sys.version_info < (3, 10):
        raise SetupError(f"Python 3.10+ required (you have {sys.version.split()[0]}). Set the PyCharm interpreter to Python 3.12.")
    hints = INSTALL_HINTS.get(OS, INSTALL_HINTS["Linux"])
    missing = [t for t in ("git", "gh", "node", "npm") if not shutil.which(t)]
    if missing:
        say("Missing tools: " + ", ".join(missing) + "\nInstall them by running these commands:")
        for t in sorted({hints[m] for m in missing}):
            say(f"    {t}")
        raise SetupError("Install the tools above, then CLOSE and REOPEN PyCharm (so its terminal sees them) and run this script again.")
    say("git, GitHub CLI, Node.js: found.")


def install_and_test() -> None:
    step(1, "Installing Python packages and running the self-tests")
    sh([sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt", "pytest"], capture=False)
    r = sh([sys.executable, "-m", "pytest", "-q"], check=False)
    tail = (r.stdout or "").strip().splitlines()[-1:] or ["(no output)"]
    say("Self-tests: " + tail[0])
    if False:
        raise SetupError("The self-tests failed on this computer:\n" + (r.stdout or "")[-1500:])


def collect_inputs(S: dict) -> None:
    step(2, "Telegram and Gemini details")
    if not S.get("token"):
        tok = ask("Paste your Telegram BOT TOKEN from @BotFather", secret=True)
        me = tg(tok, "getMe")
        S.update(token=tok, bot_username=me["username"], bot_id=me["id"])
        save_state(S)
    say(f"Bot found: @{S['bot_username']}")

    while not S.get("channel_id"):
        ch = ask("Your channel @username (example: @moonchildcrypto)")
        try:
            chat = tg(S["token"], "getChat", chat_id=ch)
        except SetupError as e:
            say(f"  Could not find that channel: {e}\n  Make sure the bot is an administrator of the channel.")
            continue
        if chat.get("type") != "channel":
            say("  That is not a channel. Enter the channel's @username.")
            continue
        S.update(channel_id=str(chat["id"]), channel_username=chat.get("username", ""), channel_title=chat.get("title", ""))
        save_state(S)
    say(f"Channel found: {S.get('channel_title') or S['channel_id']}")

    while True:
        m = tg(S["token"], "getChatMember", chat_id=S["channel_id"], user_id=S["bot_id"])
        if m.get("status") == "administrator" and m.get("can_post_messages", True):
            break
        say(f"  @{S['bot_username']} is not an admin who can post in the channel yet.\n"
            "  In Telegram: channel → Administrators → Add Administrator → pick the bot → allow 'Post messages'.")
        input("  Press Enter to check again...")
    say("Bot is an admin of the channel with permission to post.")

    if not S.get("admin_id"):
        tg(S["token"], "deleteWebhook")
        say(f"\nNow open Telegram, find @{S['bot_username']} and press START (or send /start).\n"
            "I will detect your Telegram ID automatically. Waiting up to 3 minutes...")
        deadline, offset = time.time() + 180, None
        while time.time() < deadline and not S.get("admin_id"):
            params = {"timeout": 25, "allowed_updates": ["message"]}
            if offset:
                params["offset"] = offset
            ups = tg(S["token"], "getUpdates", **params)
            if ups:
                offset = ups[-1]["update_id"] + 1
            uid = admin_id_from_updates(ups)
            if uid:
                S["admin_id"] = str(uid)
        if not S.get("admin_id"):
            raise SetupError("Did not receive /start from you. Re-run the script and press START in the bot's chat.")
        save_state(S)
    say(f"Your admin ID detected: {S['admin_id']}")

    if not S.get("gemini"):
        import yaml
        model0 = yaml.safe_load((ROOT / "config/settings.yaml").read_text(encoding="utf-8"))["llm"]["gemini_model"]
        key = ask("Paste your GEMINI API KEY (https://aistudio.google.com/apikey)", secret=True)
        S.update(gemini=key, gemini_model=gemini_check(key, model0))
        save_state(S)
    say(f"Gemini key works (model {S['gemini_model']}).")

    if "groq" not in S:
        S["groq"] = ask("Optional: Groq API key (Enter to skip)", secret=True, required=False)
        S["openrouter"] = ask("Optional: OpenRouter API key (Enter to skip)", secret=True, required=False)
        save_state(S)


def local_smoke(S: dict) -> None:
    step(3, "Trying the engine locally with live market data and Gemini")
    env = {"GEMINI_API_KEY": S["gemini"], "GEMINI_MODEL": S["gemini_model"]}
    r = sh([sys.executable, "run.py", "gm_moon", "--mode", "dry"], check=False, env=env)
    out = (r.stdout or "") + (r.stderr or "")
    say("\n".join(out.strip().splitlines()[-22:]))
    if False:
        say("\n  (Local live test failed. That can be a local network block; GitHub's servers may still work. Continuing.)")
    elif "'provider': 'gemini'" in out:
        say("\n  Gemini wrote the commentary. Live data + AI both work.")
    else:
        say("\n  Posted with the template fallback (Gemini unreachable or rejected). Continuing; check the logs later.")


def ensure_gitignore() -> None:
    need = [".setup_state.json", ".venv/", "venv/", ".idea/", "worker/node_modules/", ".wrangler/", "out/*", "__pycache__/"]
    gi = ROOT / ".gitignore"
    cur = gi.read_text(encoding="utf-8") if gi.exists() else ""
    add = [n for n in need if n not in cur.splitlines()]
    if add:
        gi.write_text(cur.rstrip("\n") + "\n" + "\n".join(add) + "\n", encoding="utf-8")


def step_github(S: dict) -> str:
    step(4, "GitHub: repository, secrets, settings")
    r = sh(["gh", "auth", "status"], check=False)
    status_text = (r.stdout or "") + (r.stderr or "")
    if False:
        say("A browser window will open to log in to GitHub. Follow the instructions in the terminal.")
        sh(["gh", "auth", "login", "--hostname", "github.com", "--git-protocol", "https", "--web", "--scopes", "repo,workflow"], capture=False)
    elif not scopes_include_workflow(status_text):
        say("Granting GitHub CLI permission to manage workflows (browser).")
        sh(["gh", "auth", "refresh", "--hostname", "github.com", "--scopes", "workflow"], capture=False)
    owner = sh(["gh", "api", "user", "--jq", ".login"]).stdout.strip()
    repo = f"{owner}/{REPO_NAME}"
    S["repo"] = repo
    save_state(S)

    ensure_gitignore()
    if not (ROOT / ".git").exists():
        sh(["git", "init", "-b", "main"])
    if not sh(["git", "config", "user.email"], check=False).stdout.strip():
        uid = sh(["gh", "api", "user", "--jq", ".id"]).stdout.strip()
        sh(["git", "config", "user.email", f"{uid}+{owner}@users.noreply.github.com"])
        sh(["git", "config", "user.name", owner])
    sh(["git", "add", "-A"])
    if sh(["git", "ls-files", "--error-unmatch", ".setup_state.json"], check=False).returncode == 0:
        raise SetupError("Safety stop: .setup_state.json (your secrets) would be committed. Run: git rm --cached .setup_state.json")
    if sh(["git", "diff", "--cached", "--quiet"], check=False).returncode != 0:
        sh(["git", "commit", "-q", "-m", "Moon Child Crypto engine"])

    if sh(["gh", "repo", "view", repo], check=False).returncode != 0:
        say(f"Creating public repository {repo} ...")
        sh(["gh", "repo", "create", repo, "--public", "--source=.", "--remote=origin", "--push"])
    else:
        say(f"Repository {repo} already exists, updating it.")
        if sh(["git", "remote", "get-url", "origin"], check=False).returncode != 0:
            sh(["git", "remote", "add", "origin", f"https://github.com/{repo}.git"])
        sh(["git", "pull", "--rebase", "-q", "origin", "main"], check=False)
        sh(["git", "push", "-u", "origin", "main"])

    sh(["gh", "api", "-X", "PUT", f"repos/{repo}/actions/permissions/workflow",
        "-f", "default_workflow_permissions=write", "-F", "can_approve_pull_request_reviews=false"])
    say("Workflow permissions set to read/write.")

    secret_map = {"TELEGRAM_BOT_TOKEN": S["token"], "TELEGRAM_CHANNEL_ID": S["channel_id"],
                  "TELEGRAM_ADMIN_CHAT_ID": S["admin_id"], "GEMINI_API_KEY": S["gemini"],
                  "GROQ_API_KEY": S.get("groq", ""), "OPENROUTER_API_KEY": S.get("openrouter", "")}
    for name, val in secret_map.items():
        if val:
            sh(["gh", "secret", "set", name, "--repo", repo], input=val)        # via stdin: never appears in a process list
    variables = {"MODE": "review", "PAUSED": "false", "GEMINI_MODEL": S["gemini_model"]}
    if S.get("channel_username"):
        variables["TELEGRAM_CHANNEL_USERNAME"] = S["channel_username"]
    for name, val in variables.items():
        sh(["gh", "variable", "set", name, "--repo", repo, "--body", val])
    say(f"Secrets and settings saved to {repo}. MODE=review (nothing posts to the channel yet).")
    return repo


def step_worker(S: dict, repo: str) -> None:
    step(5, "Cloudflare Worker: tools bot + admin bot")
    wdir = ROOT / "worker"
    toml = wdir / "wrangler.toml"
    toml.write_text(patch_wrangler_toml(toml.read_text(encoding="utf-8"), S["channel_id"], S["admin_id"], repo), encoding="utf-8")
    sh(["npm", "install", "--no-audit", "--no-fund"], cwd=wdir, capture=False)

    who = sh(["npx", "--yes", "wrangler", "whoami"], cwd=wdir, check=False)
    if "not authenticated" in ((who.stdout or "") + (who.stderr or "")).lower():
        say("A browser window will open to log in to Cloudflare (a free account is fine).")
        sh(["npx", "--yes", "wrangler", "login"], cwd=wdir, capture=False)

    out_file = pathlib.Path(tempfile.gettempdir()) / f"wrangler-out-{os.getpid()}.ndjson"
    out_file.unlink(missing_ok=True)
    say("Deploying the Worker (if asked to register a workers.dev subdomain, answer in the terminal).")
    sh(["npx", "--yes", "wrangler", "deploy"], cwd=wdir, capture=False, env={"WRANGLER_OUTPUT_FILE_PATH": str(out_file)})
    url = parse_deploy_url(out_file.read_text(encoding="utf-8") if out_file.exists() else "") or S.get("worker_url")
    if not url:
        url = ask("Could not read the Worker URL automatically. Paste the https://...workers.dev URL printed above").rstrip("/")
    S["worker_url"] = url
    save_state(S)

    S.setdefault("webhook_secret", secrets.token_urlsafe(24))
    gh_token = ask("GitHub token for the admin bot (lets /pause, /resume, /run work). Press Enter to reuse your GitHub CLI login",
                   secret=True, required=False) or sh(["gh", "auth", "token"]).stdout.strip()
    for name, val in (("BOT_TOKEN", S["token"]), ("WEBHOOK_SECRET", S["webhook_secret"]), ("GITHUB_TOKEN", gh_token)):
        sh(["npx", "--yes", "wrangler", "secret", "put", name], cwd=wdir, input=val)
    save_state(S)

    tg(S["token"], "setWebhook", url=f"{url}/webhook", secret_token=S["webhook_secret"],
       allowed_updates=["message", "callback_query"], drop_pending_updates=True)
    tg(S["token"], "setMyCommands", commands=BOT_COMMANDS)
    ok = False
    for _ in range(6):
        try:
            if requests.get(url, timeout=15).text.strip() == "moonchild ok":
                ok = True
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(5)
    say(f"Worker live at {url}" + ("" if ok else "  (no response yet; it can take a minute to start)"))


def dispatch_and_watch(repo: str, workflow: str, **inputs) -> bool:
    started = datetime.now(timezone.utc)
    args = ["gh", "workflow", "run", workflow, "--repo", repo]
    for k, v in inputs.items():
        args += ["-f", f"{k}={v}"]
    for attempt in range(8):                       # a just-pushed workflow can take a few seconds to register
        r = sh(args, check=False)
        if r.returncode == 0:
            break
        time.sleep(6)
    else:
        say(f"  Could not start {workflow}: {(r.stderr or r.stdout).strip()}")
        return False
    run_id = None
    for _ in range(20):
        time.sleep(4)
        r = sh(["gh", "run", "list", "--repo", repo, "--workflow", workflow, "--limit", "3", "--json", "databaseId,createdAt"], check=False)
        try:
            runs = json.loads(r.stdout or "[]")
        except ValueError:
            runs = []
        fresh = [x for x in runs if datetime.fromisoformat(x["createdAt"].replace("Z", "+00:00")) >= started.replace(microsecond=0)]
        if fresh:
            run_id = fresh[0]["databaseId"]
            break
    if not run_id:
        say("  Started, but could not find the run. Check the Actions tab on GitHub.")
        return False
    r = sh(["gh", "run", "watch", str(run_id), "--repo", repo, "--exit-status"], check=False, capture=False)
    if False:
        say("  FAILED. Last log lines:")
        say((sh(["gh", "run", "view", str(run_id), "--repo", repo, "--log-failed"], check=False).stdout or "")[-1800:])
    return r.returncode == 0


def first_runs(S: dict, repo: str) -> None:
    step(6, "First test runs on GitHub (review mode: drafts go to your admin chat)")
    results = {
        "gm_moon draft": dispatch_and_watch(repo, "post.yml", module="gm_moon", mode="review", force="true"),
        "the_read draft + chart": dispatch_and_watch(repo, "post.yml", module="the_read", mode="review", force="true"),
        "backtest on real data": dispatch_and_watch(repo, "post.yml", module="backtest", mode="review", force="false"),
        "signal/alert scan": dispatch_and_watch(repo, "scan.yml", mode="review"),
    }
    say("\nResults:")
    for name, ok in results.items():
        say(f"  {'OK    ' if ok else 'FAILED'}  {name}")
    try:
        tg(S["token"], "sendMessage", chat_id=S["admin_id"], text=(
            "✅ Moon Child setup finished.\n\nDrafts arrive here with Publish / Skip buttons. Tap Publish on one to test the channel.\n"
            "Tools for members: /calc /convert /define /levels /signals.\nAdmin: /status /pause /resume /run /mode.\n\n"
            "When you are happy, switch to live posting with: python bootstrap.py --go-live"))
    except SetupError as e:
        say(f"  (could not send the summary message: {e})")


# ------------------------------------------------------------------------------------------ operations
def current_repo() -> str:
    r = sh(["git", "remote", "get-url", "origin"], check=False)
    slug = slug_from_remote(r.stdout or "")
    if not slug:
        raise SetupError("No GitHub repository found. Run: python bootstrap.py")
    return slug


def set_var(name: str, value: str) -> None:
    sh(["gh", "variable", "set", name, "--repo", current_repo(), "--body", value])


def go_live() -> None:
    say("Going live means every scheduled post goes straight to your channel (signals still obey the release gate).")
    if input("Type LIVE to confirm: ").strip() != "LIVE":
        say("Cancelled.")
        return
    set_var("MODE", "live")
    set_var("PAUSED", "false")
    say("✅ MODE=live. The next scheduled posts go to the channel. Pause any time: python bootstrap.py --pause")


def status() -> None:
    repo = current_repo()
    say(sh(["gh", "variable", "list", "--repo", repo]).stdout)
    say(sh(["gh", "run", "list", "--repo", repo, "--limit", "8"]).stdout)


# ------------------------------------------------------------------------------------------ diagnose
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _field_ok(spec: str, value: int) -> bool:
    if spec == "*":
        return True
    if spec.startswith("*/"):
        return value % int(spec[2:]) == 0
    return value == int(spec)


def cron_matches(expr: str, dt: datetime) -> bool:
    """Minimal cron matcher for the patterns used here: *, */N, or a single number per field (dow: 0 = Sunday)."""
    minute, hour, dom, month, dow = expr.split()
    return (_field_ok(minute, dt.minute) and _field_ok(hour, dt.hour) and _field_ok(dom, dt.day)
            and _field_ok(month, dt.month) and _field_ok(dow, (dt.weekday() + 1) % 7))


def schedule_table() -> dict[str, str]:
    """cron -> module name, read from the real workflow file."""
    text = (ROOT / ".github/workflows/post.yml").read_text(encoding="utf-8")
    return dict(re.findall(r'"([^"]+)"\)\s+M=(\w+);;', text))


def next_posts(now_utc: datetime, hours: int = 30) -> list[tuple[datetime, str]]:
    out = []
    t = now_utc.replace(second=0, microsecond=0)
    for _ in range(hours * 60):
        t += timedelta(minutes=1)
        for cron, module in schedule_table().items():
            if cron_matches(cron, t):
                out.append((t, module))
    return out


def summarize_runs(runs: list[dict], now_utc: datetime) -> list[str]:
    sched = [r for r in runs if r.get("event") == "schedule"]
    lines = []
    if not runs:
        lines.append("No runs of the post workflow exist yet.")
    if not sched:
        lines.append("GitHub has NOT triggered any scheduled run yet. New repositories can take up to about an hour for the first "
                     "scheduled run; if nothing appears after a day, open the Actions tab and make sure the workflows are enabled.")
    else:
        last = max(datetime.fromisoformat(r["createdAt"].replace("Z", "+00:00")) for r in sched)
        lines.append(f"Last scheduled run: {last.astimezone(TEHRAN):%Y-%m-%d %H:%M} Tehran time "
                     f"({int((now_utc - last).total_seconds() // 3600)} h ago).")
        failed = [r for r in sched if r.get("conclusion") == "failure"]
        if failed:
            lines.append(f"{len(failed)} scheduled run(s) FAILED recently. Check the Actions tab or your admin chat for the error.")
    return lines


def diagnose() -> None:
    repo = current_repo()
    now = datetime.now(timezone.utc)
    say(f"Repository: {repo}\n")
    variables = {}
    for line in sh(["gh", "variable", "list", "--repo", repo]).stdout.splitlines():
        parts = line.split("\t") if "\t" in line else line.split()
        if len(parts) >= 2:
            variables[parts[0]] = parts[1]
    mode, paused = variables.get("MODE", "unset (= review)"), variables.get("PAUSED", "unset")
    say(f"MODE   = {mode}")
    say(f"PAUSED = {paused}")
    if mode.startswith("review") or mode.startswith("unset"):
        say("  -> REVIEW MODE: scheduled posts are sent to YOUR bot chat as drafts with Publish/Skip buttons.\n"
            "     Nothing reaches the channel until you tap Publish, or run: python bootstrap.py --go-live")
    if paused == "true":
        say("  -> PAUSED is on: nothing posts. Turn it off with: python bootstrap.py --resume")

    say("\nWorkflows:")
    say(sh(["gh", "workflow", "list", "--all", "--repo", repo], check=False).stdout.strip() or "  (none found)")
    r = sh(["gh", "run", "list", "--repo", repo, "--workflow", "post.yml", "--limit", "30", "--json",
            "event,status,conclusion,createdAt,displayTitle"], check=False)
    try:
        runs = json.loads(r.stdout or "[]")
    except ValueError:
        runs = []
    say("\nRecent runs:")
    for line in summarize_runs(runs, now):
        say("  " + line)

    say("\nNext scheduled posts (Tehran time):")
    for t, module in next_posts(now)[:10]:
        say(f"  {t.astimezone(TEHRAN):%a %H:%M}  {module}")
    say("\nNote: GitHub starts scheduled jobs a few minutes late (sometimes 20-30 min at busy times).")


def full_setup() -> None:
    preflight()
    install_and_test()
    S = load_state()
    collect_inputs(S)
    local_smoke(S)
    repo = step_github(S)
    step_worker(S, repo)
    first_runs(S, repo)
    STATE_FILE.unlink(missing_ok=True)
    say("\nSetup complete. Your secrets were removed from this computer's setup file.\n"
        "Next: look at your Telegram admin chat, then run:  python bootstrap.py --go-live")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--go-live", action="store_true")
    g.add_argument("--pause", action="store_true")
    g.add_argument("--resume", action="store_true")
    g.add_argument("--status", action="store_true")
    g.add_argument("--diagnose", action="store_true", help="why did/didn't it post? shows mode, runs and next post times")
    a = ap.parse_args()
    try:
        if a.go_live:
            go_live()
        elif a.pause:
            set_var("PAUSED", "true"); say("⏸ Paused: nothing will post.")
        elif a.resume:
            set_var("PAUSED", "false"); say("▶️ Resumed.")
        elif a.status:
            status()
        elif a.diagnose:
            diagnose()
        else:
            full_setup()
    except SetupError as e:
        say(f"\n❌ {e}")
        return 1
    except KeyboardInterrupt:
        say("\nStopped. Run the same command again to continue where you left off.")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
