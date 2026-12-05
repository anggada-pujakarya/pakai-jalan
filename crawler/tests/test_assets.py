import io

from PIL import Image

import assets


def _png(size, color, mode="RGBA"):
    img = Image.new(mode, size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_transparent_logo_goes_on_white_square():
    raw = _png((300, 120), (0, 0, 0, 0))  # fully transparent wide logo
    out = Image.open(io.BytesIO(assets.to_square_png(raw, 512, trim=False, margin=0.0)))
    assert out.size == (512, 512)
    assert out.convert("RGB").getpixel((5, 5)) == (255, 255, 255)


def test_square_manual_logo_fills_frame():
    raw = _png((400, 400), (200, 0, 0, 255))
    out = Image.open(io.BytesIO(assets.to_square_png(raw, 512, trim=False, margin=0.0))).convert("RGB")
    assert out.getpixel((2, 2))[0] > 180 and out.getpixel((2, 2))[1] < 30  # red to the edge


def test_crawled_logo_is_trimmed_and_centred():
    img = Image.new("RGB", (400, 200), (255, 255, 255))
    img.paste((0, 0, 0), (180, 80, 220, 120))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    out = Image.open(io.BytesIO(assets.to_square_png(buf.getvalue(), 256, trim=True, margin=0.12))).convert("RGB")
    assert out.getpixel((128, 128)) == (0, 0, 0)
    assert out.getpixel((5, 5)) == (255, 255, 255)


def test_overrides_replace_hide_and_block():
    items = [
        {"id": "a", "images": ["https://x/1.jpg", "https://x/bad.jpg"], "model_name": "A"},
        {"id": "b", "images": ["https://x/2.jpg"]},
        {"id": "c", "images": ["https://x/3.jpg"]},
    ]
    ov = {"items": {"b": {"images": ["https://y/new.jpg"], "model_name": "B fixed"}, "c": {"hidden": True}},
          "blocked_images": ["https://x/bad.jpg"]}
    out = assets.apply_overrides(items, ov)
    assert [i["id"] for i in out] == ["a", "b"]
    assert out[0]["images"] == ["https://x/1.jpg"]
    assert out[1]["images"] == ["https://y/new.jpg"] and out[1]["model_name"] == "B fixed"


def test_drive_refs_and_logo_mapping():
    refs = assets.drive_refs_in_overrides({"items": {"a": {"images": ["drive:abc_1", "https://x"]}}})
    assert refs == [("a", "drive:abc_1", 0)]
    assert len(assets.manual_logo_ids()) == 54
    assert "gats" in assets.manual_logo_ids()
