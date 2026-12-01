"""M114 — fundaciones GRIID Noir v1.

Fija solo lo que esta fase puede garantizar sin tocar logica: tokens en la
hoja unica, shell tactil, hooks de Home/Comunidad y un marco 9:16 que contiene
el clip sin deformarlo. No simula que el backend ya valide el ratio.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import chrome, feed_page
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


def test_noir_tokens_and_shell_live_in_the_shared_sheet():
    css = chrome.PREMIUM_STYLE
    for marker in (
        "--griid-bg:",
        "--griid-gold:",
        "--griid-touch:44px",
        "nav.tabdock{",
        "min-height:44px",
        "--fcond:'Barlow Condensed'",
    ):
        assert marker in css, marker


def test_video_frame_is_vertical_and_never_crops():
    css = chrome.PREMIUM_STYLE
    frame = css.split(".griid-video-frame{", 1)[1].split("}", 1)[0]
    assert "aspect-ratio:9/16" in frame.replace(" ", "")
    video = css.split(".griid-video-frame video{", 1)[1].split("}", 1)[0]
    assert "object-fit:contain" in video.replace(" ", "")
    assert "object-fit:cover" not in video.replace(" ", "")


def test_home_and_community_have_noir_hooks(client):
    home = client.get("/galaxy").text
    assert 'data-noir="home"' in home
    community = client.get("/comunidad").text
    assert "griid-community" in community
    assert 'data-noir="tabs"' in community


def test_clip_markup_uses_the_vertical_frame():
    html = feed_page._post_media(
        {"clip_url": "/static/uploads/clip.mp4", "clip_seconds": 12}
    )
    assert 'class="gx-media gx-media-clip griid-video-frame"' in html
    assert "<video" in html
    assert "playsinline" in html
