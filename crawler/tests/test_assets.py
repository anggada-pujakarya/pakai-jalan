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
    assert len(assets.manual_logo_ids()) >= 61
    assert "gats" in assets.manual_logo_ids()


def test_drive_folder_listing_parse():
    import import_assets
    html = ('<div class="flip-entry" id="entry-1-DTpuDPe3VBeXQoz7QpCFn1-wCi5Fy-6" tabindex="0"><a href="x">'
            '<div class="flip-entry-title">Elizabeth.jpg</div></a></div>'
            '<div class="flip-entry" id="entry-1cug2XI2ePPZ0tBY7lAozAu8s_gbCm2-h"><div class="flip-entry-title">Ballerbro.webp</div></div>')
    assert import_assets.parse_folder_listing(html) == [
        ("1-DTpuDPe3VBeXQoz7QpCFn1-wCi5Fy-6", "Elizabeth.jpg"),
        ("1cug2XI2ePPZ0tBY7lAozAu8s_gbCm2-h", "Ballerbro.webp"),
    ]


def test_photo_fix_issue_writes_override(tmp_path, monkeypatch):
    import json

    import import_assets
    f = tmp_path / "ov.json"
    f.write_text('{"items": {}, "blocked_images": []}')
    monkeypatch.setattr(assets, "OVERRIDES_FILE", str(f))
    body = ("card_id: ardiles-x-2timestoo-2026\nimages:\nhttps://cdn.example.com/a.jpg\n"
            "https://drive.google.com/file/d/1AbCdEfGhIjKlMnOpQrStUvWxYz012345/view?usp=sharing\n"
            "block: https://bad.example.com/x.jpg\n")
    msg = import_assets.apply_photo_fix_issue("photo-fix: ardiles-x-2timestoo-2026", body)
    data = json.loads(f.read_text())
    assert "2 photo" in msg
    assert data["items"]["ardiles-x-2timestoo-2026"]["images"] == [
        "https://cdn.example.com/a.jpg", "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345"]
    assert data["blocked_images"] == ["https://bad.example.com/x.jpg"]
    import_assets.apply_photo_fix_issue("photo-fix: some-card-2026", "action: hide photos")
    assert json.loads(f.read_text())["items"]["some-card-2026"] == {"hide_images": True}


def test_photo_fix_issue_from_app_format(tmp_path, monkeypatch):
    import assets
    import import_assets

    target = tmp_path / "manual_overrides.json"
    target.write_text('{"items": {}, "blocked_images": []}')
    monkeypatch.setattr(assets, "OVERRIDES_FILE", target)
    body = (
        "card_id: kanky-nxt-2026\nmodel: Kanky NXT\nimages:\nhttps://cdn.example.id/nxt.jpg\n"
        "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345\nblock: https://old.example.id/wrong.jpg\n\n"
        "(Sent from the Pakai Jalan app — submitting this issue updates the feed for everyone.)"
    )
    summary = import_assets.apply_photo_fix_issue("photo-fix: kanky-nxt-2026", body)
    import json

    data = json.loads(target.read_text())
    assert data["items"]["kanky-nxt-2026"]["images"] == [
        "https://cdn.example.id/nxt.jpg",
        "drive:1AbCdEfGhIjKlMnOpQrStUvWxYz012345",
    ]
    assert data["blocked_images"] == ["https://old.example.id/wrong.jpg"]
    assert "2 photo" in summary
