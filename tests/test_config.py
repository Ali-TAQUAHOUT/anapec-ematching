import json

import pytest

from ematching.config import ConfigError, Settings, load_weights, parse_api_keys
from ematching.scoring import DEFAULT_WEIGHTS


def test_parse_api_keys():
    assert parse_api_keys("a:reader, b:admin") == {"a": "reader", "b": "admin"}


@pytest.mark.parametrize("raw", ["a:chef", "sansrole", ":admin"])
def test_parse_api_keys_rejects_invalid_entries(raw):
    with pytest.raises(ConfigError):
        parse_api_keys(raw)


def test_dev_environment_has_demo_keys(monkeypatch):
    monkeypatch.delenv("EMATCHING_API_KEYS", raising=False)
    monkeypatch.setenv("EMATCHING_ENV", "dev")
    assert "dev-admin" in Settings.from_env().api_keys


def test_production_requires_explicit_keys(monkeypatch):
    monkeypatch.delenv("EMATCHING_API_KEYS", raising=False)
    monkeypatch.setenv("EMATCHING_ENV", "prod")
    with pytest.raises(ConfigError, match="obligatoire"):
        Settings.from_env()


def test_production_with_keys(monkeypatch):
    monkeypatch.setenv("EMATCHING_ENV", "prod")
    monkeypatch.setenv("EMATCHING_API_KEYS", "k1:counselor")
    assert Settings.from_env().api_keys == {"k1": "counselor"}


def test_load_weights_from_file_or_default(tmp_path):
    assert load_weights(None) == DEFAULT_WEIGHTS
    assert load_weights(str(tmp_path / "absent.json")) == DEFAULT_WEIGHTS
    path = tmp_path / "w.json"
    path.write_text(json.dumps({"weights": {"coverage": 1.0}}))
    assert load_weights(str(path)).coverage == 1.0
    path.write_text(json.dumps({"coverage": 0.5, "level": 0.5}))
    assert load_weights(str(path)).level == 0.5
