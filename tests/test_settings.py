from mp3dl.settings import History, Settings


def test_settings_defaults_when_missing(tmp_path):
    s = Settings.load(tmp_path / "s.json")
    assert s.autodetect is True
    assert s.output_dir.endswith("MP3 Downloads")


def test_settings_roundtrip(tmp_path):
    s = Settings.load(tmp_path / "s.json")
    s.autodetect = False
    s.save(tmp_path / "s.json")
    assert Settings.load(tmp_path / "s.json").autodetect is False


def test_settings_corrupt_file_gives_defaults(tmp_path):
    (tmp_path / "s.json").write_text("{broken", encoding="utf-8")
    assert Settings.load(tmp_path / "s.json").autodetect is True


def test_history_roundtrip(tmp_path):
    History(tmp_path / "h.json").add("yt:x", "f.mp3")
    h = History(tmp_path / "h.json")
    assert h.contains("yt:x")
    assert h.path_of("yt:x") == "f.mp3"
    assert not h.contains("yt:y")
