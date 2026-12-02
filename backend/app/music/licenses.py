"""Politica de licencias musicales de GRIID (Uncommon Ear).

Regla de oro: **nada es publicable por defecto**. Una pista entra en la
biblioteca solo si su licencia permite uso comercial, no exige compartir bajo la
misma licencia y su estado esta verificado. Cualquier dato ausente o
contradictorio excluye la pista: no se interpreta a favor del catalogo.
"""

from __future__ import annotations

from typing import Any

#: Licencias aceptadas para uso comercial dentro de GRIID. ``oga-by-*`` es el
#: equivalente de CC BY para obras de audio de Open Game Art.
ALLOWED_LICENSE_IDS = frozenset(
    {"cc0", "cc-by-3.0", "cc-by-4.0", "oga-by-3.0", "oga-by-4.0"}
)

#: Licencias que requieren atribucion visible en la publicacion.
CREDIT_REQUIRED_IDS = frozenset({"cc-by-3.0", "cc-by-4.0", "oga-by-3.0", "oga-by-4.0"})

REASON_LICENSE_MISSING = "licencia_ausente"
REASON_LICENSE_NOT_ALLOWED = "licencia_no_permitida"
REASON_NOT_COMMERCIAL = "sin_uso_comercial"
REASON_SHARE_ALIKE = "share_alike"
REASON_UNVERIFIED = "licencia_no_verificada"
REASON_CREDIT_MISSING = "credito_ausente"


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def evaluate(raw: Any) -> dict[str, Any]:
    """Clasifica una pista del proveedor segun su licencia.

    Devuelve ``allowed`` y, cuando no lo esta, ``reason`` con un codigo estable.
    Tambien devuelve los campos legales ya normalizados para guardarlos tal cual.
    """
    data = raw if isinstance(raw, dict) else {}
    license_raw = data.get("license") if isinstance(data.get("license"), dict) else {}
    terms_raw = data.get("terms") if isinstance(data.get("terms"), dict) else {}
    license_id = _text(license_raw.get("id"))
    license_name = _text(license_raw.get("name"))
    license_url = _text(license_raw.get("url"))
    license_status = _text(license_raw.get("status"))
    commercial = terms_raw.get("commercial")
    share_alike = terms_raw.get("share_alike")
    credit = _text(terms_raw.get("credit"))
    credit_line = _text(data.get("credit_line"))

    legal = {
        "license_id": license_id,
        "license_name": license_name,
        "license_url": license_url,
        "license_status": license_status,
        "terms_commercial": commercial if isinstance(commercial, bool) else None,
        "terms_credit": credit,
        "terms_share_alike": share_alike if isinstance(share_alike, bool) else None,
        "attribution": _text(data.get("attribution")),
        "credit_line": credit_line,
        "source_page": _text(data.get("source_page")),
        "page_url": _text(data.get("page_url")),
    }

    def reject(reason: str) -> dict[str, Any]:
        return {"allowed": False, "reason": reason, **legal}

    if not license_id or not license_name or not license_url:
        return reject(REASON_LICENSE_MISSING)
    if license_id not in ALLOWED_LICENSE_IDS:
        return reject(REASON_LICENSE_NOT_ALLOWED)
    if commercial is not True:
        return reject(REASON_NOT_COMMERCIAL)
    if share_alike is not False:
        return reject(REASON_SHARE_ALIKE)
    if license_status != "verified":
        return reject(REASON_UNVERIFIED)
    needs_credit = credit == "required" or license_id in CREDIT_REQUIRED_IDS
    if needs_credit and not credit_line:
        return reject(REASON_CREDIT_MISSING)

    return {
        "allowed": True,
        "reason": "",
        "credit_required": needs_credit,
        **legal,
    }
