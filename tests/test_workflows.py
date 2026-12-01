import re
import yaml
from engine.config import ROOT
from engine.jobs import JOBS
from engine.modules import REGISTRY


def wf(name):
    return yaml.safe_load((ROOT / ".github/workflows" / name).read_text(encoding="utf-8"))


def test_every_cron_maps_to_a_real_module():
    d = wf("post.yml")
    crons = {c["cron"] for c in d[True]["schedule"]}          # PyYAML parses the key `on` as True
    script = next(s["run"] for s in d["jobs"]["post"]["steps"] if s.get("name") == "Pick module")
    mapping = dict(re.findall(r'"([^"]+)"\)\s+M=(\w+);;', script))
    assert crons == set(mapping), crons ^ set(mapping)
    for m in mapping.values():
        assert m in REGISTRY or m in JOBS, m


def test_dispatch_choices_cover_every_module_and_job():
    d = wf("post.yml")
    options = set(d[True]["workflow_dispatch"]["inputs"]["module"]["options"])
    assert options == set(REGISTRY) | set(JOBS)


def test_state_files_committed_by_workflows_exist_in_code():
    from engine import state
    assert {"state", "signals", "alerts", "analytics", "tuning", "strategies", "backtest"} <= set(state.DEFAULTS)
