"""HTML rendering helpers with mandatory escaping.

Every dynamic value in the panel and the portal goes through :func:`esc`. This
is not decoration: the previous panel interpolated database values straight into
the page, so a UID like ``<script>...</script>`` executed in the admin's
browser. Escaping here is the fix, and it is applied by construction — the
templates only ever receive already-escaped fragments.
"""

from __future__ import annotations

import html

from .config import settings


def esc(value: object) -> str:
    """HTML-escape ``value`` for insertion into element text or attributes."""
    if value is None:
        return ""
    return html.escape(str(value), quote=True)


def esc_attr(value: object) -> str:
    """Escape a value for use inside a double-quoted attribute."""
    return esc(value)


def build_meta() -> str:
    """A ``<meta>`` tag naming the running version and deployed commit.

    Answers "is this deploy current?" from the markup of *any* page, with no
    endpoint and no cache-busting trick. The stale-deploy incident (M80) was
    invisible across several missions because the served page looked plausible
    and nothing in the HTML identified the build; the only way to tell was to diff
    it byte-by-byte against a candidate commit. Keeping this in the shared
    helper means a new page cannot silently ship without it.

    ``revision`` is the short ``RENDER_GIT_COMMIT`` Render injects, or ``dev``
    locally. A short commit SHA names public history and is never a credential.
    """
    return (
        f'<meta name="likes999-build" '
        f'content="{esc(settings.version)}+{esc(settings.revision)}">'
    )


def shorten_uid(uid: str, *, visible: int = 4) -> str:
    """Mask the middle of a UID for list views.

    The portal and the participant list never show a full UID unless the viewer
    is looking at a single record they are entitled to see. ``123456789`` becomes
    ``1234*****``.
    """
    uid = str(uid or "")
    if len(uid) <= visible:
        return "*" * len(uid)
    return uid[:visible] + "*" * (len(uid) - visible)
