"""Guest pool (GRIID) — tokens de invitado aportados por el dueño.

Módulos:

* :mod:`app.guests.garena` — mapa de endpoints (``config/garena.yaml``) y cliente.
* :mod:`app.guests.pool` — salud del pool y techo real (solo lectura).
* :mod:`app.guests.store` — ``guests.db``: reclamo, ``like_sent`` y ciclo de vida.
* :mod:`app.guests.importer` — importador CSV con cifrado AES-GCM.
* :mod:`app.guests.worker` — despacho de un pedido con un guest del pool.
"""

__all__: list[str] = []
