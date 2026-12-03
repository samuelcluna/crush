"""T26: checagens estáticas das roles do Ansible (AC-8.2, S-21, S-26, S-30, S-32)."""

from pathlib import Path

import pytest
import yaml

from crushrepro import config

ANSIBLE = config.REPO_ROOT / "infra" / "ansible"
ROLES = ("common", "cephadm", "bootstrap", "hosts", "osds", "lab")
CEPHADM_SHA256 = "f69e05331715f4c4e44eb223224f4fec441556031857a299b377d29993697eb4"
TASK_KEYWORDS = {"name", "when", "register", "become", "loop", "loop_control", "delegate_to", "changed_when",
                 "failed_when", "until", "retries", "delay", "vars", "args", "tags", "run_once", "no_log",
                 "environment", "ignore_errors", "notify", "block", "rescue", "always"}


def _load(path: Path):
    assert path.is_file(), f"{path} ausente"
    return yaml.safe_load(path.read_text())


def _group_vars() -> dict:
    return _load(ANSIBLE / "group_vars" / "all.yml")


def _tasks(role: str) -> list[dict]:
    return _load(ANSIBLE / "roles" / role / "tasks" / "main.yml")


def _flatten(tasks: list[dict]) -> list[dict]:
    out = []
    for task in tasks:
        if any(k in task for k in ("block", "rescue", "always")):
            for key in ("block", "rescue", "always"):
                out += _flatten(task.get(key, []))
        else:
            out.append(task)
    return out


def _module(task: dict) -> tuple[str, object]:
    modules = [k for k in task if k not in TASK_KEYWORDS]
    assert len(modules) == 1, f"tarefa sem exatamente um módulo: {task}"
    return modules[0], task[modules[0]]


def _commands(role: str) -> list[str]:
    cmds = []
    for task in _flatten(_tasks(role)):
        module, args = _module(task)
        if module == "ansible.builtin.command":
            cmds.append(args if isinstance(args, str) else args.get("cmd", ""))
    return cmds


def _index(cmds: list[str], needle: str) -> int:
    hits = [i for i, c in enumerate(cmds) if needle in c]
    assert hits, f"comando com {needle!r} ausente"
    return hits[0]


def test_group_vars_pin_image_digest_and_cephadm_release():
    gv = _group_vars()
    assert gv["ceph_image"] == config.CEPH_IMAGE
    assert gv["cephadm_url"] == "https://download.ceph.com/rpm-19.2.7/el9/noarch/cephadm"
    assert gv["container_engine"] == "podman" and gv["ansible_user"] == "ubuntu"
    assert gv["osd_memory_target"] == 1073741824
    assert (gv["pool_name"], gv["pg_num"], gv["pool_size"], gv["pool_min_size"]) == ("rbd", 128, 3, 2)


def test_cephadm_checksum_matches_verified_sha256():
    assert _group_vars()["cephadm_sha256"] == CEPHADM_SHA256
    [task] = [t for t in _flatten(_tasks("cephadm")) if _module(t)[0] == "ansible.builtin.get_url"]
    args = task["ansible.builtin.get_url"]
    assert args["url"] == "{{ cephadm_url }}" and args["checksum"] == "sha256:{{ cephadm_sha256 }}"
    assert args["dest"] == "/usr/local/sbin/cephadm"


def test_only_ansible_builtin_modules():
    for role in ROLES:
        for task in _flatten(_tasks(role)):
            module, _ = _module(task)
            assert module.startswith("ansible.builtin."), (role, module)
    plays = _load(ANSIBLE / "site.yml")
    assert [p["hosts"] for p in plays] == ["ceph", "admin"]
    assert plays[0]["roles"] == ["common", "cephadm"]
    assert plays[1]["roles"] == ["bootstrap", "hosts", "osds", "lab"]


def test_bootstrap_uses_skip_monitoring_stack_and_skip_dashboard():
    [cmd] = [c for c in _commands("bootstrap") if " bootstrap " in c]
    for flag in ("--image {{ ceph_image }}", "--mon-ip {{ private_ip }}", "--ssh-user {{ ansible_user }}",
                 "--skip-monitoring-stack", "--skip-dashboard"):
        assert flag in cmd, flag
    cmds = _commands("bootstrap")
    assert any("config set osd osd_memory_target {{ osd_memory_target }}" in c for c in cmds)
    assert any("config set global osd_pool_default_pg_autoscale_mode off" in c for c in cmds)


def test_osd_creation_order_is_fixed():
    gv = _group_vars()
    assert gv["osd_layout"] == [{"host": "node1", "device": 0}, {"host": "node1", "device": 1},
                                {"host": "node2", "device": 0}, {"host": "node2", "device": 1},
                                {"host": "node3", "device": 0}]
    assert gv["spare_osd"] == {"host": "node3", "device": 1, "id": 5}
    [layout_task] = [t for t in _flatten(_tasks("osds")) if t.get("loop") == "{{ osd_layout }}"]
    assert "orch daemon add osd" in _module(layout_task)[1]


def test_spare_osd_created_with_initial_weight_zero():
    cmds = _commands("osds")
    layout = _index(cmds, "item.host")
    weight_zero = _index(cmds, "config set osd osd_crush_initial_weight 0")
    spare = _index(cmds, "spare_osd.host")
    reset = _index(cmds, "config rm osd osd_crush_initial_weight")
    assert layout < weight_zero < spare < reset
    asserts = [t for t in _flatten(_tasks("osds")) if _module(t)[0] == "ansible.builtin.assert"]
    assert any("crush_weight == 0" in " ".join(t["ansible.builtin.assert"]["that"]) for t in asserts)


def test_lab_disables_balancer_and_autoscaler():
    cmds = _commands("lab")
    assert _index(cmds, "balancer off") < _index(cmds, "osd pool create {{ pool_name }} {{ pg_num }} {{ pg_num }} replicated")
    for needle in ("pg_autoscale_mode off", "size {{ pool_size }}", "min_size {{ pool_min_size }}",
                   "application enable {{ pool_name }} rbd", "rbd pool init {{ pool_name }}",
                   "rbd bench --io-type write --io-size 4M --io-pattern seq --io-total 5G"):
        _index(cmds, needle)
    asserts = [t for t in _flatten(_tasks("lab")) if _module(t)[0] == "ansible.builtin.assert"]
    assert any("active" in " ".join(t["ansible.builtin.assert"]["that"]) for t in asserts)
    waits = [t for t in _flatten(_tasks("lab")) if "until" in t]
    assert waits and "HEALTH_OK" in str(waits[-1]["until"]) and "active+clean" in str(waits[-1]["until"])


def test_common_enables_universe_and_selects_disks_by_size():
    tasks = _flatten(_tasks("common"))
    repo = [t for t in tasks if _module(t)[0] == "ansible.builtin.apt_repository"]
    assert repo and "universe" in repo[0]["ansible.builtin.apt_repository"]["repo"]
    assert any("lsblk -J -b" in str(_module(t)[1]) for t in tasks)
    facts = [t for t in tasks if _module(t)[0] == "ansible.builtin.set_fact" and "osd_devices" in _module(t)[1]]
    expr = facts[0]["ansible.builtin.set_fact"]["osd_devices"]
    for needle in ("osd_disk_min_bytes", "osd_disk_max_bytes", "children", "mountpoint", "fstype"):
        assert needle in expr, needle
    gv = _group_vars()
    assert gv["osd_disk_min_bytes"] <= 20 * 10**9 and gv["osd_disk_max_bytes"] >= 20 * 2**30
    asserts = [t for t in tasks if _module(t)[0] == "ansible.builtin.assert"]
    assert any("osd_devices | length == 2" in " ".join(t["ansible.builtin.assert"]["that"]) for t in asserts)
    installs = " ".join(str(_module(t)[1]) for t in tasks if _module(t)[0] == "ansible.builtin.apt")
    for pkg in ("podman", "lvm2", "chrony", "python3", "docker.io"):
        assert pkg in installs, pkg


@pytest.mark.parametrize("role", ROLES)
def test_every_task_is_named(role):
    for task in _tasks(role):
        assert task.get("name"), (role, task)
