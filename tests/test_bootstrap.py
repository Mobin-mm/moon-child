import json
import pathlib
import shutil
import subprocess
import pytest
import bootstrap as B


# ------------------------------------------------------------------ pure helpers
def test_admin_id_detected_from_private_start_only():
    ups = [{"update_id": 1, "message": {"chat": {"type": "group", "id": 5}, "from": {"id": 9, "is_bot": False}}},
           {"update_id": 2, "message": {"chat": {"type": "private", "id": 77}, "from": {"id": 77, "is_bot": False}, "text": "/start"}}]
    assert B.admin_id_from_updates(ups) == 77
    assert B.admin_id_from_updates([]) is None
    assert B.admin_id_from_updates([{"message": {"chat": {"type": "private"}, "from": {"id": 1, "is_bot": True}}}]) is None


def test_pick_gemini_model():
    gm = lambda n: {"name": f"models/{n}", "supportedGenerationMethods": ["generateContent"]}
    assert B.pick_gemini_model([gm("gemini-2.0-flash"), gm("gemini-2.5-flash")]) == "gemini-2.5-flash"
    assert B.pick_gemini_model([gm("gemini-3-flash"), gm("gemini-3-flash-lite"), gm("gemini-3-flash-preview"), gm("gemini-3-pro")]) == "gemini-3-flash"
    assert B.pick_gemini_model([gm("gemini-pro")]) is None
    assert B.pick_gemini_model([{"name": "models/x-flash", "supportedGenerationMethods": ["embedContent"]}]) is None


def test_patch_wrangler_toml_on_the_real_file():
    text = (B.ROOT / "worker/wrangler.toml").read_text(encoding="utf-8")
    out = B.patch_wrangler_toml(text, "-1001234", "555", "me/moon-child")
    assert 'CHANNEL_ID = "-1001234"' in out and 'ADMIN_ID = "555"' in out and 'REPO = "me/moon-child"' in out
    assert 'raw.githubusercontent.com/me/moon-child/main/state/public.json' in out
    with pytest.raises(B.SetupError):
        B.patch_wrangler_toml("nothing here", "a", "b", "c/d")


def test_parse_deploy_url():
    nd = "\n".join([json.dumps({"type": "wrangler-session"}),
                    json.dumps({"type": "deploy", "targets": ["https://moonchild-bot.me.workers.dev"]})])
    assert B.parse_deploy_url(nd) == "https://moonchild-bot.me.workers.dev"
    assert B.parse_deploy_url("Published at https://x.y.workers.dev/ ok") == "https://x.y.workers.dev"
    assert B.parse_deploy_url("") is None


def test_slug_and_scopes():
    assert B.slug_from_remote("https://github.com/me/moon-child.git\n") == "me/moon-child"
    assert B.slug_from_remote("git@github.com:me/moon-child.git") == "me/moon-child"
    assert B.slug_from_remote("") is None
    assert B.scopes_include_workflow("  - Token scopes: 'gist', 'read:org', 'repo', 'workflow'")
    assert not B.scopes_include_workflow("  - Token scopes: 'gist', 'read:org', 'repo'")
    assert not B.scopes_include_workflow("no scopes line")


# ------------------------------------------------------------------ control flow with fakes
class FakeSh:
    def __init__(self, scripted=None):
        self.calls, self.scripted = [], scripted or {}

    def __call__(self, cmd, *, cwd=None, input=None, check=True, capture=True, env=None):
        self.calls.append({"cmd": cmd, "input": input, "cwd": cwd, "env": env})
        key = " ".join(cmd[:3])
        for k, v in self.scripted.items():
            if key.startswith(k):
                rc, out = v(cmd, env) if callable(v) else v
                return subprocess.CompletedProcess(cmd, rc, out, "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def cmds(self):
        return [" ".join(c["cmd"]) for c in self.calls]


@pytest.fixture
def S(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "STATE_FILE", tmp_path / "state.json")
    monkeypatch.setattr(B.time, "sleep", lambda *_: None)
    return {"token": "123:SECRET-TOKEN", "bot_username": "mybot", "bot_id": 1, "channel_id": "-1001", "channel_username": "moonch",
            "admin_id": "555", "gemini": "AIza-SECRET", "gemini_model": "gemini-2.5-flash", "groq": "", "openrouter": "or-SECRET"}


def test_collect_inputs_full_flow(S, monkeypatch):
    fresh = {}
    answers = iter(["123:SECRET-TOKEN", "@moonch", "AIza-SECRET", "", ""])
    monkeypatch.setattr(B, "ask", lambda *a, **k: next(answers))
    monkeypatch.setattr(B, "gemini_check", lambda key, model: "gemini-2.5-flash")

    def fake_tg(token, method, **p):
        return {"getMe": {"username": "mybot", "id": 1},
                "getChat": {"id": -1001, "type": "channel", "username": "moonch", "title": "Moon"},
                "getChatMember": {"status": "administrator", "can_post_messages": True},
                "deleteWebhook": True,
                "getUpdates": [{"update_id": 9, "message": {"chat": {"type": "private"}, "from": {"id": 4242, "is_bot": False}}}]}[method]
    monkeypatch.setattr(B, "tg", fake_tg)
    B.collect_inputs(fresh)
    assert fresh["admin_id"] == "4242" and fresh["channel_id"] == "-1001" and fresh["bot_username"] == "mybot"
    assert fresh["gemini_model"] == "gemini-2.5-flash" and "groq" in fresh


def test_collect_inputs_waits_until_bot_is_admin(S, monkeypatch):
    seq = iter([{"status": "member"}, {"status": "administrator", "can_post_messages": True}])
    monkeypatch.setattr(B, "tg", lambda t, m, **p: next(seq) if m == "getChatMember" else {})
    monkeypatch.setattr("builtins.input", lambda *_: "")
    S.pop("admin_id"); S.pop("gemini"); S["groq"] = ""
    monkeypatch.setattr(B, "tg", lambda t, m, **p: (next(seq) if m == "getChatMember" else
                        [{"update_id": 1, "message": {"chat": {"type": "private"}, "from": {"id": 9, "is_bot": False}}}] if m == "getUpdates" else {}))
    answers = iter(["KEY"])
    monkeypatch.setattr(B, "ask", lambda *a, **k: next(answers))
    monkeypatch.setattr(B, "gemini_check", lambda k, m: "gemini-2.5-flash")
    B.collect_inputs(S)
    assert S["admin_id"] == "9"


def test_github_step_commands_and_secret_hygiene(S, monkeypatch):
    fake = FakeSh({"gh auth status": (0, "  - Token scopes: 'repo', 'workflow'"),
                   "gh api user": (0, "me"),
                   "git config user.email": (0, "me@x"),
                   "git ls-files --error-unmatch": (1, ""),
                   "git diff --cached": (1, ""),
                   "gh repo view": (1, "")})
    monkeypatch.setattr(B, "sh", fake)
    repo = B.step_github(S)
    assert repo == "me/moon-child"
    cmds = fake.cmds()
    assert any(c.startswith("gh repo create me/moon-child --public") and "--push" in c for c in cmds)
    assert any("default_workflow_permissions=write" in c for c in cmds)
    # secrets go through stdin, never through the command line
    for call in fake.calls:
        if call["cmd"][:3] == ["gh", "secret", "set"]:
            assert call["input"] and call["input"] not in " ".join(call["cmd"])
    assert {c["cmd"][3] for c in fake.calls if c["cmd"][:3] == ["gh", "secret", "set"]} == {
        "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHANNEL_ID", "TELEGRAM_ADMIN_CHAT_ID", "GEMINI_API_KEY", "OPENROUTER_API_KEY"}
    vars_set = {c["cmd"][3]: c["cmd"][-1] for c in fake.calls if c["cmd"][:3] == ["gh", "variable", "set"]}
    assert vars_set["MODE"] == "review" and vars_set["PAUSED"] == "false" and vars_set["TELEGRAM_CHANNEL_USERNAME"] == "moonch"
    assert all("SECRET" not in c for c in cmds)


def test_github_step_refuses_to_commit_the_secrets_file(S, monkeypatch):
    fake = FakeSh({"gh auth status": (0, "Token scopes: 'repo', 'workflow'"), "gh api user": (0, "me"),
                   "git config user.email": (0, "e"), "git ls-files --error-unmatch": (0, ".setup_state.json")})
    monkeypatch.setattr(B, "sh", fake)
    with pytest.raises(B.SetupError, match="Safety stop"):
        B.step_github(S)
    assert not any(c.startswith("gh repo create") for c in fake.cmds())


def test_github_login_when_not_authenticated(S, monkeypatch):
    fake = FakeSh({"gh auth status": (1, "not logged in"), "gh api user": (0, "me"), "git config user.email": (0, "e"),
                   "git ls-files --error-unmatch": (1, ""), "git diff --cached": (0, ""), "gh repo view": (0, "")})
    monkeypatch.setattr(B, "sh", fake)
    B.step_github(S)
    assert any(c.startswith("gh auth login") and "--scopes repo,workflow" in c for c in fake.cmds())
    assert any(c.startswith("git push -u origin main") for c in fake.cmds())          # existing repo path


def test_worker_step(S, tmp_path, monkeypatch):
    shutil.copytree(B.ROOT / "worker", tmp_path / "worker", ignore=shutil.ignore_patterns("node_modules"))
    monkeypatch.setattr(B, "ROOT", tmp_path)

    def deploy(cmd, env):
        pathlib.Path(env["WRANGLER_OUTPUT_FILE_PATH"]).write_text(json.dumps({"type": "deploy", "targets": ["https://moonchild-bot.me.workers.dev"]}))
        return 0, ""
    fake = FakeSh({"npx --yes wrangler": lambda cmd, env: (deploy(cmd, env) if "deploy" in cmd else (0, "You are not authenticated" if "whoami" in cmd else "")),
                   "gh auth token": (0, "gho_cli_token")})
    monkeypatch.setattr(B, "sh", fake)
    monkeypatch.setattr(B, "ask", lambda *a, **k: "")                  # reuse the gh login token
    tgc = []
    monkeypatch.setattr(B, "tg", lambda t, m, **p: tgc.append((m, p)) or True)
    class R:  text = "moonchild ok"
    monkeypatch.setattr(B.requests, "get", lambda *a, **k: R())
    B.step_worker(S, "me/moon-child")
    toml = (tmp_path / "worker/wrangler.toml").read_text()
    assert 'ADMIN_ID = "555"' in toml and 'REPO = "me/moon-child"' in toml
    puts = {c["cmd"][-1]: c["input"] for c in fake.calls if c["cmd"][:4] == ["npx", "--yes", "wrangler", "secret"]}
    assert puts["BOT_TOKEN"] == "123:SECRET-TOKEN" and puts["GITHUB_TOKEN"] == "gho_cli_token" and len(puts["WEBHOOK_SECRET"]) >= 20
    assert any(c.endswith("wrangler login") for c in fake.cmds())
    hook = dict(tgc)["setWebhook"]
    assert hook["url"] == "https://moonchild-bot.me.workers.dev/webhook" and hook["secret_token"] == puts["WEBHOOK_SECRET"]
    assert "setMyCommands" in dict(tgc) and S["worker_url"].endswith("workers.dev")


def test_dispatch_and_watch(monkeypatch):
    from datetime import datetime, timedelta, timezone
    monkeypatch.setattr(B.time, "sleep", lambda *_: None)
    created = (datetime.now(timezone.utc) + timedelta(seconds=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    fake = FakeSh({"gh run list": (0, json.dumps([{"databaseId": 99, "createdAt": created}])),
                   "gh run watch": (0, "")})
    monkeypatch.setattr(B, "sh", fake)
    assert B.dispatch_and_watch("me/moon-child", "post.yml", module="gm_moon", mode="review") is True
    run_cmd = next(c for c in fake.cmds() if c.startswith("gh workflow run"))
    assert "-f module=gm_moon" in run_cmd and "-f mode=review" in run_cmd


def test_go_live_requires_typing_live(monkeypatch):
    fake = FakeSh({"git remote get-url": (0, "https://github.com/me/moon-child.git")})
    monkeypatch.setattr(B, "sh", fake)
    monkeypatch.setattr("builtins.input", lambda *_: "yes")
    B.go_live()
    assert not any("variable set" in c for c in fake.cmds())
    monkeypatch.setattr("builtins.input", lambda *_: "LIVE")
    B.go_live()
    sets = [c for c in fake.cmds() if c.startswith("gh variable set")]
    assert any("MODE" in c and c.endswith("live") for c in sets) and any("PAUSED" in c and c.endswith("false") for c in sets)


def test_preflight_lists_exact_install_commands(monkeypatch, capsys):
    monkeypatch.setattr(B.shutil, "which", lambda t: None if t == "gh" else "/bin/" + t)
    monkeypatch.setattr(B, "OS", "Windows")
    with pytest.raises(B.SetupError, match="CLOSE and REOPEN"):
        B.preflight()
    assert "winget install --id GitHub.cli -e" in capsys.readouterr().out


# ------------------------------------------------------------------ diagnose
def test_cron_matching_and_schedule_table():
    from datetime import datetime, timezone
    assert B.cron_matches("30 4 * * *", datetime(2026, 12, 2, 4, 30, tzinfo=timezone.utc))
    assert not B.cron_matches("30 4 * * *", datetime(2026, 12, 2, 4, 31, tzinfo=timezone.utc))
    assert B.cron_matches("*/15 * * * *", datetime(2026, 12, 2, 7, 45, tzinfo=timezone.utc))
    assert B.cron_matches("10 5 * * 1", datetime(2026, 11, 30, 5, 10, tzinfo=timezone.utc))        # a Monday
    assert not B.cron_matches("10 5 * * 1", datetime(2026, 12, 1, 5, 10, tzinfo=timezone.utc))     # Tuesday
    assert B.cron_matches("20 17 * * 0", datetime(2026, 11, 29, 17, 20, tzinfo=timezone.utc))      # Sunday
    table = B.schedule_table()
    assert table["30 4 * * *"] == "gm_moon" and len(table) == 14


def test_next_posts_shows_gm_moon_at_0800_tehran():
    from datetime import datetime, timezone
    posts = B.next_posts(datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc), hours=24)
    gm = [t for t, m in posts if m == "gm_moon"]
    assert len(gm) == 1 and gm[0].astimezone(B.TEHRAN).strftime("%H:%M") == "08:00"


def test_summarize_runs_explains_missing_schedule_and_failures():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    assert "NOT triggered any scheduled run" in " ".join(B.summarize_runs([{"event": "workflow_dispatch", "createdAt": "2026-12-02T08:00:00Z"}], now))
    ok = B.summarize_runs([{"event": "schedule", "createdAt": "2026-12-02T04:35:00Z", "conclusion": "failure"}], now)
    assert any("Last scheduled run: 2026-12-02 08:05 Tehran" in l for l in ok) and any("FAILED" in l for l in ok)


def test_diagnose_flags_review_mode(monkeypatch, capsys):
    fake = FakeSh({"git remote get-url": (0, "https://github.com/me/moon-child.git"),
                   "gh variable list": (0, "MODE\treview\t2026-12-01\nPAUSED\tfalse\t2026-12-01"),
                   "gh workflow list": (0, "moon-child-post\tactive\t1"),
                   "gh run list": (0, "[]")})
    monkeypatch.setattr(B, "sh", fake)
    B.diagnose()
    out = capsys.readouterr().out
    assert "REVIEW MODE" in out and "Tap Publish" in out or "tap Publish" in out
    assert "gm_moon" in out and "Tehran" in out
