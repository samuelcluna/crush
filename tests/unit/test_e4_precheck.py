"""Pré-checagem do E4 com avisos que não afetam o posicionamento (sessão 2026-11-27).

Volumes de rede de 1000 IOPS geram BLUESTORE_SLOW_OP_ALERT, que fica ativo por um tempo depois das
operações lentas. Ele é tolerado por nome e registrado; qualquer outro aviso continua abortando.
"""

import json

import pytest

from crushrepro.e4 import run


class R:
    def __init__(self, status, checks):
        self.status = status
        self.checks = checks

    def run(self, command, timeout_s=600):
        if " -s -f json" in command:
            return json.dumps({"health": {"status": self.status, "checks": self.checks},
                               "pgmap": {"pgs_by_state": [{"state_name": "active+clean", "count": 129}]}})
        if "balancer status" in command:
            return json.dumps({"active": False})
        if "osd dump" in command:
            return json.dumps({"epoch": 1, "pg_upmap": [], "pg_upmap_items": [], "pg_upmap_primaries": [],
                               "pg_temp": []})
        raise AssertionError(command)


SLOW = {"BLUESTORE_SLOW_OP_ALERT": {"severity": "HEALTH_WARN",
                                    "summary": {"message": "2 OSD(s) experiencing slow operations in BlueStore"}}}


def test_slow_op_alert_is_tolerated_and_reported():
    assert run.precheck(R("HEALTH_WARN", SLOW)) == ["BLUESTORE_SLOW_OP_ALERT"]
    assert run.precheck(R("HEALTH_OK", {})) == []


@pytest.mark.parametrize("check", ["OSD_DOWN", "PG_DEGRADED", "POOL_APP_NOT_ENABLED"])
def test_other_warnings_still_abort(check):
    checks = {**SLOW, check: {"severity": "HEALTH_WARN", "summary": {"message": "x"}}}
    with pytest.raises(run.E4ActionError, match=check):
        run.precheck(R("HEALTH_WARN", checks))


def test_health_err_aborts_even_if_only_tolerated_checks():
    with pytest.raises(run.E4ActionError):
        run.precheck(R("HEALTH_ERR", SLOW))
