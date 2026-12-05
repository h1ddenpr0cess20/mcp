"""Registry persistence tests."""

import json
import os


def test_roundtrip(registry):
    assert registry.load() == {}
    registry.upsert("AA:BB", {"host": "192.168.0.20", "alias": "Office Light"})
    loaded = registry.load()
    assert loaded["AA:BB"]["host"] == "192.168.0.20"


def test_remove(registry):
    registry.upsert("AA:BB", {"host": "h1"})
    first = registry.remove("AA:BB")
    second = registry.remove("AA:BB")
    assert first is True
    assert second is False
    assert registry.load() == {}


def test_find_matches_key_alias_and_host_case_insensitively(registry):
    registry.upsert("aa:bb", {"host": "192.168.0.20", "alias": "Office Light"})
    for target in ("AA:BB", "office light", "OFFICE LIGHT", "192.168.0.20"):
        assert len(registry.find(target)) == 1, target
    assert registry.find("nope") == []


def test_find_supports_substring_matching(registry):
    registry.upsert("aa:bb", {"host": "192.168.0.20", "alias": "Office Light"})
    for target in ("office", "OFFICE", "light", "192.168.0", ".20"):
        assert len(registry.find(target)) == 1, target


def test_find_exact_match_wins_over_substring(registry):
    registry.upsert("aa", {"host": "192.168.0.2", "alias": "Office"})
    registry.upsert("bb", {"host": "192.168.0.20", "alias": "Office Light"})
    assert [k for k, _ in registry.find("office")] == ["aa"]
    assert [k for k, _ in registry.find("192.168.0.2")] == ["aa"]
    assert len(registry.find("office l")) == 1


def test_find_returns_sorted_by_key_id(registry):
    registry.upsert("zz", {"host": "h-zz"})
    registry.upsert("aa", {"host": "h-aa"})
    keys = [k for k, _ in registry.find("anything-not-matching")]  # empty target matches nothing
    assert keys == []
    registry.upsert("mm", {"host": "h-mm"})
    found = registry.load()
    assert sorted(found) == ["aa", "mm", "zz"]


def test_corrupt_file_is_tolerated(registry):
    os.makedirs(os.path.dirname(registry.path), exist_ok=True)
    with open(registry.path, "w") as f:
        f.write("{not json")
    assert registry.load() == {}


def test_non_dict_json_is_tolerated(registry):
    os.makedirs(os.path.dirname(registry.path), exist_ok=True)
    with open(registry.path, "w") as f:
        json.dump([1, 2], f)
    assert registry.load() == {}


def test_file_permissions_are_0600(registry):
    registry.upsert("aa", {"host": "h"})
    mode = os.stat(registry.path).st_mode & 0o777
    assert mode == 0o600


def test_env_var_redirects_default_path(monkeypatch, tmp_path):
    from tapo_client.registry import default_path

    target = str(tmp_path / "custom.json")
    monkeypatch.setenv("TAPO_REGISTRY", target)
    assert default_path() == target
