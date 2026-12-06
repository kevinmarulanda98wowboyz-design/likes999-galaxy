"""T-02b — topes reales: reparto 30/30/40 sobre ``pool_health().techo_real``.

Invariantes:
* la suma de los tres topes es **exactamente** el techo real;
* ningun plan promete mas que el techo;
* ningun texto publicado repite 1500/3500/6000;
* precios 3,99 / 5,99 / 7,99;
* el contador medido de T-02 se mantiene.
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import plans
from app.main import app


@pytest.fixture()
def client(temp_db):
    return TestClient(app)


class TestSplit:
    def test_el_reparto_suma_el_techo(self):
        for techo in (0, 1, 7, 40, 99, 100, 101, 1500, 12345):
            caps = plans.split_caps(techo)
            assert sum(caps) == techo, techo
            assert all(cap >= 0 for cap in caps), techo
            assert max(caps) <= techo, techo

    def test_techo_de_40_da_12_12_16(self):
        assert plans.split_caps(40) == (12, 12, 16)

    def test_techo_de_100_da_30_30_40(self):
        assert plans.split_caps(100) == (30, 30, 40)

    def test_techo_negativo_se_trata_como_cero(self):
        assert plans.split_caps(-5) == (0, 0, 0)


class TestCurrentPlans:
    def test_precios_y_reparto_sobre_un_techo_conocido(self):
        vigentes = plans.current_plans(techo=40)
        assert [(p.code, p.price_usd, p.daily_cap) for p in vigentes] == [
            ("starter", 3.99, 12),
            ("pro", 5.99, 12),
            ("elite", 7.99, 16),
        ]

    def test_ningun_plan_promete_mas_que_el_techo(self):
        for techo in (0, 3, 40, 500):
            for plan in plans.current_plans(techo=techo):
                assert plan.likes_per_day <= techo

    def test_sin_pool_no_se_promete_capacidad(self, monkeypatch):
        monkeypatch.setattr(plans, "techo_dia", lambda: 0)
        assert [p.likes_per_day for p in plans.current_plans()] == [0, 0, 0]

    def test_el_reparto_sigue_al_pool_real(self, monkeypatch):
        monkeypatch.setattr(plans, "techo_dia", lambda: 40)
        assert [p.likes_per_day for p in plans.current_plans()] == [12, 12, 16]

    def test_los_diferenciadores_no_son_el_tope(self):
        vigentes = plans.current_plans(techo=100)
        assert [p.queue_priority for p in vigentes] == [0, 1, 2]
        assert [p.analytics for p in vigentes] == [False, False, True]

    def test_la_licencia_usa_el_tope_vigente(self, monkeypatch):
        monkeypatch.setattr(plans, "techo_dia", lambda: 40)
        assert plans.daily_limit_for_plan("elite") == 16
        assert plans.daily_limit_for_plan("hack") is None


class TestPoolFeedsPlans:
    def test_techo_real_cuenta_los_guests_vivos(self, tmp_path, monkeypatch):
        from app.guests import pool

        db = tmp_path / "guests.db"
        conn = sqlite3.connect(db)
        # T-27: sin region conocida un guest no es reclamable, asi que la
        # tabla de la prueba declara la columna y la rellena.
        conn.execute(
            "CREATE TABLE guest (uid TEXT PRIMARY KEY, state TEXT NOT NULL,"
            " region TEXT NOT NULL DEFAULT '',"
            " last_used_at TEXT NOT NULL DEFAULT '')"
        )
        for uid, state in (
            ("a", "libre"),
            ("b", "libre"),
            ("c", "ocupada"),
            ("d", "durmiendo"),
            ("e", "quemada"),
        ):
            conn.execute(
                "INSERT INTO guest (uid, state, region) VALUES (?,?,?)",
                (uid, state, "BR"),
            )
        conn.commit()
        conn.close()

        health = pool.pool_health(path=db)
        assert health.vivas == 4
        # T-13: solo ``libre`` con cooldown vencido es reclamable; la tabla de
        # prueba no tiene columna de cooldown, asi que las dos libres cuentan.
        assert health.techo_real == 2
        assert health.no_reclamables == 2
        assert health.techo_dia == 8
        assert health.libres == 2

        monkeypatch.setattr(pool, "guests_db_path", lambda: db)
        monkeypatch.setattr(plans, "techo_dia", lambda: pool.pool_health().techo_dia)
        assert sum(p.likes_per_day for p in plans.current_plans()) == 8

    def test_sin_base_el_pool_es_cero_y_no_crea_ficheros(self, tmp_path):
        from app.guests import pool

        missing = tmp_path / "no-existe.db"
        health = pool.pool_health(path=missing)
        assert health.techo_real == 0
        assert not missing.exists()


class TestNoOldCeilings:
    def test_la_pagina_de_planes_no_repite_los_topes_viejos(self, client):
        body = client.get("/planes").text
        for viejo in ("1500", "3500", "6000", "1.500", "3.500", "6.000"):
            assert viejo not in body

    def test_la_pagina_dice_hasta_y_no_una_promesa_fija(self, client, monkeypatch):
        monkeypatch.setattr("app.plans_page.capacity_in_calibration", lambda: False)
        body = client.get("/planes").text
        assert "hasta" in body
        assert "según disponibilidad" in body

    def test_el_contador_medido_de_t02_sigue(self, client):
        body = client.get("/planes").text
        assert "likes entregados y verificados" in body


@pytest.mark.parametrize("techo", [0, 1, 40, 100, 1000])
def test_suma_exacta_en_cualquier_techo(techo):
    assert sum(plans.split_caps(techo)) == techo
