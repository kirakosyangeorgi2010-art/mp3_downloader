import io
import subprocess

from mutagen.id3 import ID3
from PIL import Image

from mp3dl.models import TrackMeta
from mp3dl.tagger import prepare_cover, write_tags
from mp3dl.tools import find_tool


def image_bytes(size, fmt="PNG"):
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, fmt)
    return buf.getvalue()


def make_mp3(path):
    command = [find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "anullsrc", "-t", "1", str(path)]
    subprocess.run(command, check=True)


def test_cover_square_jpeg():
    out = Image.open(io.BytesIO(prepare_cover(image_bytes((160, 90), "WEBP"))))
    assert out.format == "JPEG" and out.size == (90, 90)


def test_cover_bad_data_is_none():
    assert prepare_cover(b"not an image") is None


def test_write_tags(tmp_path):
    mp3 = tmp_path / "a.mp3"
    make_mp3(mp3)
    meta = TrackMeta("Песня", ["A", "B"], album="Al", track_no=3, year="1999")
    write_tags(mp3, meta, prepare_cover(image_bytes((10, 10))))
    tags = ID3(mp3, translate=False)
    assert str(tags["TIT2"]) == "Песня"
    assert str(tags["TPE1"]) == "A, B"
    assert str(tags["TALB"]) == "Al"
    assert str(tags["TRCK"]) == "3"
    assert str(tags["TYER"] if "TYER" in tags else tags["TDRC"]) == "1999"
    assert len(tags.getall("APIC")) == 1
    assert tags.version[:2] == (2, 3)
