"""M64 — Capa Repository: interfaz comun, adaptador SQLite y hueco PostgreSQL.

Motivacion
----------
Hoy la persistencia esta repartida: SQLAlchemy sobre SQLite para solicitudes,
clientes y auditoria; :class:`app.task_queue.TaskQueue` para trabajos;
:class:`app.target_cooldown.TargetCooldown` para el cooldown por UID. Esta capa
da **una interfaz** a esas operaciones para que el resto del codigo no dependa
de cual de ellas usa.

Decisiones
----------
* **Se reutiliza lo existente; no se reescribe.** ``SQLiteRepository`` delega en
  los modulos actuales. No se duplica el esquema ni se migra ningun dato.
* **PostgreSQL queda como adaptador separado y explicito.** ``PostgresRepository``
  existe pero **no esta implementado**: cualquier metodo lanza
  :class:`RepositoryNotImplemented`. No se declara que funciona.
* **La seleccion de backend es explicita.** ``make_repository`` lee
  ``LIKES999_DATABASE_TYPE``. Si vale ``postgres`` sin implementacion valida,
  **falla de forma segura**; nunca cae en silencio a SQLite.
* **Sin dependencias nuevas.** Se usa SQLAlchemy (ya presente) y ``sqlite3`` de
  la biblioteca estandar; nada asincrono incompatible con el codigo actual.
"""

from __future__ import annotations

import abc
import datetime as dt
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import ApiClient, AuditEvent, LikeRequest, OrderEventRow, begin_immediate
from .domain import RequestStatus
from .licenses import LicenseError, reserve_quota
from .order_events import derive_event_id
from .providers import get_provider
from .target_cooldown import CooldownDecision, TargetCooldown
from .task_queue import Provenance, Task, TaskQueue
from .validation import normalize_amount, normalize_region, normalize_uid

logger = logging.getLogger("likes999.repository")


class RepositoryError(Exception):
    """Error de la capa de persistencia."""


class RepositoryNotImplemented(RepositoryError):
    """El backend seleccionado no tiene implementacion. Nunca se simula."""


@dataclass(frozen=True)
class ClientRecord:
    """Vista neutra de un cliente, sin acoplarse al ORM."""

    id: int
    name: str
    role: str
    active: bool
    key_prefix: str


@dataclass
class OrderAdmission:
    """Resultado de admitir (o rechazar) una orden, con la orden persistida.

    ``accepted=True`` significa **aceptada y persistida**: la cuota quedo
    reservada, la orden y su evento ``order.queued`` estan en la base de datos.
    **No** significa que se hayan entregado likes: eso lo dira la verificacion,
    y con el proveedor simulado nunca ocurre.
    """

    accepted: bool
    request: LikeRequest | None = None
    task: Task | None = None
    event_id: str = ""
    code: str = ""
    message: str = ""
    http_status: int = 200
    reserved_today: int = 0
    replayed: bool = False
    simulated: bool = True
    confirmed: bool = False

    def to_dict(self) -> dict:
        return {
            "accepted": self.accepted,
            "order_id": self.request.id if self.request else None,
            "task_id": self.task.id if self.task else "",
            "event_id": self.event_id,
            "code": self.code,
            "message": self.message,
            "http_status": self.http_status,
            "reserved_today": self.reserved_today,
            "replayed": self.replayed,
            "simulated": self.simulated,
            "confirmed": self.confirmed,
        }


class BaseRepository(abc.ABC):
    """Operaciones de persistencia que el proyecto necesita de verdad."""

    #: Nombre del backend, para diagnostico.
    backend: str = "abstract"

    # --- Clientes -------------------------------------------------------- #
    @abc.abstractmethod
    def get_client(self, client_id: int) -> ClientRecord | None: ...

    @abc.abstractmethod
    def set_client_active(self, client_id: int, active: bool) -> ClientRecord | None: ...

    # --- Trabajos -------------------------------------------------------- #
    @abc.abstractmethod
    def record_task(self, kind: str, *, idempotency_key: str = "") -> tuple[Task, bool]: ...

    @abc.abstractmethod
    def get_task(self, task_id: str) -> Task | None: ...

    # --- Cooldown -------------------------------------------------------- #
    @abc.abstractmethod
    def check_and_apply_cooldown(self, uid: str) -> CooldownDecision: ...

    # --- Admision de orden (M65) ----------------------------------------- #
    @abc.abstractmethod
    def admit_order(
        self,
        *,
        client: ApiClient,
        uid: object,
        region: object,
        amount: object,
        idempotency_key: str = "",
        task_kind: str = "order",
        now: dt.datetime | None = None,
    ) -> OrderAdmission: ...

    # --- Auditoria ------------------------------------------------------- #
    @abc.abstractmethod
    def record_audit_event(
        self, *, request_id: int, from_status: str, to_status: str, detail: str = ""
    ) -> None: ...


class SQLiteRepository(BaseRepository):
    """Adaptador sobre el esquema SQLite existente.

    No crea tablas nuevas ni altera datos: usa las sesiones SQLAlchemy y los
    almacenes ya presentes. El ``Session`` se inyecta, de modo que el llamante
    controla el ciclo de vida y las transacciones.
    """

    backend = "sqlite"

    def __init__(
        self,
        session: Session,
        *,
        queue: TaskQueue,
        cooldowns: TargetCooldown,
    ) -> None:
        self.session = session
        self.queue = queue
        self.cooldowns = cooldowns

    # --- Clientes -------------------------------------------------------- #
    def get_client(self, client_id: int) -> ClientRecord | None:
        row = self.session.get(ApiClient, client_id)
        return _client_record(row) if row else None

    def set_client_active(self, client_id: int, active: bool) -> ClientRecord | None:
        row = self.session.get(ApiClient, client_id)
        if row is None:
            return None
        row.active = bool(active)
        self.session.commit()
        return _client_record(row)

    # --- Trabajos -------------------------------------------------------- #
    def record_task(self, kind: str, *, idempotency_key: str = "") -> tuple[Task, bool]:
        return self.queue.enqueue(kind, idempotency_key=idempotency_key)

    def get_task(self, task_id: str) -> Task | None:
        try:
            return self.queue.get(task_id)
        except KeyError:
            return None

    # --- Cooldown -------------------------------------------------------- #
    def check_and_apply_cooldown(self, uid: str) -> CooldownDecision:
        return self.cooldowns.acquire(uid)

    # --- Admision de orden (M65) ----------------------------------------- #
    def admit_order(
        self,
        *,
        client: ApiClient,
        uid: object,
        region: object,
        amount: object,
        idempotency_key: str = "",
        task_kind: str = "order",
        now: dt.datetime | None = None,
    ) -> OrderAdmission:
        """Admite una orden en **una sola** transaccion SQLite.

        Orden de los pasos (cada uno puede rechazar sin consumir cuota):

        1. Validar UID, region y cantidad (contrato real del proyecto).
        2. Idempotencia: una clave repetida devuelve la orden original, sin
           consumir cuota de nuevo. Contenido distinto -> conflicto.
        3. Cooldown del UID.
        4. Licencia + reserva de cuota (dentro de la misma transaccion).
        5. Persistir la orden.
        6. Insertar el evento ``order.queued`` en el outbox, en la **misma**
           transaccion, para que orden y evento sean atomicos.
        7. Encolar la tarea real (``TaskQueue``, archivo propio) y **compensar**
           el cooldown si esa persistencia falla: la transaccion de la orden ya
           se confirmo, asi que se deshace explicitamente lo externo a ella.
        """
        moment = now or dt.datetime.now(dt.timezone.utc)
        session = self.session
        idem = str(idempotency_key or "").strip()[:64]

        # 1. Validacion (fuera del bloqueo de escritura: no toca la base).
        try:
            norm_uid = normalize_uid(uid)
            norm_region = normalize_region(region)
            norm_amount = normalize_amount(amount)
        except Exception as exc:  # ValidationError
            return OrderAdmission(
                accepted=False,
                code=getattr(exc, "code", "INVALID_REQUEST"),
                message=getattr(exc, "message", str(exc)),
                http_status=422,
            )

        begin_immediate(session)
        try:
            # 2. Idempotencia.
            if idem:
                prior = session.execute(
                    select(LikeRequest).where(LikeRequest.idempotency_key == idem)
                ).scalars().first()
                if prior is not None:
                    if not self._idempotency_matches(prior, norm_uid, norm_region, norm_amount):
                        session.rollback()
                        return OrderAdmission(
                            accepted=False,
                            code="IDEMPOTENCY_CONFLICT",
                            message=(
                                "La clave de idempotencia ya se uso con un contenido "
                                "diferente; se rechaza para no mezclar operaciones."
                            ),
                            http_status=409,
                        )
                    session.commit()
                    return OrderAdmission(
                        accepted=False,
                        request=prior,
                        code="idempotencia_duplicada",
                        message="Ya existe una orden con esta clave; se devuelve la original.",
                        http_status=200,
                        replayed=True,
                    )

            # 3. Cooldown del UID, antes de consumir cuota.
            decision = self.cooldowns.acquire(norm_uid, now=moment)
            if not decision.acquired:
                session.rollback()
                return OrderAdmission(
                    accepted=False,
                    code=decision.code or "TARGET_COOLDOWN_ACTIVE",
                    message=decision.message,
                    http_status=429,
                )

            cooldown_uid = norm_uid
            try:
                # 4. Licencia + reserva de cuota, en la misma transaccion.
                reserved = reserve_quota(session, client, norm_amount, now=moment)

                # 5. Persistir la orden. El proveedor se toma de la configuracion
                #    vigente (simulado); nunca de la peticion.
                _prov = get_provider(settings.active_provider)
                req = LikeRequest(
                    uid=norm_uid,
                    region=norm_region,
                    status=RequestStatus.SOLICITADO.value,
                    provider=_prov.key,
                    provider_version=_prov.version,
                    source="api_client",
                    requested_amount=norm_amount,
                    actor=client.name,
                    idempotency_key=idem,
                )
                session.add(req)
                session.flush()

                # 6. Evento order.queued en la MISMA transaccion (outbox).
                correlation = idem or f"req-{req.id}"
                event_id = derive_event_id(correlation, str(req.id), "order.queued")
                session.add(
                    OrderEventRow(
                        event_id=event_id,
                        event="order.queued",
                        correlation_id=correlation,
                        order_id=str(req.id),
                        at=moment.astimezone(dt.timezone.utc).isoformat(),
                        payload=json.dumps(
                            {
                                "order_id": req.id,
                                "status": req.status,
                                "uid": norm_uid,
                                "region": norm_region,
                                "requested_amount": norm_amount,
                                "simulated": bool(settings.dry_run),
                                "confirmed": False,
                            },
                            ensure_ascii=False,
                            sort_keys=True,
                        ),
                        delivered=0,
                        attempts=0,
                        note="webhooks deshabilitados: persistido para auditoria",
                    )
                )
                session.add(
                    AuditEvent(
                        request_id=req.id,
                        from_status="",
                        to_status=req.status,
                        detail="Orden aceptada y cuota reservada.",
                    )
                )
                session.flush()
                session.commit()
            except LicenseError as exc:
                session.rollback()
                # El cooldown se tomo *antes* de la reserva; como la orden no se
                # acepto, se compensa para no dejar un cooldown por una solicitud
                # rechazada.
                self.cooldowns.release(cooldown_uid)
                return OrderAdmission(
                    accepted=False,
                    code=exc.code,
                    message=exc.message,
                    http_status=exc.http_status,
                )
            except Exception:
                session.rollback()
                self.cooldowns.release(cooldown_uid)
                raise
        except Exception:
            # Cualquier fallo no controlado: rollback y propagacion. La cuota no
            # se consume porque nunca se confirmo la transaccion.
            try:
                session.rollback()
            except Exception as rollback_exc:  # noqa: BLE001
                # El rollback no debe ocultar el error original, pero tampoco se
                # silencia: se deja constancia para poder diagnosticarlo.
                logger.warning(
                    "rollback fallido durante admit_order: %s", type(rollback_exc).__name__
                )
            raise

        # 7. Fuera de la transaccion SQLite: encolar la tarea real. Si esto
        #    falla, la orden ya esta persistida (fuente de verdad), asi que se
        #    compensa el cooldown y se informa; no se finge exito total.
        task = None
        try:
            task, _created = self.queue.enqueue(
                task_kind,
                idempotency_key=idem or f"order-{req.id}",
                task_id=f"ord{req.id}",
                max_attempts=max(1, int(settings.worker_max_attempts)),
                synthetic=bool(settings.dry_run),
                provenance=Provenance.SAMPLE if settings.dry_run else Provenance.MEASURED,
            )
        except Exception:  # noqa: BLE001 - persistencia externa a la transaccion
            self.cooldowns.release(cooldown_uid)
            return OrderAdmission(
                accepted=True,
                request=req,
                event_id=event_id,
                code="TASK_ENQUEUE_FAILED",
                message=(
                    "La orden quedo persistida y la cuota reservada, pero no se "
                    "pudo encolar la tarea; se libero el cooldown para permitir "
                    "un reintento con la misma clave de idempotencia."
                ),
                http_status=202,
                reserved_today=reserved,
            )

        return OrderAdmission(
            accepted=True,
            request=req,
            task=task,
            event_id=event_id,
            code="",
            message="Orden aceptada y encolada.",
            http_status=200,
            reserved_today=reserved,
        )

    @staticmethod
    def _idempotency_matches(
        prior: LikeRequest, uid: str, region: str, amount: int
    ) -> bool:
        """True si la orden previa corresponde al mismo contenido solicitado."""
        return (
            prior.uid == uid
            and prior.region == region
            and int(prior.requested_amount or 0) == int(amount)
        )

    # --- Auditoria ------------------------------------------------------- #
    def record_audit_event(
        self, *, request_id: int, from_status: str, to_status: str, detail: str = ""
    ) -> None:
        self.session.add(
            AuditEvent(
                request_id=request_id,
                from_status=from_status,
                to_status=to_status,
                detail=detail,
            )
        )
        self.session.commit()


class PostgresRepository(BaseRepository):
    """Hueco para PostgreSQL. **No implementado a proposito.**

    Existe para fijar el contrato y para que la seleccion de backend falle de
    forma explicita si alguien configura ``postgres`` antes de que exista una
    implementacion probada. Ningun metodo funciona; todos lanzan.
    """

    backend = "postgres"

    def __init__(self, *_, **__) -> None:
        raise RepositoryNotImplemented(
            "PostgreSQLRepository no esta implementado. El proyecto usa SQLite "
            "(SQLAlchemy + sqlite3). No se activa un backend sin implementacion "
            "ni pruebas propias; configure LIKES999_DATABASE_TYPE=sqlite."
        )

    def get_client(self, client_id: int) -> ClientRecord | None:
        raise RepositoryNotImplemented("get_client no implementado para PostgreSQL")

    def set_client_active(self, client_id: int, active: bool) -> ClientRecord | None:
        raise RepositoryNotImplemented("set_client_active no implementado para PostgreSQL")

    def record_task(self, kind: str, *, idempotency_key: str = "") -> tuple[Task, bool]:
        raise RepositoryNotImplemented("record_task no implementado para PostgreSQL")

    def get_task(self, task_id: str) -> Task | None:
        raise RepositoryNotImplemented("get_task no implementado para PostgreSQL")

    def check_and_apply_cooldown(self, uid: str) -> CooldownDecision:
        raise RepositoryNotImplemented("check_and_apply_cooldown no implementado para PostgreSQL")

    def admit_order(self, **_kwargs) -> OrderAdmission:
        raise RepositoryNotImplemented("admit_order no implementado para PostgreSQL")

    def record_audit_event(
        self, *, request_id: int, from_status: str, to_status: str, detail: str = ""
    ) -> None:
        raise RepositoryNotImplemented("record_audit_event no implementado para PostgreSQL")


#: Backends que tienen implementacion real hoy.
IMPLEMENTED_BACKENDS = frozenset({"sqlite"})


def make_repository(
    database_type: str,
    *,
    session: Session | None = None,
    home: str | Path | None = None,
    queue: TaskQueue | None = None,
    cooldowns: TargetCooldown | None = None,
    cooldown_seconds: int | None = None,
) -> BaseRepository:
    """Selecciona el backend **explicitamente**. Falla si no esta implementado.

    Reglas:

    * ``sqlite`` -> :class:`SQLiteRepository`.
    * ``postgres`` -> error explicito (no hay implementacion).
    * cualquier otro valor -> error explicito.

    Nunca hay degradacion silenciosa a SQLite.
    """
    chosen = (database_type or "").strip().lower() or "sqlite"
    if chosen == "postgres" or chosen.startswith("postgres"):
        # Falla aqui, con el mensaje de PostgresRepository, en vez de arrancar
        # SQLite por sorpresa.
        return PostgresRepository()
    if chosen not in IMPLEMENTED_BACKENDS:
        raise RepositoryError(
            f"backend de base de datos desconocido: {chosen!r}. "
            f"Implementados: {sorted(IMPLEMENTED_BACKENDS)}. "
            "No se cambia de base de datos en silencio."
        )
    if session is None:
        raise RepositoryError("se requiere una sesion para el backend sqlite")
    folder = Path(home) if home else Path(".")
    return SQLiteRepository(
        session,
        queue=queue or TaskQueue(folder / "tasks.db"),
        cooldowns=cooldowns
        or TargetCooldown(
            folder / "cooldowns.db",
            **({"cooldown_seconds": cooldown_seconds} if cooldown_seconds is not None else {}),
        ),
    )


def _client_record(row: ApiClient) -> ClientRecord:
    return ClientRecord(
        id=row.id,
        name=row.name,
        role=row.role,
        active=bool(row.active),
        key_prefix=row.key_prefix,
    )


__all__ = [
    "BaseRepository",
    "ClientRecord",
    "IMPLEMENTED_BACKENDS",
    "OrderAdmission",
    "PostgresRepository",
    "RepositoryError",
    "RepositoryNotImplemented",
    "SQLiteRepository",
    "make_repository",
]
