from gitnolo import edition, updater


def test_newer():
    assert updater.newer("0.6.3", "0.6.2") and updater.newer("0.10.0", "0.9.9")
    assert not updater.newer("0.6.2", "0.6.2") and not updater.newer("0.6.1", "0.6.2")
    assert not updater.newer("junk", "0.6.2")


def test_notice(tmp_path, monkeypatch):
    import json, time
    monkeypatch.setattr(edition, "EDITION", "community")
    monkeypatch.setattr(updater, "CACHE", str(tmp_path / "u.json"))
    monkeypatch.setattr(updater, "_refresh", lambda: None)
    (tmp_path / "u.json").write_text(json.dumps({"checked": time.time(), "latest": "99.0.0"}))
    assert "99.0.0 available" in updater.notice(True)
    assert updater.notice(False) is None
    monkeypatch.setenv("GITNOLO_NO_UPDATE_CHECK", "1")
    assert updater.notice(True) is None
    monkeypatch.delenv("GITNOLO_NO_UPDATE_CHECK")
    monkeypatch.setattr(edition, "EDITION", "personal")
    assert updater.notice(True) is None
