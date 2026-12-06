"""T-13 — techo reclamable, factor diario y region."""

from __future__ import annotations

import datetime as dt
import sqlite3

import pytest

from app.guests import pool, store

NOW = dt.datetime(2026, 4, 1, 9, 0, tzinfo=dt.timezone.utc)


def _db(tmp_path, rows):
    path = tmp_path / "guests.db"
    conn = store.connect(path, create=True)
    store.ensure_schema(conn)
    for index, (state, cooldown, region) in enumerate(rows):
        conn.execute(
            "INSERT INTO guest (uid, access_token_cifrado, refresh_token_cifrado,"
            " key_version, region, state, cooldown_until, last_used_at, creado_en)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (
                f"1000000{index}",
                "x",
                "y",
                "1",
                region,
                state,
                cooldown,
                "2026-03-31T00:00:00+00:00",
                "2026-03-01T00:00:00+00:00",
            ),
        )
    conn.close()
    return path


class TestTecho:
    def test_ocupada_y_durmiendo_no_suman_al_techo(self, tmp_path):
        path = _db(
            tmp_path,
            [
                ("libre", "", "BR"),
                ("libre", "", "BR"),
                ("ocupada", "", "BR"),
                ("durmiendo", "", "BR"),
                ("libre", "2027-01-01T00:00:00+00:00", "BR"),  # cooldown futuro
            ],
        )
        health = pool.pool_health(now=NOW, path=path)
        assert health.vivas == 5
        assert health.reclamables == 2
        assert health.techo_real == 2
        assert health.no_reclamables == 3

    def test_techo_dia_aplica_el_factor_cuatro(self, tmp_path):
        path = _db(tmp_path, [("libre", "", "BR")] * 3)
        health = pool.pool_health(now=NOW, path=path)
        assert health.techo_real == 3
        assert health.techo_dia == 12
        assert health.to_dict()["techo_dia"] == 12

    def test_pool_vacio_es_cero_y_la_pagina_se_calibra(self, tmp_path, monkeypatch):
        from app import plans

        empty = tmp_path / "vacio.db"
        assert pool.pool_health(now=NOW, path=empty).techo_dia == 0
        monkeypatch.setattr(plans, "techo_dia", lambda: 0)
        assert plans.capacity_in_calibration() is True
        monkeypatch.setattr(plans, "techo_dia", lambda: 4)
        assert plans.capacity_in_calibration() is False


class TestRegion:
    def test_region_distinta_no_se_reclama(self, tmp_path):
        path = _db(tmp_path, [("libre", "", "SG"), ("libre", "", "BR")])
        conn = store.connect(path)
        try:
            assert store.claim(conn, "999", region="BR", now=NOW) == "10000001"
            assert store.claim(conn, "999", region="BR", now=NOW) is None
            assert store.claim(conn, "999", region="SG", now=NOW) == "10000000"
        finally:
            conn.close()

    def test_sin_region_no_se_reclama_nada_por_error(self, tmp_path):
        path = _db(tmp_path, [("libre", "", "BR")])
        conn = store.connect(path)
        try:
            # El worker rechaza region vacia antes de llegar al claim.
            from app.guests import worker

            outcome = worker.GuestPoolWorker(
                client=object(), db_path=path
            ).dispatch_many(
                order_id="o", target_uid="999", region="", amount=1, now=NOW
            )
            assert outcome.status == "fallido"
            assert outcome.detail == "region_vacia"
        finally:
            conn.close()
