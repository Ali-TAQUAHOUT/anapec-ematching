"""Plan JMeter et décision automatique sur les performances."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

import check_results
import make_plan
from conftest import READER


def write_jtl(path, times, failures=0):
    lines = ["elapsed,success"]
    lines += [f"{t},{'false' if i < failures else 'true'}" for i, t in enumerate(times)]
    path.write_text("\n".join(lines) + "\n")
    return str(path)


def test_accepts_fast_results(tmp_path):
    assert check_results.main([write_jtl(tmp_path / "r.jtl", [20] * 100)]) == 0


def test_blocks_slow_results(tmp_path, capsys):
    times = [20] * 90 + [900] * 10
    assert check_results.main([write_jtl(tmp_path / "r.jtl", times)]) == 1
    assert "P95 900 ms" in capsys.readouterr().err


def test_blocks_errors(tmp_path):
    path = write_jtl(tmp_path / "r.jtl", [20] * 100, failures=2)
    assert check_results.main([path]) == 1
    assert check_results.main([path, "--max-error-rate", "0.05"]) == 0


def test_empty_results_are_refused():
    with pytest.raises(ValueError, match="Aucun"):
        check_results.summarize([])


def test_committed_plan_is_up_to_date():
    body = json.dumps(make_plan.payload(), ensure_ascii=False, indent=2)
    committed = (make_plan.HERE / "test.jmx").read_text(encoding="utf-8")
    assert committed == make_plan.build_plan(body)
    assert ET.fromstring(committed).tag == "jmeterTestPlan"  # noqa: S314


def test_payload_is_accepted_by_the_api(client):
    response = client.post("/predict", json=make_plan.payload(), headers=READER)
    assert response.status_code == 200
