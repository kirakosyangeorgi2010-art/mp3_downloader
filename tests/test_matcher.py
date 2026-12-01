from mp3dl import matcher
from mp3dl.matcher import Candidate, pick_best
from mp3dl.models import TrackMeta


def cand(title="Song", artists=("Artist",), duration=200, is_song=True, vid="a"):
    return Candidate(vid, title, list(artists), duration, "", is_song)


META = TrackMeta("Song", ["Artist"], duration_s=200)


def test_pick_best_prefers_exact():
    live = cand("Song (Live)", duration=200, vid="live")
    exact = cand(duration=201, vid="exact")
    assert pick_best(META, [live, exact]).video_id == "exact"


def test_pick_best_rejects_far_duration():
    assert pick_best(META, [cand(duration=230)]) is None


def test_pick_best_rejects_other_song():
    assert pick_best(META, [cand("Totally different", ["Nobody"])]) is None


def test_pick_best_rejects_unrequested_cover():
    assert pick_best(META, [cand("Song (Karaoke Version)", ["Karaoke Band"])]) is None


def test_pick_best_allows_remix_if_requested():
    meta = TrackMeta("Song - Remix", ["Artist"], duration_s=200)
    assert pick_best(meta, [cand("Song (Remix)")]) is not None


def test_pick_best_video_with_artist_in_title():
    video = cand("Artist - Song (Official Video)", ["ArtistVEVO"], is_song=False)
    assert pick_best(META, [video]) is not None


def test_pick_best_feat_in_spotify_title():
    meta = TrackMeta("Song (feat. Guest)", ["Artist", "Guest"], duration_s=200)
    assert pick_best(meta, [cand("Song", ["Artist"])]) is not None


def test_pick_best_cyrillic():
    meta = TrackMeta("Кукушка", ["Кино"], duration_s=400)
    assert pick_best(meta, [cand("Кукушка", ["Кино"], 400)]) is not None


def test_pick_best_empty():
    assert pick_best(META, []) is None


def test_pick_best_en_dash_video_title():
    video = cand("Artist – Song (Official Audio)", ["Somebody"], is_song=False)
    assert pick_best(META, [video]) is not None


def test_find_falls_back_to_youtube_search(monkeypatch):
    monkeypatch.setattr(matcher, "_search_music", lambda query, kind: [])
    monkeypatch.setattr(matcher, "_search_youtube", lambda query: [
        {"id": "lyr", "title": "Artist - Song (Lyrics)", "channel": "Fan", "duration": 200},
        {"id": "off", "title": "Artist - Song (Official Audio)", "channel": "Artist", "duration": 200},
    ])
    assert matcher.find_on_youtube(META).video_id == "off"


def test_find_survives_music_search_crash(monkeypatch):
    def boom(query, kind):
        raise KeyError("layout changed")

    monkeypatch.setattr(matcher, "_search_music", boom)
    monkeypatch.setattr(matcher, "_search_youtube", lambda query: [
        {"id": "t", "title": "Song", "channel": "Artist - Topic", "duration": 200},
    ])
    assert matcher.find_on_youtube(META).video_id == "t"
