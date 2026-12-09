import io
from unittest.mock import Mock
from PIL import Image
from shapely.geometry import box, mapping
from greencarbon.photos import assess, metadata, vision, prepare, record
from greencarbon.seed import seed
from greencarbon import store as s


def test_photo_metadata_and_polygon():
    image = Image.new("RGB", (16, 16))
    exif = Image.Exif()
    exif[36867] = "2025:06:20 10:20:30"
    exif[34853] = {1: "N", 2: (37.0, 48.0, 0.0), 3: "E", 4: (138.0, 54.0, 0.0)}
    buf = io.BytesIO()
    image.save(buf, "JPEG", exif=exif)
    point, day = metadata(Image.open(io.BytesIO(buf.getvalue())))
    polygon = mapping(box(138.89, 37.79, 138.91, 37.81))
    decl = dict(drainage_start="2025-06-18", drainage_end="2025-06-30")
    assert assess(point, day, polygon, decl, 10) == "consistent"
    assert assess(point, "2025-07-01", polygon, decl, 10) == "conflict"
    assert assess((139, 38), day, polygon, decl, 10) == "conflict"


def test_missing_exif_and_mock_vision(tmp_path):
    db = tmp_path / "demo.db"
    seed(db)
    buf = io.BytesIO()
    Image.new("RGB", (30, 30)).save(buf, "PNG")
    prepared = prepare(buf.getvalue(), tmp_path)
    with s.transaction(db) as conn:
        r = record(conn, "N-01:2025", prepared, "farmer-1")
    assert r["assessment"] == "unverifiable"
    assert not Image.open(tmp_path / r["thumbnail"]).getexif()
    client = Mock()
    client.chat.return_value.message.content = '{"surface":"standing_water"}'
    assert vision(buf.getvalue(), client) == "standing_water"
