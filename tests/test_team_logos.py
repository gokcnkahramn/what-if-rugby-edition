import os

from PIL import Image

from rugby_sim.data.sources.team_logos import (
    NATIONAL_CREST_DIR, TEAM_LOGO_PAGES, _strip_flat_background, resolve_logo_code, safe_logo_stem,
)
from rugby_sim.webapp import app

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def test_cached_logos_are_valid_pngs():
    """Doesn't hit the network - just checks whatever's already cached in
    `web/logos/national/crests/` (populated by `python -m rugby_sim.data.
    sources.team_logos`) is really a PNG, not an error page or a truncated
    download."""
    assert os.path.isdir(NATIONAL_CREST_DIR), (
        "no logos cached - run `python -m rugby_sim.data.sources.team_logos` first"
    )
    codes = list(TEAM_LOGO_PAGES.keys()) + ["BAR"]
    cached = [c for c in codes if os.path.exists(os.path.join(NATIONAL_CREST_DIR, f"{safe_logo_stem(c)}.png"))]
    assert len(cached) >= 20, f"expected most unions to have a cached logo, only found {cached}"
    for code in cached:
        with open(os.path.join(NATIONAL_CREST_DIR, f"{safe_logo_stem(code)}.png"), "rb") as f:
            assert f.read(8) == PNG_MAGIC, f"{code}.png isn't a real PNG"


def test_strip_flat_background_removes_a_flat_white_corner_but_keeps_a_disconnected_white_shape():
    # A flat white background around a crest whose own design happens to
    # include a disconnected white shape (not touching the border) -
    # confirms the real bug fixed for Georgia/Uruguay (whose own Wikipedia
    # badge upload has a solid white background baked into the file, not
    # real transparency) without eating real logo detail.
    img = Image.new("RGBA", (20, 20), (255, 255, 255, 255))
    for x in range(8, 12):
        for y in range(8, 12):
            img.putpixel((x, y), (10, 20, 30, 255))  # a dark "crest" in the middle
    img.putpixel((2, 2), (240, 240, 240, 255))  # a disconnected light pixel, not touching a corner
    out = _strip_flat_background(img)
    assert out.getpixel((0, 0))[3] == 0  # corner background is now transparent
    assert out.getpixel((10, 10))[3] == 255  # the crest's own pixels are untouched
    assert out.getpixel((2, 2))[:3] == (240, 240, 240)  # a disjoint light pixel survives


def test_strip_flat_background_is_a_no_op_when_real_alpha_already_exists():
    img = Image.new("RGBA", (10, 10), (255, 255, 255, 0))
    img.putpixel((5, 5), (255, 0, 0, 255))
    out = _strip_flat_background(img)
    assert out.getpixel((5, 5)) == (255, 0, 0, 255)


def test_resolve_logo_code_handles_historical_aliases():
    assert resolve_logo_code("ENG") == "ENG"
    assert resolve_logo_code("South Africa") == "RSA"
    assert resolve_logo_code("Western Samoa") == "SAM"  # historical alias -> current union


def test_api_logos_endpoint_matches_disk_cache():
    client = app.test_client()
    res = client.get("/api/logos")
    assert res.status_code == 200
    data = res.get_json()
    assert "logos" in data and "name_to_code" in data and "colors" in data
    assert data["colors"]["ENG"].startswith("#") and len(data["colors"]["ENG"]) == 7
    for code, url in data["logos"].items():
        stem = safe_logo_stem(code)
        assert url in (f"/logos/national/crests/{stem}.png", f"/logos/club/crests/{stem}.png")
        static_res = client.get(url)
        assert static_res.status_code == 200
        assert static_res.data[:8] == PNG_MAGIC
