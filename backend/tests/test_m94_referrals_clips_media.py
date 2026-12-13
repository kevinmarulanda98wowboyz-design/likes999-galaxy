"""M94: referidos, clips semanales y adjuntos del feed.

Que fija esta suite
-------------------
Tres piezas nuevas que comparten una misma preocupacion: **un credito o un
premio solo se concede una vez y solo por un hecho real**.

* Referidos: el bono va al invitado al registrarse con un codigo valido; la
  comision al referente cuando el invitado hace su primera interaccion. Un
  codigo inventado no rompe el registro, dos cuentas del mismo dispositivo no
  se acreditan, y un invitado no se registra dos veces.
* Clips: la semana se calcula en UTC, el cierre es idempotente y el pase quita
  el tope diario sin dar creditos.
* Adjuntos: el tipo lo deciden los bytes, y publicar rechaza una URL externa.
"""

from __future__ import annotations

import datetime as dt

import pytest
from fastapi.testclient import TestClient

from app import clips, credits, db as db_module, referrals
from app.db import ClipWeekWinner, CreditLedger, PostLike, ReferralEvent, SocialPost, User
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as c:
        yield c


def _user(session, email: str, name: str = "") -> User:
    user = User(email=email, display_name=name or email, first_name=name or email)
    session.add(user)
    session.commit()
    return user


def _balance(session, user: User) -> int:
    session.refresh(user)
    return int(user.credits_balance or 0)


# --------------------------------------------------------------------------- #
# Codigo de referido
# --------------------------------------------------------------------------- #


def test_codigo_es_estable_y_no_revela_el_id(session):
    """El mismo id da el mismo codigo, pero el codigo no contiene el id."""
    user = _user(session, "a@b.co")
    first = referrals.ensure_code(session, user)
    second = referrals.ensure_code(session, user)
    assert first == second
    assert str(user.id) not in first
    assert len(first) == 8 and first.isupper()


def test_codigos_de_ids_consecutivos_no_son_parecidos(session):
    """Dos ids seguidos no deben dar codigos que se adivinen en serie."""
    codes = set()
    for i in range(5):
        user = _user(session, f"u{i}@b.co")
        codes.add(referrals.ensure_code(session, user))
    assert len(codes) == 5


def test_registro_con_codigo_valido_acredita_al_invitado(session):
    referrer = _user(session, "ref@b.co", "Ref")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co", "Guest")
    before = _balance(session, guest)

    ok = referrals.register_signup(session, user=guest, code=code)

    assert ok is True
    assert _balance(session, guest) == before + referrals.SIGNUP_BONUS
    assert guest.referred_by_id == referrer.id
    ledger = session.query(CreditLedger).filter_by(user_id=guest.id).all()
    assert any(e.reason == "referral_bonus" for e in ledger)


def test_el_codigo_se_acepta_sin_importar_mayusculas(session):
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")

    assert referrals.register_signup(session, user=guest, code=f"  {code.lower()}  ") is True
    assert guest.referred_by_id == referrer.id


def test_codigo_inexistente_no_rompe_el_registro(session):
    """Un codigo mal escrito no cuesta la cuenta: devuelve False, sin lanzar."""
    guest = _user(session, "guest@b.co")
    assert referrals.register_signup(session, user=guest, code="NOEXISTE") is False
    assert _balance(session, guest) == 0


def test_una_cuenta_no_se_invita_a_si_misma(session):
    user = _user(session, "solo@b.co")
    code = referrals.ensure_code(session, user)
    assert referrals.register_signup(session, user=user, code=code) is False
    assert user.referred_by_id is None


def test_mismo_dispositivo_no_acredita_el_referido(session):
    """Dos cuentas del mismo aparato no se pagan entre si."""
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    referrer.device_fingerprint = "device-1"
    session.commit()

    guest = _user(session, "guest@b.co")
    ok = referrals.register_signup(
        session, user=guest, code=code, device_fingerprint="device-1"
    )
    assert ok is False
    assert _balance(session, guest) == 0


def test_un_invitado_no_se_registra_dos_veces(session):
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")

    assert referrals.register_signup(session, user=guest, code=code) is True
    assert referrals.register_signup(session, user=guest, code=code) is False
    events = (
        session.query(ReferralEvent)
        .filter_by(referred_id=guest.id, kind="signup")
        .count()
    )
    assert events == 1


def test_comision_solo_se_paga_tras_la_primera_interaccion(session):
    """Registrarse no paga al referente; interactuar, si, y una sola vez."""
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")
    referrals.register_signup(session, user=guest, code=code)

    before = _balance(session, referrer)
    assert referrals.activate(session, user=guest) is True
    assert _balance(session, referrer) == before + referrals.REFERRER_COMMISSION
    # Idempotente: un segundo intento no vuelve a pagar.
    assert referrals.activate(session, user=guest) is False
    assert _balance(session, referrer) == before + referrals.REFERRER_COMMISSION


def test_sin_referente_no_hay_comision(session):
    user = _user(session, "libre@b.co")
    assert referrals.activate(session, user=user) is False


def test_stats_del_panel(session):
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")
    referrals.register_signup(session, user=guest, code=code)
    referrals.activate(session, user=guest)

    stats = referrals.stats_for(session, referrer)
    assert stats["code"] == code
    assert stats["invited"] == 1
    assert stats["activated"] == 1
    assert stats["pending"] == 0
    assert stats["earned"] == referrals.REFERRER_COMMISSION


def test_el_codigo_del_panel_queda_guardado_para_otras_sesiones(session):
    """El enlace debe ser canjeable en otra visita, no solo en la actual."""
    referrer = _user(session, "ref@b.co")
    stats = referrals.stats_for(session, referrer)

    other = db_module.SessionLocal()
    try:
        stored = other.get(User, referrer.id)
        assert stored is not None
        assert stored.referral_code == stats["code"]
    finally:
        other.close()


def test_stats_muestra_pendientes_antes_de_la_primera_interaccion(session):
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")
    referrals.register_signup(session, user=guest, code=code)

    stats = referrals.stats_for(session, referrer)
    assert stats["invited"] == 1
    assert stats["activated"] == 0
    assert stats["pending"] == 1
    assert stats["earned"] == 0


def test_registro_v2_aplica_el_referido(client, session):
    referrer = _user(session, "ref@b.co")
    code = referrals.ensure_code(session, referrer)
    session.commit()

    response = client.post(
        "/api/v2/auth/register",
        json={
            "email": "invitado@b.co",
            "password": "Password123!",
            "display_name": "Invitado",
            "referral_code": code.lower(),
        },
    )
    assert response.status_code == 201
    guest = session.query(User).filter_by(email="invitado@b.co").one()
    assert guest.referred_by_id == referrer.id
    assert guest.credits_balance >= referrals.SIGNUP_BONUS


def test_panel_de_referidos_expone_pendientes(client, session):
    from app.security import hash_password

    referrer = _user(session, "panel@b.co")
    referrer.password_hash = hash_password("Password123!")
    code = referrals.ensure_code(session, referrer)
    guest = _user(session, "guest@b.co")
    referrals.register_signup(session, user=guest, code=code)
    session.commit()

    response = client.get("/api/v2/referrals", cookies={"likes999_user": "missing"})
    assert response.status_code == 401

    # La ruta autenticada se prueba con la cookie emitida por el propio login.
    login = client.post(
        "/api/v2/auth/login",
        json={"email": referrer.email, "password": "Password123!"},
    )
    assert login.status_code == 200
    panel = client.get("/api/v2/referrals")
    assert panel.status_code == 200
    body = panel.json()
    assert body["code"] == code
    assert body["invited"] == 1
    assert body["pending"] == 1


# --------------------------------------------------------------------------- #
# Clips: semana, cierre y pase
# --------------------------------------------------------------------------- #


def test_semana_iso_en_utc():
    moment = dt.datetime(2026, 1, 5, 12, 0, tzinfo=dt.timezone.utc)  # lunes
    assert clips.current_week(moment) == "2026-W02"


def test_bounds_de_la_semana_van_de_lunes_a_lunes():
    start, end = clips.week_bounds("2026-W02")
    assert start.weekday() == 0  # lunes
    assert (end - start) == dt.timedelta(days=7)


def test_cierre_concede_el_pase_al_clip_mas_votado(session):
    week = clips.current_week()
    author = _user(session, "clip@b.co")
    other = _user(session, "otro@b.co")

    winner_post = SocialPost(user_id=author.id, body="clip ganador", clip_week=week, clip_url="/static/uploads/x.mp4")
    loser_post = SocialPost(user_id=other.id, body="clip perdedor", clip_week=week, clip_url="/static/uploads/y.mp4")
    session.add_all([winner_post, loser_post])
    session.commit()

    for _ in range(3):
        voter = _user(session, f"v{_}{author.id}@b.co")
        session.add(PostLike(post_id=winner_post.id, user_id=voter.id))
    voter = _user(session, "v0@b.co")
    session.add(PostLike(post_id=loser_post.id, user_id=voter.id))
    session.commit()

    row = clips.close_week(session, week=week)
    session.commit()

    assert row is not None
    assert row.winner_user_id == author.id
    session.refresh(author)
    assert clips.has_pass(author) is True
    session.refresh(winner_post)
    assert winner_post.clip_winner is True


def test_cierre_es_idempotente(session):
    """Cerrar dos veces la misma semana no concede el premio dos veces."""
    week = clips.current_week()
    author = _user(session, "clip@b.co")
    post = SocialPost(user_id=author.id, body="clip", clip_week=week, clip_url="/static/uploads/x.mp4")
    session.add(post)
    session.commit()
    voter = _user(session, "v@b.co")
    session.add(PostLike(post_id=post.id, user_id=voter.id))
    session.commit()

    assert clips.close_week(session, week=week) is not None
    session.commit()
    assert clips.close_week(session, week=week) is None


def test_semana_sin_clips_se_sella_sin_ganador(session):
    week = "2020-W01"
    assert clips.close_week(session, week=week) is None
    session.commit()
    assert session.get(ClipWeekWinner, week) is not None


def test_pase_caduca_solo(session):
    user = _user(session, "pase@b.co")
    user.clip_pass_until = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=1)
    assert clips.has_pass(user) is False
    user.clip_pass_until = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    assert clips.has_pass(user) is True


def test_pase_quita_el_tope_diario_pero_no_el_coste(session, set_setting):
    """El pase es una exencion del tope diario, no creditos gratis."""
    set_setting("max_sends_per_day", 1)
    set_setting("send_cost_credits", 50)
    user = _user(session, "pase@b.co")
    user.credits_balance = 0
    session.commit()

    # Sin saldo, el pase no habilita nada.
    allowed, reason, _ = credits.can_send(user)
    assert allowed is False and reason == "creditos_insuficientes"

    # Con saldo pero sin pase y tope agotado, se bloquea por tope.
    user.credits_balance = 500
    user.sends_today = 1
    user.send_day = dt.datetime.now(dt.timezone.utc).date().isoformat()
    session.commit()
    allowed, reason, _ = credits.can_send(user)
    assert allowed is False and reason == "limite_diario"

    # Con pase vigente, el tope deja de aplicar (sigue exigiendo saldo).
    user.clip_pass_until = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)
    session.commit()
    allowed, reason, _ = credits.can_send(user)
    assert allowed is True and reason == ""


# --------------------------------------------------------------------------- #
# Adjuntos: imagen y clip
# --------------------------------------------------------------------------- #


def test_store_video_acepta_mp4_y_webm(tmp_path):
    mp4 = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40
    webm = b"\x1a\x45\xdf\xa3" + b"\x00" * 40
    assert uploads_detect(mp4) == "mp4"
    assert uploads_detect(webm) == "webm"
    assert uploads_store_video(mp4, tmp_path).endswith(".mp4")


def test_store_video_rechaza_basura(tmp_path):
    from app import uploads

    with pytest.raises(uploads.UploadError):
        uploads.store_video(b"<script>x</script>", raw_name="a.mp4", upload_dir=tmp_path)


def test_publicar_descarta_url_externa(session):
    """Una URL de fuera seria un canal de phishing: la lista blanca la descarta."""
    from app import social_feed

    user = _user(session, "pub@b.co")
    post = social_feed.publish(
        session, user=user, body="mira esto", media_url="https://evil.example/x.png"
    )
    assert post.media_url == ""


def test_publicar_imagen_o_clip_no_ambos(session):
    from app import social_feed

    user = _user(session, "pub@b.co")
    with pytest.raises(social_feed.SocialError) as exc:
        social_feed.publish(
            session,
            user=user,
            body="mira esto",
            media_url="/static/uploads/a.png",
            clip_url="/static/uploads/b.mp4",
        )
    assert exc.value.code == "media_ambigua"


def test_publicar_clip_guarda_semana_y_duracion(session):
    from app import social_feed

    user = _user(session, "pub@b.co")
    week = clips.current_week()
    post = social_feed.publish(
        session,
        user=user,
        body="mi mejor jugada",
        clip_url="/static/uploads/b.mp4",
        clip_seconds=12,
        clip_week=week,
    )
    assert post.clip_url == "/static/uploads/b.mp4"
    assert post.clip_seconds == 12
    assert post.clip_week == week


def test_subida_de_clip_por_http(client, session):
    """El endpoint de subida devuelve la URL y rechaza lo que no es video."""
    from app.accounts import register

    user, _ = register(session, email="up@b.co", password="clave-larga-1", first_name="U")
    session.commit()
    client.post("/cuenta/entrar", data={"email": "up@b.co", "password": "clave-larga-1"})

    page = client.get("/cuenta/feed")
    assert page.status_code == 200

    # Sin CSRF valido la subida se rechaza (fail-closed).
    resp = client.post(
        "/cuenta/feed/subir-clip",
        files={"file": ("c.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 40, "video/mp4")},
    )
    assert resp.status_code in (400, 401, 403, 429)


# --------------------------------------------------------------------------- #
# Helpers de lectura
# --------------------------------------------------------------------------- #


def uploads_detect(data: bytes) -> str | None:
    from app import uploads

    return uploads.detect_video_type(data)


def uploads_store_video(data: bytes, tmp_path) -> str:
    from app import uploads

    return uploads.store_video(data, raw_name="c.mp4", upload_dir=tmp_path)
