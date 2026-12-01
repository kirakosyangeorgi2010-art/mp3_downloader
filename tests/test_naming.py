from mp3dl.models import TrackMeta
from mp3dl.naming import safe_dirname, safe_filename


def test_safe_filename_basic():
    assert safe_filename(TrackMeta("Song", ["A", "B"])) == "A, B - Song.mp3"


def test_safe_filename_illegal_chars():
    illegal = chr(92) + '/:*?"<>|'
    name = safe_filename(TrackMeta(f"a{illegal}d", ["X"]))
    assert not set(illegal) & set(name)


def test_safe_filename_long():
    name = safe_filename(TrackMeta("x" * 400, ["A"]))
    assert len(name) <= 150 and name.endswith(".mp3")


def test_safe_filename_trailing_dot_space():
    assert safe_filename(TrackMeta("Song. ", ["A"])) == "A - Song.mp3"


def test_safe_filename_without_artist():
    assert safe_filename(TrackMeta("Song", [])) == "Song.mp3"


def test_safe_dirname_reserved_and_empty():
    assert safe_dirname("CON") == "_CON"
    assert safe_dirname("???") == "___"
    assert safe_dirname("  ..  ") == "Без названия"
