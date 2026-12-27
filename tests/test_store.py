from ematching.store import Store


def test_upsert_get_page_count():
    store = Store()
    assert store.upsert("seekers", "S1", {"id": "S1"}) is True
    assert store.upsert("seekers", "S1", {"id": "S1", "x": 1}) is False
    store.upsert("seekers", "S2", {"id": "S2"})
    assert store.get("seekers", "S1") == {"id": "S1", "x": 1}
    assert store.get("seekers", "ZZ") is None
    assert store.count("seekers") == 2
    assert [d["id"] for d in store.page("seekers", 1, 1)] == ["S2"]


def test_erasure_removes_profile_and_decisions():
    store = Store()
    store.upsert("seekers", "S1", {"id": "S1"})
    store.add_decision("S1", "O1", "retenu", "", "key-1")
    assert store.delete_seeker("S1") is True
    assert store.delete_seeker("S1") is False
    assert store.count("decisions") == 0


def test_delete_offer_removes_its_decisions():
    store = Store()
    store.upsert("offers", "O1", {"id": "O1"})
    store.add_decision("S1", "O1", "a_revoir", "", "key-1")
    assert store.delete_offer("O1") is True
    assert store.decisions_for_offer("O1") == []


def test_events_and_scores_are_returned_latest_first():
    store = Store()
    store.log_event("key-1", "a")
    store.log_event("key-1", "b", "S1")
    assert [e["action"] for e in store.events(10)] == ["b", "a"]
    store.record_scores([0.1, 0.2, 0.3])
    assert store.recent_scores(2) == [0.3, 0.2]


def test_database_file_and_parent_directory_are_created(tmp_path):
    path = tmp_path / "sub" / "db.sqlite"
    Store(str(path)).upsert("offers", "O1", {"id": "O1"})
    assert path.is_file()
