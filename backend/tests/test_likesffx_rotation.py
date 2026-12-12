"""La rotación de una credencial de usuario va a su sink, no al vault."""

from __future__ import annotations

from app.wire.adapters.likesffx import LikesFFXAdapter


def test_refresh_rotation_calls_the_user_sink():
    calls: list[tuple[str, dict]] = []

    def transport(method, url, headers, body):
        calls.append((url, body or {}))
        if "grant_type=refresh_token" in url:
            return 200, '{"access_token":"access-1","refresh_token":"rotated-1"}'
        return 200, '{"likes": 3}'

    values = iter([10, 13])
    sink: list[str] = []
    adapter = LikesFFXAdapter(
        supabase_url="https://supabase.example",
        anon_key="anon",
        refresh_token="old-refresh",
        transport=transport,
        measure=lambda uid, region: next(values),
        send_url="https://provider.example/send",
        refresh_sink=sink.append,
    )

    result = adapter.send("123456789", "US", turnstile="t" * 24)

    assert result.status == "ok"
    assert result.measured == 3
    assert sink == ["rotated-1"]
    assert adapter.refresh_token == "rotated-1"
    assert calls[0][1] == {"refresh_token": "old-refresh"}
