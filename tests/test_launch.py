from codedna.launch import seed
from codedna.store import Store


def test_repeat_launch_keeps_the_original_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEDNA_STATE", str(tmp_path))
    seed()
    store = Store(tmp_path)
    first = store.list()
    assert [item["name"] for item in first] == ["invoice-ledger"]
    seed()
    assert store.list() == first
