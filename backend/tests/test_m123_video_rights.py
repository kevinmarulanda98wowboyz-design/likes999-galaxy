"""M123: video propio de hasta 2 minutos con su audio original, y derechos de autor.

Comprueba la ruta HTTP real: un video sin declaracion no se publica, uno con
declaracion si; la reclamacion entra sin retirar nada; la moderacion silencia,
restringe o retira, y cada decision queda registrada. Nada de esto bloquea
automaticamente por "musica comercial": no existe deteccion automatica.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import clips, video_rights
from app.db import CopyrightClaim, ModerationAction, SocialPost
from app.main import app


@pytest.fixture()
def client(temp_db):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def admin_headers(client):
    response = client.post(
        "/api/v2/admin/login",
        json={"username": "admin", "password": "test-admin-password"},
    )
    assert response.status_code == 200, response.text
    return {"X-CSRF-Token": response.json()["csrf"]}


def _register(client: TestClient, email: str) -> dict:
    response = client.post(
        "/api/v2/auth/register",
        json={"email": email, "password": "clave-segura-123", "display_name": "Creador"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _publish_clip(client: TestClient, user: dict, *, declared: bool, seconds: int = 45):
    return client.post(
        "/api/v2/posts",
        json={
            "body": "Clip editado por mi",
            "clip_url": "/static/uploads/clip.mp4",
            "clip_seconds": seconds,
            "rights_declared": declared,
            "allow_feed_publish": True,
        },
        headers={"X-CSRF-Token": user["csrf"]},
    )


def test_el_tope_de_clip_es_dos_minutos():
    assert clips.CLIP_MAX_SECONDS == 120
    assert video_rights.MAX_CLIP_SECONDS == 120


def test_video_sin_declaracion_no_se_publica(client, session):
    user = _register(client, "sin-declaracion@example.com")
    before = session.query(SocialPost).count()
    response = _publish_clip(client, user, declared=False)
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "derechos_no_declarados"
    assert session.query(SocialPost).count() == before


def test_video_con_declaracion_se_publica_y_queda_registrada(client, session):
    user = _register(client, "con-declaracion@example.com")
    response = _publish_clip(client, user, declared=True)
    assert response.status_code == 201, response.text
    post = response.json()["post"]
    assert post["rights_declared_at"]
    assert post["audio_muted"] is False
    from app.db import VideoRightsDeclaration

    assert session.query(VideoRightsDeclaration).count() == 1


def test_texto_sin_video_no_exige_declaracion(client):
    user = _register(client, "solo-texto@example.com")
    response = client.post(
        "/api/v2/posts",
        json={"body": "Solo texto", "allow_feed_publish": True},
        headers={"X-CSRF-Token": user["csrf"]},
    )
    assert response.status_code == 201, response.text


def test_politica_publica_lo_que_no_se_promete(client):
    response = client.get("/api/v2/copyright/policy")
    assert response.status_code == 200
    body = response.json()
    assert body["library_optional"] is True
    assert body["automatic_blocking"] is False
    assert body["max_clip_seconds"] == 120
    assert "no afirma tener licencia" in " ".join(body["notes"])


def test_reclamacion_entra_sin_retirar_nada(client, session):
    user = _register(client, "reclamado@example.com")
    created = _publish_clip(client, user, declared=True)
    post_id = created.json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "Titular",
            "claimant_contact": "titular@example.com",
            "reason": "La musica de ese video es mia y no autorice su uso.",
            "good_faith": True,
        },
    )
    assert claim.status_code == 201, claim.text
    assert claim.json()["claim"]["status"] == "recibida"
    session.expire_all()
    assert session.get(SocialPost, post_id).deleted_at is None
    assert session.get(SocialPost, post_id).audio_muted is False


def test_reclamacion_sin_buena_fe_o_motivo_se_rechaza(client):
    user = _register(client, "reclamante@example.com")
    created = _publish_clip(client, user, declared=True)
    post_id = created.json()["post"]["id"]
    bad = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "X",
            "claimant_contact": "x@example.com",
            "reason": "corto",
            "good_faith": False,
        },
    )
    assert bad.status_code == 422
    assert bad.json()["detail"]["code"] in ("sin_buena_fe", "motivo_corto")


def test_moderacion_silencia_restringe_y_registra(client, session, admin_headers):
    user = _register(client, "moderado@example.com")
    created = _publish_clip(client, user, declared=True)
    post_id = created.json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "Titular",
            "claimant_contact": "t@example.com",
            "reason": "Ese audio pertenece a mi sello y no hay autorizacion.",
            "good_faith": True,
        },
    ).json()["claim"]

    muted = client.post(
        f"/api/v2/admin/copyright/claims/{claim['id']}/resolve",
        json={"action": "silenciar", "note": "Reclamo verificado"},
        headers=admin_headers,
    )
    assert muted.status_code == 200, muted.text
    assert muted.json()["claim"]["status"] == "silenciada"
    session.expire_all()
    assert session.get(SocialPost, post_id).audio_muted is True
    # Silenciar no borra el video ni cambia el audio original del archivo.
    assert session.get(SocialPost, post_id).deleted_at is None

    actions = session.query(ModerationAction).filter_by(kind="copyright_silenciar").all()
    assert len(actions) == 1
    assert actions[0].post_id == post_id


def test_moderacion_retira_y_desestima(client, session, admin_headers):
    user = _register(client, "retirado@example.com")
    created = _publish_clip(client, user, declared=True)
    post_id = created.json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "Titular",
            "claimant_contact": "t@example.com",
            "reason": "Es mi grabacion completa y no autorice la publicacion.",
            "good_faith": True,
        },
    ).json()["claim"]
    resolved = client.post(
        f"/api/v2/admin/copyright/claims/{claim['id']}/resolve",
        json={"action": "retirar", "note": "Reclamo valido"},
        headers=admin_headers,
    )
    assert resolved.status_code == 200, resolved.text
    session.expire_all()
    assert session.get(SocialPost, post_id).deleted_at is not None

    other = _publish_clip(client, user, declared=True).json()["post"]["id"]
    second = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": other,
            "claimant_name": "Titular",
            "claimant_contact": "t@example.com",
            "reason": "Creo que este video tambien usa mi musica, revisenlo.",
            "good_faith": True,
        },
    ).json()["claim"]
    dismissed = client.post(
        f"/api/v2/admin/copyright/claims/{second['id']}/resolve",
        json={"action": "desestimar", "note": "Uso legitimo"},
        headers=admin_headers,
    )
    assert dismissed.status_code == 200
    session.expire_all()
    assert session.get(SocialPost, other).deleted_at is None
    assert session.get(CopyrightClaim, second["id"]).status == "desestimada"


def test_accion_invalida_no_toca_nada(client, session, admin_headers):
    user = _register(client, "accion@example.com")
    post_id = _publish_clip(client, user, declared=True).json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "T",
            "claimant_contact": "t@example.com",
            "reason": "Motivo suficientemente largo para pasar la validacion.",
            "good_faith": True,
        },
    ).json()["claim"]
    bad = client.post(
        f"/api/v2/admin/copyright/claims/{claim['id']}/resolve",
        json={"action": "borrar_todo"},
        headers=admin_headers,
    )
    assert bad.status_code == 422
    session.expire_all()
    assert session.get(SocialPost, post_id).deleted_at is None


def test_restriccion_saca_la_publicacion_del_feed(client, session, admin_headers):
    user = _register(client, "restringido@example.com")
    post_id = _publish_clip(client, user, declared=True).json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "T",
            "claimant_contact": "t@example.com",
            "reason": "Reclamo sobre el audio de este video, revisen por favor.",
            "good_faith": True,
        },
    ).json()["claim"]
    client.post(
        f"/api/v2/admin/copyright/claims/{claim['id']}/resolve",
        json={"action": "restringir", "note": "En revision"},
        headers=admin_headers,
    )
    session.expire_all()
    assert session.get(SocialPost, post_id).restricted is True
    feed = client.get("/api/v2/feed").json()
    assert all(item["id"] != post_id for item in feed.get("items", []))


def test_solo_admin_resuelve(client):
    user = _register(client, "no-admin@example.com")
    post_id = _publish_clip(client, user, declared=True).json()["post"]["id"]
    claim = client.post(
        "/api/v2/copyright/claims",
        json={
            "target_type": "post",
            "target_id": post_id,
            "claimant_name": "T",
            "claimant_contact": "t@example.com",
            "reason": "Motivo suficientemente largo para pasar la validacion.",
            "good_faith": True,
        },
    ).json()["claim"]
    response = client.post(
        f"/api/v2/admin/copyright/claims/{claim['id']}/resolve",
        json={"action": "desestimar"},
        headers={"X-CSRF-Token": user["csrf"]},
    )
    assert response.status_code == 401


def test_un_clip_declarado_por_encima_del_tope_no_se_publica(client):
    author = _register(client, "derechos-largo@example.com")
    response = client.post(
        "/api/v2/posts",
        json={
            "body": "clip de mas de dos minutos",
            "clip_url": "/static/uploads/largo.mp4",
            "clip_seconds": 121,
            "rights_declared": True,
            "allow_feed_publish": True,
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert response.status_code == 422, response.text
    assert response.json()["detail"]["code"] == "clip_demasiado_largo"


def test_un_clip_dentro_del_tope_si_se_publica(client):
    author = _register(client, "derechos-corto@example.com")
    response = client.post(
        "/api/v2/posts",
        json={
            "body": "clip de exactamente dos minutos",
            "clip_url": "/static/uploads/corto.mp4",
            "clip_seconds": 120,
            "rights_declared": True,
            "allow_feed_publish": True,
        },
        headers={"X-CSRF-Token": author["csrf"]},
    )
    assert response.status_code == 201, response.text
