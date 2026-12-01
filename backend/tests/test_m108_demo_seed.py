"""M108 — auto-seeding del escaparate: podio y Pase Epico con hechos reales.

Render sirve la base sobre un disco efimero: cada redeploy borra SQLite y el
Salon de la Fama volveria a "Puesto libre". ``app.demo_seed`` rellena ese hueco
con un grafo real de cuentas de demostracion, pero solo si el operador lo pide
(``LIKES999_DEMO_SEED``). Estos tests fijan las tres cosas que no pueden
romperse:

* **Apagado por defecto.** Sin la variable, la base nace honesta y vacia: la
  suite entera, y cualquier despliegue que no lo pida, siguen igual.
* **Honesto cuando esta encendido.** Las cuentas sembradas no pueden iniciar
  sesion (nacen sin contrasena) y ninguna publicacion declara ``likes_added``:
  no se ha entregado nada. Los "Me gusta" del podio son filas reales.
* **Idempotente.** ``init_db`` corre muchas veces; el podio no se infla.
"""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import accounts, clips, db as db_module, demo_seed, hall_of_fame
from app.db import Follow, PostLike, ReferralEvent, SocialPost, User
from app.main import app


def _seed_on(set_setting):
    """Enciende el escaparate y lo siembra sobre la base del test."""
    set_setting("demo_seed", True)
    db_module.init_db()


# =========================================================================== #
# 1. Apagado por defecto
# =========================================================================== #
class TestOffByDefault:
    def test_enabled_is_false_without_the_variable(self, temp_db):
        from app.config import settings

        assert settings.demo_seed is False
        assert demo_seed.enabled() is False

    def test_init_db_seeds_no_demo_accounts(self, temp_db):
        session = db_module.SessionLocal()
        try:
            emails = {
                u.email
                for u in session.execute(select(User)).scalars().all()
            }
        finally:
            session.close()
        assert not any(e.endswith(demo_seed.DEMO_DOMAIN) for e in emails)

    def test_the_home_keeps_the_empty_podium(self, temp_db):
        """Sin escaparate, el podio exhibe su vitrina: no se corona a nadie."""
        with TestClient(app) as client:
            body = client.get("/galaxy").text
        assert "Puesto libre" in body
        assert "ZETA_ELITE_99" not in body


# =========================================================================== #
# 2. Encendido: siembra un grafo real
# =========================================================================== #
class TestSeedsAGraph:
    def test_the_elite_profiles_exist(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            for spec in demo_seed.ELITE_PROFILES:
                user = session.execute(
                    select(User).where(User.email == spec["email"])
                ).scalar_one()
                assert user.display_name == spec["display_name"]
                assert user.is_verified is True
        finally:
            session.close()

    def test_the_home_paints_the_measured_podium(self, temp_db, set_setting):
        _seed_on(set_setting)
        with TestClient(app) as client:
            body = client.get("/galaxy").text
        assert "Puesto libre" not in body
        assert "Trono vacante" not in body
        for spec in demo_seed.ELITE_PROFILES:
            assert spec["display_name"] in body

    def test_the_weekly_pass_has_a_real_leader(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            summary = clips.week_summary(session)
        finally:
            session.close()
        assert summary["clips"] >= 1
        assert summary["leader"] is not None
        assert summary["leader"]["likes"] >= 1

    def test_all_three_podium_categories_are_full(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            podium = hall_of_fame.podium(session)
        finally:
            session.close()
        for key in ("rey", "actividad", "embajador"):
            rows = podium[key]
            assert len(rows) == 3, key
            assert all(int(r["score"]) > 0 for r in rows), key


# =========================================================================== #
# 3. Honestidad: nada fabricado, ninguna puerta trasera
# =========================================================================== #
class TestHonesty:
    def test_no_seeded_post_declares_likes(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            for post in session.execute(select(SocialPost)).scalars().all():
                assert post.likes_added is None, post.body
        finally:
            session.close()

    def test_demo_accounts_cannot_log_in(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            for spec in demo_seed.ELITE_PROFILES:
                user = session.execute(
                    select(User).where(User.email == spec["email"])
                ).scalar_one()
                assert not (user.password_hash or "")
                assert (
                    accounts.authenticate(
                        session, email=spec["email"], password="cualquier-cosa"
                    )
                    is None
                )
        finally:
            session.close()

    def test_the_podium_counts_real_rows(self, temp_db, set_setting):
        """El primer puesto de "Rey del Muro" son filas reales de ``PostLike``."""
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            leader = hall_of_fame.podium(session)["rey"][0]
            likes = int(
                session.execute(
                    select(func.count())
                    .select_from(PostLike)
                    .join(SocialPost, SocialPost.id == PostLike.post_id)
                    .where(SocialPost.user_id == int(leader["id"]))
                ).scalar_one()
            )
            assert likes == int(leader["score"])
        finally:
            session.close()


# =========================================================================== #
# 4. Idempotencia
# =========================================================================== #
class TestIdempotent:
    def test_running_twice_does_not_inflate(self, temp_db, set_setting):
        _seed_on(set_setting)
        session = db_module.SessionLocal()
        try:
            counts = (
                session.query(User).count(),
                session.query(SocialPost).count(),
                session.query(PostLike).count(),
                session.query(Follow).count(),
                session.query(ReferralEvent).count(),
            )
        finally:
            session.close()

        # Una segunda y una tercera pasada no deben cambiar ninguna cuenta.
        db_module.init_db()
        db_module.init_db()

        session = db_module.SessionLocal()
        try:
            again = (
                session.query(User).count(),
                session.query(SocialPost).count(),
                session.query(PostLike).count(),
                session.query(Follow).count(),
                session.query(ReferralEvent).count(),
            )
        finally:
            session.close()
        assert counts == again


# =========================================================================== #
# 5. El Blueprint de Render no siembra datos de demostracion
# =========================================================================== #
class TestRenderBlueprint:
    def test_the_blueprint_disables_the_demo_seed(self):
        from pathlib import Path

        import yaml

        root = Path(__file__).resolve().parents[2]
        doc = yaml.safe_load((root / "render.yaml").read_text(encoding="utf-8"))
        envs = {e["key"]: e for e in doc["services"][0]["envVars"]}
        assert envs["LIKES999_DEMO_SEED"]["value"] == "false"
