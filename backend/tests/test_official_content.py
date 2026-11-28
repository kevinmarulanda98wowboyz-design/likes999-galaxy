"""El contenido institucional se siembra una vez y no duplica metricas."""
from __future__ import annotations

from sqlalchemy import func, select

from app.db import SocialPost, User
from app.seed import OFFICIAL_EMAIL, OFFICIAL_POSTS, ensure_official_posts


def test_seed_official_content_is_idempotent(session):
    official = session.execute(
        select(User).where(User.email == OFFICIAL_EMAIL)
    ).scalar_one()
    ensure_official_posts(session, official)
    second = ensure_official_posts(session, official)

    assert second == 0
    assert official.display_name == "GRIID Oficial"
    assert official.is_verified is True
    count = session.execute(
        select(func.count())
        .select_from(SocialPost)
        .where(SocialPost.user_id == official.id, SocialPost.is_official.is_(True))
    ).scalar_one()
    assert count == len(OFFICIAL_POSTS) + 1
    posts = session.execute(
        select(SocialPost).where(SocialPost.user_id == official.id)
    ).scalars()
    assert all(post.allow_feed_publish for post in posts)
