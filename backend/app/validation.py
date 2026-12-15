"""Input validation and secret redaction helpers."""

from __future__ import annotations

import json
import re

from .config import settings
from .domain import MAX_LIKES_PER_REQUEST

_UID_RE = re.compile(r"^[0-9]+$")

#: Keys whose values must never be persisted or echoed back to clients.
_SENSITIVE_KEY_RE = re.compile(
    r"(pass(word)?|passwd|secret|token|api[_-]?key|authorization|auth|cookie|"
    r"session|credential|signature|private[_-]?key)",
    re.IGNORECASE,
)

#: Anything that looks like a long opaque credential in free text.
_LONG_SECRET_RE = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")

#: ``key: value`` / ``key=value`` pairs whose value must be hidden.
_KEYVALUE_RE = re.compile(
    r"(?P<prefix>[\"']?(?:pass(word)?|passwd|secret|token|api[_-]?key|"
    r"authorization|auth|cookie|session|credential|signature|private[_-]?key)"
    r"[\"']?\s*[:=]\s*)"
    r"(?P<quote>[\"']?)(?P<value>[^\"',}\s]+)(?P=quote)",
    re.IGNORECASE,
)

#: An auth scheme followed by its credential (``Bearer <token>``). The scheme
#: word alone is not a secret, but the value after it is; masking only the
#: scheme would leave the credential in place. This catches tokens shorter than
#: :data:`_LONG_SECRET_RE`'s threshold, which would otherwise slip through.
_AUTH_SCHEME_RE = re.compile(
    r"(?P<scheme>\b(?:bearer|basic|token|apikey)\b)(?P<sep>\s+)(?P<value>[A-Za-z0-9._\-]+)",
    re.IGNORECASE,
)


class ValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def normalize_uid(raw: object) -> str:
    """Return a canonical UID string or raise ``ValidationError``.

    Accepts an int or a string of digits. Rejects anything else: no UUIDs, no
    emails, no account names, no credentials smuggled into the uid field.
    """
    if raw is None:
        raise ValidationError("uid_requerido", "El UID es obligatorio.")

    if isinstance(raw, bool):  # bool is an int subclass; reject explicitly
        raise ValidationError("uid_invalido", "El UID debe ser numerico.")

    if isinstance(raw, int):
        text = str(raw)
    elif isinstance(raw, str):
        text = raw.strip()
    else:
        raise ValidationError("uid_invalido", "El UID debe ser numerico.")

    if not text:
        raise ValidationError("uid_requerido", "El UID es obligatorio.")
    if not _UID_RE.match(text):
        raise ValidationError("uid_invalido", "El UID solo puede contener digitos.")
    if not (settings.uid_min_length <= len(text) <= settings.uid_max_length):
        raise ValidationError(
            "uid_longitud_invalida",
            f"El UID debe tener entre {settings.uid_min_length} y "
            f"{settings.uid_max_length} digitos.",
        )
    # Strip leading zeros to make deduplication stable across representations.
    return str(int(text))


def normalize_region(raw: object) -> str:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise ValidationError("region_requerida", "La region es obligatoria.")
    if not isinstance(raw, str):
        raise ValidationError("region_invalida", "La region debe ser texto.")
    region = raw.strip().upper()
    if region not in settings.allowed_regions:
        raise ValidationError(
            "region_no_soportada",
            f"Region no soportada: {region}. Permitidas: "
            f"{', '.join(settings.allowed_regions)}.",
        )
    return region


def normalize_region_optional(raw: object) -> str:
    """Como :func:`normalize_region`, pero un valor vacio es valido y vale ``""``.

    Existe para los flujos donde el usuario no tiene por que saber su region
    (por ejemplo, potenciar la cuenta solo con el UID). Un valor vacio se guarda
    como "no declarada", nunca se rellena con una region adivinada; un valor
    presente sigue pasando por la misma lista blanca, asi que un codigo
    inventado se rechaza igual.
    """
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return ""
    return normalize_region(raw)


#: Etiquetas de grupo que el cliente usa como si fueran una region. ``LATAM``
#: abarca varios servidores, asi que no se puede enviar como codigo concreto:
#: se resuelve a ``""`` para que el proveedor de solo lectura lo detecte.
_PROFILE_REGION_ALIASES = {
    "EEUU": "US",
    "EE.UU.": "US",
    "EE. UU.": "US",
    "USA": "US",
}


def normalize_profile_region_optional(raw: object) -> str:
    """Region de consulta de perfil, aceptando etiquetas de grupo.

    ``LATAM`` (y sus variantes) no es un servidor: se devuelve ``""`` para que
    la fuente de solo lectura resuelva la region desde el propio perfil. Un
    codigo desconocido sigue rechazandose, igual que en el resto de la API.
    """
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return ""
    value = str(raw).strip().upper()
    if value.startswith("LATAM"):
        return ""
    return normalize_region(_PROFILE_REGION_ALIASES.get(value, value))


def normalize_amount(raw: object) -> int:
    if raw is None:
        return 0
    if isinstance(raw, bool) or not isinstance(raw, int):
        try:
            raw = int(raw)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise ValidationError("cantidad_invalida", "La cantidad debe ser un entero.")
    amount = int(raw)
    if amount < 0:
        raise ValidationError("cantidad_invalida", "La cantidad no puede ser negativa.")
    if amount > MAX_LIKES_PER_REQUEST:
        raise ValidationError(
            "cantidad_excesiva", f"La cantidad maxima es {MAX_LIKES_PER_REQUEST}."
        )
    return amount


def redact(value: object) -> object:
    """Recursively redact credential-looking fields from a JSON-like value."""
    if isinstance(value, dict):
        return {
            key: ("<redactado>" if _SENSITIVE_KEY_RE.search(str(key)) else redact(val))
            for key, val in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        if _SENSITIVE_KEY_RE.search(value):
            return "<redactado>"
        value = _AUTH_SCHEME_RE.sub(
            lambda m: f"{m.group('scheme')}{m.group('sep')}<redactado>", value
        )
        return _LONG_SECRET_RE.sub("<redactado>", value)
    return value


def redact_text(text: str, limit: int = 2000) -> str:
    """Redact a raw text blob (e.g. an error body) and cap its length.

    JSON is parsed and redacted structurally when possible; otherwise a
    best-effort regex pass hides values that follow credential-looking keys and
    any long opaque token.
    """
    if not text:
        return ""
    try:
        parsed = json.loads(text)
    except (ValueError, TypeError):
        # Auth-scheme first: ``Authorization: Bearer <token>`` would otherwise
        # have its scheme consumed by the key/value pass, leaving the token.
        cleaned = _AUTH_SCHEME_RE.sub(
            lambda m: f"{m.group('scheme')}{m.group('sep')}<redactado>", text
        )
        cleaned = _KEYVALUE_RE.sub(r"\g<prefix>\g<quote><redactado>\g<quote>", cleaned)
        cleaned = _LONG_SECRET_RE.sub("<redactado>", cleaned)
    else:
        cleaned = json.dumps(redact(parsed), ensure_ascii=False)
    return cleaned[:limit]
