"""T-48 — contrato del refresco: ``token`` o ``credencial``.

El YAML declara una de dos estrategias en ``endpoints.refresh.modo``:

``token``
    El comportamiento de siempre: se envía el ``refreshToken`` guardado.

``credencial``
    Garena pide ``uid`` + ``password``. El backup del teléfono **no** sirve
    (nunca guarda la contraseña), así que la fila solo se puede completar con
    la contraseña del invitado cedida por el voluntario. Se guarda cifrada
    (AES-GCM) en ``guest.guest_password`` y **nunca** se imprime.

Una fila en modo ``credencial`` sin contraseña pero con ``refreshToken`` cae
al modo ``token``. Sin ninguna de las dos credenciales no se quema: pasa a
``revocada`` con motivo ``guest:sin_password``, porque se puede completar más
tarde sin volver a pedir el token.
"""

from __future__ import annotations

from dataclasses import dataclass

from . import garena

MODOS = garena.REFRESH_MODOS
DEFAULT_MODE = "token"

#: Estados de un intento de refresco.
STATUS_RENOVADO = "renovado"
STATUS_CREDENCIAL_AUSENTE = "sin_password"
STATUS_PENDIENTE = "pendiente"
STATUS_FALLIDO = "fallido"

#: Alias de los tokens en la respuesta del servicio.
_ACCESS_KEYS = ("access_token", "accessToken", "authToken")
_REFRESH_KEYS = ("refresh_token", "refreshToken")


def mode_of(endpoints) -> str:
    """Modo declarado para ``refresh``. Un valor raro cae a ``token``."""
    endpoint = None
    if isinstance(endpoints, dict):
        endpoint = endpoints.get("refresh")
    modo = str(getattr(endpoint, "modo", DEFAULT_MODE) or DEFAULT_MODE).strip().lower()
    return modo if modo in MODOS else DEFAULT_MODE


@dataclass(frozen=True)
class RefreshOutcome:
    status: str
    detail: str = ""
    access_token: str = ""
    refresh_token: str = ""

    @property
    def renewed(self) -> bool:
        return self.status == STATUS_RENOVADO

    def to_dict(self) -> dict:
        """Sin tokens: solo estado y motivo."""
        return {"status": self.status, "detail": self.detail}


def _token_from(data: dict, keys: tuple[str, ...]) -> str:
    if not isinstance(data, dict):
        return ""
    for key in keys:
        value = str(data.get(key) or "").strip()
        if value:
            return value
    return ""


def renew(
    client,
    *,
    modo: str,
    refresh_token: str = "",
    uid: str = "",
    password: str = "",
    retries: int = 0,
) -> RefreshOutcome:
    """Ejecuta un refresco. Nunca lanza por un fallo del servicio.

    ``retries`` solo se usa en modo ``token`` (el comportamiento histórico);
    una credencial rechazada no se reintenta: es un error de datos, no de red.
    """
    modo = str(modo or DEFAULT_MODE).strip().lower()
    if modo not in MODOS:
        modo = DEFAULT_MODE

    # Un guest con refresh token pero sin contraseña puede seguir el camino
    # historico de token. Solo se conserva ``credencial`` cuando no hay
    # ninguna de las dos credenciales, para no revocar una fila recuperable.
    if (
        modo == "credencial"
        and not str(password or "").strip()
        and str(refresh_token or "").strip()
    ):
        modo = "token"

    if modo == "credencial":
        if not str(password or "").strip():
            return RefreshOutcome(STATUS_CREDENCIAL_AUSENTE, detail="guest:sin_password")
        try:
            response = client.refresh_with_password(str(uid), str(password))
        except garena.EndpointPending:
            return RefreshOutcome(STATUS_PENDIENTE, detail="refresh_pendiente")
        except (
            garena.GarenaAuthError,
            garena.GarenaRejectedError,
            garena.GarenaTransportError,
            garena.GarenaServerError,
        ) as exc:
            return RefreshOutcome(STATUS_FALLIDO, detail=type(exc).__name__)
        data = getattr(response, "data", {}) or {}
        new_access = _token_from(data, _ACCESS_KEYS)
        new_refresh = _token_from(data, _REFRESH_KEYS)
        if not new_access:
            return RefreshOutcome(STATUS_FALLIDO, detail="guest:token_vacio")
        return RefreshOutcome(
            STATUS_RENOVADO,
            access_token=new_access,
            refresh_token=new_refresh,
        )

    if not str(refresh_token or "").strip():
        return RefreshOutcome(STATUS_FALLIDO, detail="guest:sin_refresh")
    for _ in range(max(0, int(retries)) + 1):
        try:
            response = client.refresh(refresh_token)
            data = getattr(response, "data", {}) or {}
            new_access = _token_from(data, _ACCESS_KEYS)
            new_refresh = _token_from(data, _REFRESH_KEYS)
            if not new_access:
                return RefreshOutcome(STATUS_FALLIDO, detail="guest:token_vacio")
            return RefreshOutcome(
                STATUS_RENOVADO,
                access_token=new_access,
                refresh_token=new_refresh,
            )
        except garena.EndpointPending:
            return RefreshOutcome(STATUS_PENDIENTE, detail="refresh_pendiente")
        except (
            garena.GarenaAuthError,
            garena.GarenaRejectedError,
            garena.GarenaTransportError,
            garena.GarenaServerError,
        ):
            continue
    return RefreshOutcome(STATUS_FALLIDO, detail="guest:refresh_fallido")


__all__ = [
    "DEFAULT_MODE",
    "MODOS",
    "RefreshOutcome",
    "STATUS_FALLIDO",
    "STATUS_PENDIENTE",
    "STATUS_RENOVADO",
    "STATUS_CREDENCIAL_AUSENTE",
    "mode_of",
    "renew",
]
