import pytest

from ematching.monitoring import MetricsRegistry, drift_status, percentile, psi


def test_psi_is_zero_for_identical_distributions():
    values = [i / 100 for i in range(100)]
    assert psi(values, values) == pytest.approx(0.0, abs=1e-9)


def test_psi_detects_a_shift():
    reference = [i / 100 for i in range(100)]
    shifted = [0.9 + i / 1000 for i in range(100)]
    assert psi(reference, shifted) > 0.25


def test_psi_requires_data():
    with pytest.raises(ValueError, match="non vides"):
        psi([], [0.5])


@pytest.mark.parametrize(
    ("value", "status"), [(0.01, "stable"), (0.15, "warning"), (0.4, "alert")]
)
def test_drift_status(value, status):
    assert drift_status(value) == status


def test_percentile():
    assert percentile([], 95) == 0.0
    assert percentile([1, 2, 3, 4, 5], 50) == 3
    assert percentile([1, 2, 3, 4, 5], 95) == 5


def test_registry_counts_latency_and_errors():
    registry = MetricsRegistry()
    registry.record("GET /x", 0.010, 200)
    registry.record("GET /x", 0.030, 500)
    snap = registry.snapshot()["GET /x"]
    assert snap["count"] == 2
    assert snap["errors_5xx"] == 1
    assert snap["p95_ms"] == 30.0
    assert registry.uptime_seconds >= 0
