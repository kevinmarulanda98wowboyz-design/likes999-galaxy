"""Anomaly and discrepancy detection for the profile observer (M52).

Every finding is an :class:`Anomaly` with a stable ``code``, a severity, the
evidence that triggered it, the rule that fired and the steps to reproduce it.
The detector is pure: it reads objects and returns findings. It never performs
I/O, so every anomaly is deterministically reproducible from a fixture.

The central discipline is the one M50 and M51 established: **an observed change
is not an explanation.** A counter that differs between two readings is a
*discrepancy to explain*, not a delivery; a value that is lower than another is
not "a cache" unless something else supports it. Where the cause is a guess, the
finding carries ``hypothesis=True`` and says so in the text.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from enum import Enum
from typing import Iterable, Sequence

from .profile_readings import Reading, ReadingProvenance, ReadingStatus


class Severity(str, Enum):
    """How much a finding should worry the operator."""

    INFO = "info"
    BAJA = "baja"
    MEDIA = "media"
    ALTA = "alta"
    CRITICA = "critica"


#: Ordering for sorting/reporting, weakest first.
_SEVERITY_ORDER = (
    Severity.INFO,
    Severity.BAJA,
    Severity.MEDIA,
    Severity.ALTA,
    Severity.CRITICA,
)


@dataclass(frozen=True)
class Anomaly:
    """One detected discrepancy.

    ``hypothesis`` marks a finding whose *cause* is a guess: the observation is
    real, the explanation is not proven. A reader must never treat a hypothesis
    as a fact.
    """

    code: str
    severity: Severity
    title: str
    rule: str
    detail: str
    evidence: dict = field(default_factory=dict)
    steps: tuple[str, ...] = ()
    hypothesis: bool = False

    def to_dict(self) -> dict:
        return {
            "code": self.code,
            "severity": self.severity.value,
            "title": self.title,
            "rule": self.rule,
            "detail": self.detail,
            "evidence": self.evidence,
            "steps": list(self.steps),
            "hypothesis": self.hypothesis,
        }


def _sorted_by_severity(anomalies: Iterable[Anomaly]) -> list[Anomaly]:
    return sorted(
        anomalies,
        key=lambda a: (_SEVERITY_ORDER.index(a.severity), a.code),
        reverse=True,
    )


# --------------------------------------------------------------------------- #
# Reading-level rules
# --------------------------------------------------------------------------- #
def detect_reading_anomalies(readings: Sequence[Reading]) -> list[Anomaly]:
    """Apply every per-reading and cross-reading rule. Deterministic."""
    found: list[Anomaly] = []
    for index, reading in enumerate(readings):
        found.extend(_per_reading(index, reading))
    found.extend(_cross_reading(readings))
    return _sorted_by_severity(found)


def _per_reading(index: int, r: Reading) -> list[Anomaly]:
    out: list[Anomaly] = []
    ev = {"index": index, "reading": r.to_dict()}

    # A01 — the source answered about another account.
    if r.identity_mismatch:
        out.append(
            Anomaly(
                code="A01_IDENTITY_MISMATCH",
                severity=Severity.CRITICA,
                title="El perfil devuelto pertenece a otro UID",
                rule="reported_uid != target_uid",
                detail=(
                    f"Se pidio el UID {r.target_uid} y la fuente reporto "
                    f"{r.reported_uid}. La lectura no puede atribuirse al objetivo."
                ),
                evidence=ev,
                steps=(
                    "Ejecutar SNAPSHOT con el UID objetivo configurado.",
                    "Comparar reported_uid con target_uid en el registro.",
                ),
            )
        )

    # A02 — the identity issuer is not the game.
    if r.reported_uid_issuer and r.reported_uid_issuer != "free_fire":
        out.append(
            Anomaly(
                code="A02_FOREIGN_IDENTITY_ISSUER",
                severity=Severity.ALTA,
                title="La identidad reportada pertenece a otro emisor",
                rule="reported_uid_issuer not in {'free_fire'}",
                detail=(
                    f"El emisor reportado es '{r.reported_uid_issuer}', no 'free_fire'. "
                    "Un id social no identifica al UID del juego."
                ),
                evidence=ev,
                steps=("Revisar reported_uid_issuer en el registro de la sesion.",),
            )
        )

    # A03 — region missing or unexpected.
    if r.status in (ReadingStatus.VALIDA, ReadingStatus.PARCIAL):
        if not r.region:
            out.append(
                Anomaly(
                    code="A03_REGION_MISSING",
                    severity=Severity.MEDIA,
                    title="La fuente no declara la region",
                    rule="region == '' with a usable profile",
                    detail="Sin region no se puede comprobar la coherencia de la lectura.",
                    evidence=ev,
                    steps=("Configurar region explicitamente y repetir SNAPSHOT.",),
                )
            )
        elif r.region_mismatch:
            out.append(
                Anomaly(
                    code="A04_REGION_MISMATCH",
                    severity=Severity.BAJA,
                    title="La region reportada difiere de la solicitada",
                    rule="requested_region != region",
                    detail=(
                        f"Se pidio '{r.requested_region}' y el perfil declara "
                        f"'{r.region}'. Es informativo, no un error: solo la region "
                        "del perfil es autoritativa."
                    ),
                    evidence=ev,
                    steps=("Comprobar la region del perfil en el registro.",),
                )
            )

    # A05 — a successful HTTP code carrying an error outcome.
    if r.http_status == 200 and r.status in (ReadingStatus.ERROR, ReadingStatus.SIN_DATO):
        out.append(
            Anomaly(
                code="A05_HTTP200_WITH_ERROR_BODY",
                severity=Severity.ALTA,
                title="HTTP 200 con un cuerpo de error",
                rule="http_status == 200 and status in {error, sin_dato}",
                detail=(
                    "La respuesta fue 200 pero no traia un contador utilizable "
                    f"(error_code={r.error_code or 'n/d'}). Un 200 no es exito."
                ),
                evidence=ev,
                steps=(
                    "Revisar el cuerpo de la respuesta del proveedor.",
                    "No tratar el 200 como una lectura valida.",
                ),
            )
        )

    # A06 — an empty value read as a real zero.
    if r.likes == 0 and (r.incomplete or r.status is not ReadingStatus.VALIDA):
        out.append(
            Anomaly(
                code="A06_EMPTY_READ_AS_ZERO",
                severity=Severity.ALTA,
                title="Datos vacios interpretados como un cero valido",
                rule="likes == 0 and (incomplete or status != valida)",
                detail=(
                    "El contador aparece como 0 en una lectura que no es completa. "
                    "Un campo ausente no es un cero real."
                ),
                evidence=ev,
                steps=(
                    "Comprobar si la fuente expone el campo del contador.",
                    "No registrar 0 cuando el campo esta ausente.",
                ),
            )
        )

    # A07 — a response marked valid without a verifiable identity.
    if r.status is ReadingStatus.VALIDA and not r.reported_uid:
        out.append(
            Anomaly(
                code="A07_PARTIAL_AS_COMPLETE",
                severity=Severity.ALTA,
                title="Lectura marcada valida sin identidad reportada",
                rule="status == valida and reported_uid == ''",
                detail=(
                    "La lectura se marca valida pero la fuente no dijo a que cuenta "
                    "corresponde. No es una lectura completa."
                ),
                evidence=ev,
                steps=("Revisar reported_uid en el registro.",),
            )
        )

    # A16 — a partial profile whose counter is nonetheless complete. Informational:
    # a partial *profile* is not a partial *counter*, but the operator should know.
    if r.incomplete and r.status is ReadingStatus.VALIDA:
        out.append(
            Anomaly(
                code="A16_PARTIAL_PROFILE_COUNTER_OK",
                severity=Severity.INFO,
                title="Perfil parcial pero contador disponible",
                rule="incomplete and status == valida",
                detail=(
                    "La respuesta es parcial (faltan secciones del perfil) pero el "
                    "contador si esta disponible; la lectura del contador es completa."
                ),
                evidence=ev,
                steps=("No es un error; se registra para trazabilidad.",),
            )
        )

    # A08 — a value that may be served from an old cache (hypothesis).
    if r.from_cache or (r.stale and r.provenance is ReadingProvenance.CACHE):
        out.append(
            Anomaly(
                code="A08_POSSIBLE_STALE_CACHE",
                severity=Severity.MEDIA,
                title="Posible lectura desde cache antigua",
                rule="from_cache or (stale and provenance == cache)",
                detail=(
                    f"La lectura tiene {int(r.age_seconds())}s y se declara de cache. "
                    "Hipotesis: puede estar desactualizada; no se afirma."
                ),
                evidence=ev,
                steps=(
                    "Comparar con una lectura fresca del mismo UID.",
                    "No concluir causalidad a partir de una lectura de cache.",
                ),
                hypothesis=True,
            )
        )

    # A09 — a stale reading presented as current.
    if r.stale and not r.from_cache:
        out.append(
            Anomaly(
                code="A09_STALE_READING",
                severity=Severity.BAJA,
                title="Lectura antigua",
                rule="age > stale_after_seconds",
                detail=f"La lectura tiene {int(r.age_seconds())}s; supera la ventana de frescura.",
                evidence=ev,
                steps=("Registrar lecturas nuevas antes de concluir.",),
            )
        )

    # A10 — a timestamp in the future.
    if r.age_seconds() < -5:
        out.append(
            Anomaly(
                code="A10_TIME_INCONSISTENT",
                severity=Severity.MEDIA,
                title="Marca temporal en el futuro",
                rule="age_seconds < -5",
                detail=(
                    f"La lectura se fecha {int(-r.age_seconds())}s en el futuro; el "
                    "reloj o la fuente no son fiables."
                ),
                evidence=ev,
                steps=("Comprobar el reloj del sistema y el de la fuente.",),
            )
        )
    return out


def _cross_reading(readings: Sequence[Reading]) -> list[Anomaly]:
    """Rules that compare readings to each other. Order-sensitive."""
    out: list[Anomaly] = []
    ordered = list(readings)

    # A11 — out of order.
    for i in range(1, len(ordered)):
        prev, cur = ordered[i - 1], ordered[i]
        if cur.observed_at < prev.observed_at:
            out.append(
                Anomaly(
                    code="A11_OUT_OF_ORDER",
                    severity=Severity.MEDIA,
                    title="Lecturas fuera de orden",
                    rule="observed_at decreases between consecutive readings",
                    detail=(
                        f"La lectura {i} es anterior a la {i - 1}; el orden de "
                        "captura no es monotono."
                    ),
                    evidence={
                        "prev_at": prev.observed_at.isoformat(),
                        "cur_at": cur.observed_at.isoformat(),
                    },
                    steps=("Revisar el orden de escritura del registro.",),
                )
            )

    # A12 — duplicate events.
    seen: dict[tuple, int] = {}
    for i, r in enumerate(ordered):
        key = (r.observed_at.isoformat(), r.likes, r.source, r.status.value)
        if key in seen:
            out.append(
                Anomaly(
                    code="A12_DUPLICATE_EVENT",
                    severity=Severity.BAJA,
                    title="Evento duplicado",
                    rule="identical (at, likes, source, status) seen twice",
                    detail=f"Las lecturas {seen[key]} y {i} son identicas en el tiempo y el valor.",
                    evidence={"first_index": seen[key], "second_index": i},
                    steps=("Comprobar que no se recaptura la misma lectura.",),
                )
            )
        else:
            seen[key] = i

    # A13 — two sources disagree.
    for i in range(len(ordered)):
        for j in range(i + 1, len(ordered)):
            a, b = ordered[i], ordered[j]
            if a.likes is None or b.likes is None:
                continue
            if a.source == b.source:
                continue
            gap = abs((a.observed_at - b.observed_at).total_seconds())
            if gap <= 120 and a.likes != b.likes:
                out.append(
                    Anomaly(
                        code="A13_SOURCE_DIVERGENCE",
                        severity=Severity.ALTA,
                        title="Dos fuentes muestran contadores distintos",
                        rule="different source, within 120s, different likes",
                        detail=(
                            f"'{a.source}'={a.likes} y '{b.source}'={b.likes} a "
                            f"{int(gap)}s de distancia. Una de las dos esta "
                            "desactualizada, o no miden lo mismo."
                        ),
                        evidence={
                            "a": {"source": a.source, "likes": a.likes},
                            "b": {"source": b.source, "likes": b.likes},
                            "gap_seconds": gap,
                        },
                        steps=(
                            "Repetir ambas lecturas casi a la vez.",
                            "Determinar cual fuente es autoritativa.",
                        ),
                    )
                )

    # A14 — identity drift (nickname/level changed for the same target).
    for i in range(1, len(ordered)):
        prev, cur = ordered[i - 1], ordered[i]
        if prev.nickname and cur.nickname and prev.nickname != cur.nickname:
            out.append(
                Anomaly(
                    code="A14_IDENTITY_DRIFT",
                    severity=Severity.MEDIA,
                    title="El apodo cambio entre lecturas",
                    rule="nickname differs between readings of the same target",
                    detail=(
                        f"Apodo '{prev.nickname}' -> '{cur.nickname}'. Puede ser un "
                        "cambio real o una identidad equivocada."
                    ),
                    evidence={"before": prev.nickname, "after": cur.nickname},
                    steps=("Confirmar el UID en cada lectura; no asumir continuidad.",),
                    hypothesis=True,
                )
            )
        if prev.level is not None and cur.level is not None and prev.level != cur.level:
            out.append(
                Anomaly(
                    code="A15_LEVEL_DRIFT",
                    severity=Severity.BAJA,
                    title="El nivel cambio entre lecturas",
                    rule="level differs between readings of the same target",
                    detail=f"Nivel {prev.level} -> {cur.level}.",
                    evidence={"before": prev.level, "after": cur.level},
                    steps=("Verificar que el UID observado es el mismo.",),
                )
            )
    return out


# --------------------------------------------------------------------------- #
# Evidence-level rules (the M51 contract)
# --------------------------------------------------------------------------- #
def detect_evidence_anomalies(evidences: Sequence[dict]) -> list[Anomaly]:
    """Apply the M51 evidence rules to a set of dispatch evidence claims.

    Each item is a mapping with ``kind``, ``reference``, ``uid``, ``region``,
    ``provider``, ``received_at`` (ISO or ``None``) and optionally
    ``signature_verified``. The rules refuse to let a weak claim look strong.
    """
    out: list[Anomaly] = []
    seen_refs: dict[tuple[str, str], int] = {}

    for index, ev in enumerate(evidences):
        kind = str(ev.get("kind", "none")).lower()
        reference = str(ev.get("reference", "") or "")
        uid = str(ev.get("uid", "") or "")
        region = str(ev.get("region", "") or "").upper()
        target_uid = str(ev.get("target_uid", uid) or "")
        received = ev.get("received_at")
        sig_ok = bool(ev.get("signature_verified", False))
        base = {"index": index, "evidence": dict(ev)}

        # A20 — a caller claim presented as provider evidence.
        if kind == "caller_claim" and ev.get("presented_as") in ("provider_ack", "signed"):
            out.append(
                Anomaly(
                    code="A20_CALLER_CLAIM_AS_PROVIDER",
                    severity=Severity.CRITICA,
                    title="Una afirmacion del llamador se presenta como evidencia del proveedor",
                    rule="kind == caller_claim and presented_as in {provider_ack, signed}",
                    detail=(
                        "Una referencia aportada por el propio llamador no es prueba "
                        "de que el proveedor ejecutara nada."
                    ),
                    evidence=base,
                    steps=(
                        "Comparar kind real con presented_as.",
                        "No confirmar sin evidencia producida por el proveedor.",
                    ),
                )
            )

        # A21 — provider ack with the wrong uid.
        if kind == "provider_ack" and uid and target_uid and uid != target_uid:
            out.append(
                Anomaly(
                    code="A21_ACK_WRONG_UID",
                    severity=Severity.CRITICA,
                    title="Evidencia del proveedor para otro UID",
                    rule="kind == provider_ack and evidence.uid != target_uid",
                    detail=f"La evidencia es de {uid} y la operacion es de {target_uid}.",
                    evidence=base,
                    steps=("Comprobar el uid de la evidencia frente al de la operacion.",),
                )
            )

        # A22 — provider ack with the wrong region.
        if kind == "provider_ack" and region and ev.get("target_region"):
            if region != str(ev["target_region"]).upper():
                out.append(
                    Anomaly(
                        code="A22_ACK_WRONG_REGION",
                        severity=Severity.ALTA,
                        title="Evidencia del proveedor para otra region",
                        rule="kind == provider_ack and evidence.region != target_region",
                        detail=f"Evidencia en {region}; operacion en {ev['target_region']}.",
                        evidence=base,
                        steps=("Comprobar la region de la evidencia.",),
                    )
                )

        # A23 — empty provider reference.
        if kind in ("provider_ack", "signed") and not reference:
            out.append(
                Anomaly(
                    code="A23_EMPTY_PROVIDER_REFERENCE",
                    severity=Severity.ALTA,
                    title="Evidencia del proveedor sin referencia",
                    rule="kind in {provider_ack, signed} and reference == ''",
                    detail="Una aceptacion sin identificador no es evidencia verificable.",
                    evidence=base,
                    steps=("Registrar el identificador devuelto por el proveedor.",),
                )
            )

        # A24 — signed but the signature was not verified.
        if kind == "signed" and not sig_ok:
            out.append(
                Anomaly(
                    code="A24_UNVERIFIED_SIGNATURE",
                    severity=Severity.ALTA,
                    title="Evidencia firmada sin firma verificada",
                    rule="kind == signed and not signature_verified",
                    detail="Una firma sin verificar no confirma nada.",
                    evidence=base,
                    steps=("Verificar la firma con la clave publicada por el proveedor.",),
                )
            )

        # A25 — expired evidence.
        if received:
            try:
                when = dt.datetime.fromisoformat(str(received).replace("Z", "+00:00"))
                if when.tzinfo is None:
                    when = when.replace(tzinfo=dt.timezone.utc)
                age = (dt.datetime.now(dt.timezone.utc) - when).total_seconds()
                if age > 600:
                    out.append(
                        Anomaly(
                            code="A25_EXPIRED_EVIDENCE",
                            severity=Severity.MEDIA,
                            title="Evidencia expirada",
                            rule="age(received_at) > 600s",
                            detail=f"La evidencia llego hace {int(age)}s.",
                            evidence=base,
                            steps=("No vincular una evidencia antigua a una lectura nueva.",),
                        )
                    )
            except (ValueError, TypeError):
                out.append(
                    Anomaly(
                        code="A26_EVIDENCE_TIME_UNPARSEABLE",
                        severity=Severity.BAJA,
                        title="Marca temporal de evidencia ilegible",
                        rule="received_at not ISO-8601",
                        detail=f"received_at={received!r} no se pudo interpretar.",
                        evidence=base,
                        steps=("Guardar received_at en ISO-8601 UTC.",),
                    )
                )

        # A27 — a reference reused across operations.
        if reference:
            key = (kind, reference)
            if key in seen_refs:
                out.append(
                    Anomaly(
                        code="A27_REUSED_REFERENCE",
                        severity=Severity.ALTA,
                        title="Referencia de proveedor reutilizada",
                        rule="same (kind, reference) seen for more than one operation",
                        detail=f"La referencia '{reference}' aparece en mas de una operacion.",
                        evidence={**base, "first_index": seen_refs[key]},
                        steps=("Exigir un identificador unico por operacion.",),
                    )
                )
            else:
                seen_refs[key] = index

    return _sorted_by_severity(out)


def detect_confirmation_without_evidence(
    *, claimed_confirmed: bool, evidence_kind: str, evidence_valid: bool
) -> list[Anomaly]:
    """A result claimed confirmed with evidence too weak to support it."""
    if not claimed_confirmed:
        return []
    if evidence_kind == "provider_ack" and evidence_valid:
        return []
    return [
        Anomaly(
            code="A30_CONFIRMATION_WITHOUT_EVIDENCE",
            severity=Severity.CRITICA,
            title="Confirmacion sin evidencia suficiente",
            rule="claimed_confirmed and not (provider_ack and valid)",
            detail=(
                f"Se afirma confirmado con evidencia '{evidence_kind}' "
                f"(valida={evidence_valid}). No se sostiene."
            ),
            evidence={"evidence_kind": evidence_kind, "evidence_valid": evidence_valid},
            steps=(
                "Revisar la evidencia que respalda la confirmacion.",
                "Degradar a cambio_observado si no hay evidencia del proveedor.",
            ),
        )
    ]


def detect_claim_vs_measurement(
    *, reported_likes: int | None, measured_likes: int | None
) -> list[Anomaly]:
    """What a tool *claims* versus what the observer could *verify*."""
    if reported_likes is None or measured_likes is None:
        return []
    if reported_likes == measured_likes:
        return []
    return [
        Anomaly(
            code="A31_CLAIM_VS_MEASUREMENT",
            severity=Severity.ALTA,
            title="La cifra reportada no coincide con la medida",
            rule="reported_likes != measured_likes",
            detail=(
                f"Se reporto {reported_likes} y el observador midio {measured_likes}. "
                "La medicion manda; la afirmacion no."
            ),
            evidence={
                "reported_likes": reported_likes,
                "measured_likes": measured_likes,
            },
            steps=(
                "Registrar ambas cifras por separado.",
                "No presentar la reportada como confirmada.",
            ),
        )
    ]


__all__ = [
    "Anomaly",
    "Severity",
    "detect_claim_vs_measurement",
    "detect_confirmation_without_evidence",
    "detect_evidence_anomalies",
    "detect_reading_anomalies",
]
