"""Motor de campanas M2: descubrimiento, participaciones y verificacion.

Se apoya en el motor economico M1 (:mod:`app.promo_ledger`): el presupuesto se
aparta en escrow al publicar y cada verificacion paga al participante con
``payout`` en la misma transaccion. Aqui no hay una segunda economia: todo
movimiento de creditos pasa por ``CreditLedger`` y ``promo_settlements``.

Reglas duras
------------
* Una participacion **no** se verifica sola. La evidencia enviada deja la
  participacion en ``completed``; solo el creador (o un operador) puede pasar a
  ``verified``, y para eso la actividad tiene que existir de verdad en la base.
* ``ff_likes`` no se ofrece: el catalogo la declara bloqueada y el motor la
  rechaza. No hay entrega simulada que se pueda cobrar.
* Doble participacion imposible: indice unico (campana, cuenta) y clave de
  idempotencia propia.
* El dinero sale del escrow; si el pago falla, no se marca ``verified``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import secrets

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import moderation
from .db import (
    PromoCampaign,
    PromoEvent,
    PromoParticipation,
    SocialPost,
    User,
    begin_immediate,
)
from .promo_activities import (
    ActivityError,
    catalog,
    ensure_available,
    get_activity,
    validate,
    verify,
)
from .promo_ledger import (
    STATUS_ACTIVE,
    STATUS_CANCELLED,
    STATUS_CLOSED,
    STATUS_DRAFT,
    STATUS_PAUSED,
    PromoError,
    create_campaign as ledger_create_campaign,
    payout,
    refund,
    reserve,
    summary,
)

#: Participaciones que una cuenta puede abrir por dia (UTC), en todas las
#: campanas. Es un tope antiabuso, no una cuota economica.
DAILY_PARTICIPATION_LIMIT = 10

#: Estados de participacion que ocupan cupo.
_OCCUPYING = ("assigned", "completed", "verified")

_REJECT_REASONS = frozenset(
    {"duplicada", "sin_evidencia", "actividad_no_cumplida", "abuso"}
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _aware(value: dt.datetime | None) -> dt.datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def _event(
    session: Session,
    *,
    campaign_id: int,
    kind: str,
    actor_user_id: int | None,
    participation_id: int | None = None,
    detail: str = "",
    dedupe_key: str = "",
) -> None:
    """Anota un evento. Repetirlo no duplica la fila (clave unica)."""
    session.add(
        PromoEvent(
            campaign_id=int(campaign_id),
            participation_id=participation_id,
            actor_user_id=actor_user_id,
            kind=kind,
            detail=str(detail or "")[:200],
            dedupe_key=str(dedupe_key or "")[:96],
        )
    )


def _campaign(session: Session, campaign_id: object) -> PromoCampaign:
    try:
        cid = int(campaign_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404) from None
    campaign = session.get(PromoCampaign, cid)
    if campaign is None:
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404)
    return campaign


def _owned_campaign(session: Session, user: User, campaign_id: object) -> PromoCampaign:
    campaign = _campaign(session, campaign_id)
    if int(campaign.owner_user_id) != int(user.id):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404)
    return campaign


def _participation(session: Session, participation_id: object) -> PromoParticipation:
    try:
        pid = int(participation_id)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("participacion_no_encontrada", "La participacion no existe.", 404) from None
    row = session.get(PromoParticipation, pid)
    if row is None:
        raise PromoError("participacion_no_encontrada", "La participacion no existe.", 404)
    return row


def _clean_title(raw: object) -> str:
    title = " ".join(str(raw or "").split()).strip()[:120]
    if len(title) < 4:
        raise PromoError("titulo_invalido", "El titulo de la campana es demasiado corto.")
    blocked = moderation.screen_name(title)
    if blocked is not None:
        raise PromoError("contenido_bloqueado", "El titulo no pasa el filtro de contenido.")
    return title


def _clean_evidence(raw: object) -> str:
    text = " ".join(str(raw or "").split()).strip()[:500]
    if len(text) < 8:
        raise PromoError("evidencia_corta", "Describe la evidencia con al menos 8 caracteres.")
    blocked = moderation.screen(text)
    if blocked is not None:
        raise PromoError("contenido_bloqueado", "La evidencia no pasa el filtro de contenido.")
    return text


def _evidence_hash(campaign_id: int, text: str) -> str:
    return hashlib.sha256(f"{campaign_id}:{text.lower()}".encode("utf-8")).hexdigest()


def _positive(value: object, *, field: str, minimum: int = 1) -> int:
    try:
        number = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise PromoError("importe_invalido", f"{field} debe ser un numero entero.") from None
    if number < minimum:
        raise PromoError("importe_invalido", f"{field} debe ser al menos {minimum}.")
    return number


# --------------------------------------------------------------------------- #
# Campanas
# --------------------------------------------------------------------------- #
def create_campaign(
    session: Session,
    owner: User,
    *,
    activity_key: str,
    title: str,
    budget_credits: object,
    reward_credits: object,
    max_participants: object = 0,
    target_post_id: object | None = None,
    idempotency_key: str = "",
) -> dict:
    """Crea una campana en ``draft``. No mueve dinero hasta publicarla."""
    activity = get_activity(activity_key)
    ensure_available(activity)
    budget = _positive(budget_credits, field="El presupuesto")
    reward = _positive(reward_credits, field="La recompensa")
    cupo = 0 if max_participants in (None, "", 0) else _positive(
        max_participants, field="El cupo", minimum=1
    )
    if reward > budget:
        raise PromoError(
            "presupuesto_insuficiente",
            "El presupuesto no cubre ni una recompensa.",
            409,
        )
    clean_title = _clean_title(title)

    post_id: int | None = None
    if activity.needs_target_post or target_post_id not in (None, "", 0):
        try:
            post_id = int(target_post_id)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            raise PromoError("objetivo_requerido", "Indica una publicacion objetivo valida.") from None
        post = session.get(SocialPost, post_id)
        if post is None or post.deleted_at is not None:
            raise PromoError("objetivo_no_encontrado", "La publicacion objetivo no existe.", 404)
        if int(post.user_id) != int(owner.id):
            raise PromoError(
                "objetivo_ajeno",
                "Solo puedes promocionar una publicacion tuya.",
                409,
            )

    # Sin clave del llamante no hay idempotencia: se genera una unica para que
    # dos campanas iguales sigan siendo dos campanas.
    campaign = ledger_create_campaign(
        session,
        owner,
        kind="comunidad",
        title=clean_title,
        budget_credits=budget,
        idempotency_key=str(idempotency_key or "").strip() or f"auto-{secrets.token_hex(8)}",
    )
    if (
        campaign.activity != activity.key
        or int(campaign.reward_credits or 0) != reward
        or (campaign.target_post_id or None) != post_id
        or int(campaign.max_participants or 0) != cupo
    ):
        if campaign.status != STATUS_DRAFT or campaign.activity:
            raise PromoError(
                "clave_idempotencia_reutilizada",
                "La clave ya se uso con otra configuracion de campana.",
                409,
            )
        campaign.activity = activity.key
        campaign.reward_credits = reward
        campaign.target_post_id = post_id
        campaign.max_participants = cupo
        _event(
            session,
            campaign_id=campaign.id,
            kind="created",
            actor_user_id=int(owner.id),
            detail=activity.key,
            dedupe_key=f"created:{campaign.id}",
        )
        session.commit()
    return detail(session, owner, campaign.id)


def publish(session: Session, owner: User, campaign_id: object, *, idempotency_key: str = "") -> dict:
    """Publica la campana apartando el presupuesto completo en escrow."""
    campaign = _owned_campaign(session, owner, campaign_id)
    if campaign.status == STATUS_ACTIVE:
        return detail(session, owner, campaign.id)
    if campaign.status != STATUS_DRAFT:
        raise PromoError("estado_invalido", "Solo una campana en borrador puede publicarse.", 409)
    activity = get_activity(campaign.activity)
    validate(activity, campaign)

    result = reserve(
        session,
        owner,
        campaign.id,
        amount=int(campaign.budget_credits or 0),
        idempotency_key=f"publish:{idempotency_key or campaign.id}",
    )
    campaign = _campaign(session, campaign.id)
    campaign.status = STATUS_ACTIVE
    _event(
        session,
        campaign_id=campaign.id,
        kind="published",
        actor_user_id=int(owner.id),
        detail=f"escrow:{result['settlement']['amount']}",
        dedupe_key=f"published:{campaign.id}",
    )
    session.commit()
    return detail(session, owner, campaign.id)


def set_status(
    session: Session, owner: User, campaign_id: object, *, status: str
) -> dict:
    """Pausa o reanuda. No mueve dinero."""
    campaign = _owned_campaign(session, owner, campaign_id)
    target = str(status or "").strip().lower()
    if target == STATUS_PAUSED and campaign.status == STATUS_ACTIVE:
        campaign.status = STATUS_PAUSED
    elif target == STATUS_ACTIVE and campaign.status == STATUS_PAUSED:
        campaign.status = STATUS_ACTIVE
    else:
        raise PromoError("estado_invalido", "Transicion de estado no permitida.", 409)
    _event(
        session,
        campaign_id=campaign.id,
        kind=target,
        actor_user_id=int(owner.id),
        dedupe_key=f"{target}:{campaign.id}:{int(_utcnow().timestamp())}",
    )
    session.commit()
    return detail(session, owner, campaign.id)


def cancel(session: Session, owner: User, campaign_id: object, *, idempotency_key: str = "") -> dict:
    """Cancela y devuelve al saldo lo reservado y no gastado."""
    campaign = _owned_campaign(session, owner, campaign_id)
    if campaign.status == STATUS_CANCELLED:
        return detail(session, owner, campaign.id)
    if int(campaign.reserved_credits or 0) > 0:
        refund(
            session,
            owner,
            campaign.id,
            reason="cancelled",
            idempotency_key=f"cancel:{idempotency_key or campaign.id}",
        )
        campaign = _campaign(session, campaign.id)
    campaign.status = STATUS_CANCELLED
    _event(
        session,
        campaign_id=campaign.id,
        kind="cancelled",
        actor_user_id=int(owner.id),
        dedupe_key=f"cancelled:{campaign.id}",
    )
    session.commit()
    return detail(session, owner, campaign.id)


# --------------------------------------------------------------------------- #
# Participaciones
# --------------------------------------------------------------------------- #
def _public_participation(row: PromoParticipation, *, viewer_is_owner: bool) -> dict:
    data = {
        "id": int(row.id),
        "campaign_id": int(row.campaign_id),
        "status": row.status,
        "activity": row.activity,
        "reward_credits": int(row.reward_credits or 0),
        "created_at": _iso(row.created_at),
        "submitted_at": _iso(row.submitted_at),
        "decided_at": _iso(row.decided_at),
        "decision_reason": row.decision_reason or "",
    }
    if viewer_is_owner:
        data["evidence_text"] = row.evidence_text or ""
        data["evidence_ref"] = row.evidence_ref or ""
        data["user_id"] = int(row.user_id)
    return data


def _iso(value: dt.datetime | None) -> str | None:
    moment = _aware(value)
    return moment.isoformat() if moment else None


def join(session: Session, user: User, campaign_id: object, *, idempotency_key: str = "") -> dict:
    """Abre una participacion asignada. Una por cuenta y campana."""
    campaign = _campaign(session, campaign_id)
    if int(campaign.owner_user_id) == int(user.id):
        raise PromoError("campana_propia", "No puedes participar en tu propia campana.", 409)
    if campaign.status != STATUS_ACTIVE:
        raise PromoError("campana_no_activa", "La campana no esta abierta.", 409)
    raw_key = str(idempotency_key or "").strip()
    key = f"u{int(user.id)}:{raw_key}"[:64] if raw_key else ""

    begin_immediate(session)
    try:
        if key:
            prior = session.execute(
                select(PromoParticipation).where(PromoParticipation.idempotency_key == key)
            ).scalars().first()
            if prior is not None:
                session.rollback()
                if int(prior.user_id) != int(user.id) or int(prior.campaign_id) != int(campaign.id):
                    raise PromoError(
                        "clave_idempotencia_reutilizada", "La clave ya se uso.", 409
                    )
                return {"participation": _public_participation(prior, viewer_is_owner=False), "replayed": True}

        existing = session.execute(
            select(PromoParticipation).where(
                PromoParticipation.campaign_id == int(campaign.id),
                PromoParticipation.user_id == int(user.id),
            )
        ).scalars().first()
        if existing is not None:
            raise PromoError(
                "ya_participas", "Ya tienes una participacion en esta campana.", 409
            )

        if int(campaign.max_participants or 0) > 0:
            occupied = int(
                session.execute(
                    select(func.count())
                    .select_from(PromoParticipation)
                    .where(
                        PromoParticipation.campaign_id == int(campaign.id),
                        PromoParticipation.status.in_(_OCCUPYING),
                    )
                ).scalar_one()
            )
            if occupied >= int(campaign.max_participants):
                raise PromoError("cupo_completo", "La campana ya no admite participantes.", 409)

        since = _utcnow() - dt.timedelta(days=1)
        today = int(
            session.execute(
                select(func.count())
                .select_from(PromoParticipation)
                .where(
                    PromoParticipation.user_id == int(user.id),
                    PromoParticipation.created_at >= since,
                )
            ).scalar_one()
        )
        if today >= DAILY_PARTICIPATION_LIMIT:
            raise PromoError(
                "limite_diario",
                f"Has alcanzado el limite de {DAILY_PARTICIPATION_LIMIT} participaciones por dia.",
                429,
            )

        row = PromoParticipation(
            campaign_id=int(campaign.id),
            user_id=int(user.id),
            activity=campaign.activity,
            status="assigned",
            reward_credits=int(campaign.reward_credits or 0),
            idempotency_key=key,
        )
        session.add(row)
        session.flush()
        _event(
            session,
            campaign_id=campaign.id,
            kind="joined",
            actor_user_id=int(user.id),
            participation_id=int(row.id),
            dedupe_key=f"joined:{row.id}",
        )
        session.commit()
        return {"participation": _public_participation(row, viewer_is_owner=False), "replayed": False}
    except IntegrityError:
        session.rollback()
        raise PromoError("ya_participas", "Ya tienes una participacion en esta campana.", 409) from None
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def submit(
    session: Session,
    user: User,
    participation_id: object,
    *,
    evidence_text: str,
    evidence_ref: str = "",
) -> dict:
    """Envia la evidencia. Deja la participacion en ``completed``, sin pagar."""
    row = _participation(session, participation_id)
    if int(row.user_id) != int(user.id):
        raise PromoError("participacion_no_encontrada", "La participacion no existe.", 404)
    if row.status != "assigned":
        raise PromoError("estado_invalido", "Esta participacion ya no admite evidencia.", 409)
    text = _clean_evidence(evidence_text)
    reference = str(evidence_ref or "").strip()[:255]
    digest = _evidence_hash(int(row.campaign_id), text)

    begin_immediate(session)
    try:
        duplicate = session.execute(
            select(PromoParticipation.id).where(
                PromoParticipation.campaign_id == int(row.campaign_id),
                PromoParticipation.evidence_hash == digest,
                PromoParticipation.id != int(row.id),
            )
        ).first()
        if duplicate is not None:
            raise PromoError(
                "evidencia_duplicada",
                "Esa evidencia ya se uso en esta campana.",
                409,
            )
        row.evidence_text = text
        row.evidence_ref = reference
        row.evidence_hash = digest
        row.status = "completed"
        row.submitted_at = _utcnow()
        _event(
            session,
            campaign_id=int(row.campaign_id),
            kind="submitted",
            actor_user_id=int(user.id),
            participation_id=int(row.id),
            dedupe_key=f"submitted:{row.id}",
        )
        session.commit()
        return {"participation": _public_participation(row, viewer_is_owner=False)}
    except PromoError:
        session.rollback()
        raise
    except Exception:
        session.rollback()
        raise


def verify_participation(
    session: Session, owner: User, participation_id: object
) -> dict:
    """Verifica contra el estado real y paga desde el escrow.

    Si la actividad no consta, **no** se paga y la participacion sigue en
    ``completed`` para que el creador pueda rechazarla con motivo.
    """
    row = _participation(session, participation_id)
    campaign = _owned_campaign(session, owner, row.campaign_id)
    if row.status != "completed":
        raise PromoError("estado_invalido", "Solo una participacion entregada puede verificarse.", 409)
    if int(row.user_id) == int(owner.id):
        raise PromoError("pago_a_si_mismo", "No puedes verificarte a ti mismo.", 409)

    ok, reason = verify(session, campaign, row)
    if not ok:
        raise PromoError("actividad_no_cumplida", reason, 409)

    participant = session.get(User, int(row.user_id))
    if participant is None:
        raise PromoError("participante_no_encontrado", "El participante ya no existe.", 409)
    paid = payout(
        session,
        owner,
        campaign.id,
        participant=participant,
        amount=int(row.reward_credits or 0),
        idempotency_key=f"verify:{int(row.id)}",
        note="promo_verify",
    )
    row.status = "verified"
    row.decided_by = int(owner.id)
    row.decided_at = _utcnow()
    _event(
        session,
        campaign_id=int(row.campaign_id),
        kind="verified",
        actor_user_id=int(owner.id),
        participation_id=int(row.id),
        detail=f"paid:{paid['settlement']['amount']}",
        dedupe_key=f"verified:{row.id}",
    )
    session.commit()
    return {
        "participation": _public_participation(row, viewer_is_owner=True),
        "paid_credits": int(paid["settlement"]["amount"]),
        "campaign": paid["campaign"],
    }


def reject(
    session: Session, owner: User, participation_id: object, *, reason: str = "actividad_no_cumplida"
) -> dict:
    """Rechaza una participacion. No mueve dinero."""
    row = _participation(session, participation_id)
    _owned_campaign(session, owner, row.campaign_id)
    if row.status not in ("assigned", "completed"):
        raise PromoError("estado_invalido", "Esa participacion ya fue decidida.", 409)
    clean = str(reason or "").strip().lower()
    if clean not in _REJECT_REASONS:
        raise PromoError("motivo_invalido", "Motivo de rechazo no soportado.")
    row.status = "rejected"
    row.decision_reason = clean
    row.decided_by = int(owner.id)
    row.decided_at = _utcnow()
    _event(
        session,
        campaign_id=int(row.campaign_id),
        kind="rejected",
        actor_user_id=int(owner.id),
        participation_id=int(row.id),
        detail=clean,
        dedupe_key=f"rejected:{row.id}",
    )
    session.commit()
    return {"participation": _public_participation(row, viewer_is_owner=True)}


# --------------------------------------------------------------------------- #
# Lectura y metricas
# --------------------------------------------------------------------------- #
def metrics(session: Session, campaign: PromoCampaign) -> dict:
    """Cifras reales de la campana, contadas desde las participaciones."""
    rows = session.execute(
        select(PromoParticipation.status, func.count())
        .where(PromoParticipation.campaign_id == int(campaign.id))
        .group_by(PromoParticipation.status)
    ).all()
    counts = {status: int(total) for status, total in rows}
    paid = int(
        session.execute(
            select(func.coalesce(func.sum(PromoParticipation.reward_credits), 0)).where(
                PromoParticipation.campaign_id == int(campaign.id),
                PromoParticipation.status == "verified",
            )
        ).scalar_one()
        or 0
    )
    return {
        "participants": sum(counts.values()),
        "assigned": counts.get("assigned", 0),
        "completed": counts.get("completed", 0),
        "verified": counts.get("verified", 0),
        "rejected": counts.get("rejected", 0),
        "paid_credits": paid,
    }


def _campaign_dict(session: Session, campaign: PromoCampaign) -> dict:
    data = summary(campaign)
    data.update(
        {
            "activity": campaign.activity or "",
            "reward_credits": int(campaign.reward_credits or 0),
            "max_participants": int(campaign.max_participants or 0),
            "target_post_id": campaign.target_post_id,
            "owner_user_id": int(campaign.owner_user_id),
            "created_at": _iso(campaign.created_at),
        }
    )
    return data


def public_list(session: Session, *, limit: int = 30) -> list[dict]:
    """Campanas abiertas, con su actividad y sus cifras reales."""
    rows = session.execute(
        select(PromoCampaign)
        .where(PromoCampaign.status == STATUS_ACTIVE)
        .order_by(PromoCampaign.id.desc())
        .limit(max(1, min(int(limit), 50)))
    ).scalars()
    items = []
    for campaign in rows:
        item = _campaign_dict(session, campaign)
        item["metrics"] = metrics(session, campaign)
        items.append(item)
    return items


def detail(session: Session, viewer: User | None, campaign_id: object) -> dict:
    """Detalle. El dueno ve participantes; los demas solo lo publico."""
    campaign = _campaign(session, campaign_id)
    viewer_id = int(viewer.id) if viewer is not None else 0
    is_owner = viewer_id == int(campaign.owner_user_id)
    if not is_owner and campaign.status not in (STATUS_ACTIVE, STATUS_PAUSED, STATUS_CLOSED):
        raise PromoError("campana_no_encontrada", "La campana no existe.", 404)

    data = _campaign_dict(session, campaign)
    data["metrics"] = metrics(session, campaign)
    data["is_owner"] = is_owner
    data["activity_info"] = next(
        (item for item in catalog() if item["key"] == campaign.activity), None
    )

    own = None
    if viewer is not None:
        own = session.execute(
            select(PromoParticipation).where(
                PromoParticipation.campaign_id == int(campaign.id),
                PromoParticipation.user_id == viewer_id,
            )
        ).scalars().first()
    data["my_participation"] = (
        _public_participation(own, viewer_is_owner=False) if own is not None else None
    )

    if is_owner:
        participants = session.execute(
            select(PromoParticipation)
            .where(PromoParticipation.campaign_id == int(campaign.id))
            .order_by(PromoParticipation.id.desc())
            .limit(100)
        ).scalars()
        data["participants"] = [
            _public_participation(row, viewer_is_owner=True) for row in participants
        ]
    return data


def _campaign_title(session: Session, campaign_id: int) -> str:
    campaign = session.get(PromoCampaign, campaign_id)
    return campaign.title if campaign is not None else ""


def dashboard(session: Session, user: User) -> dict:
    """Panel del usuario: sus campanas y sus participaciones."""
    campaigns = session.execute(
        select(PromoCampaign)
        .where(PromoCampaign.owner_user_id == int(user.id))
        .order_by(PromoCampaign.id.desc())
        .limit(50)
    ).scalars()
    participations = session.execute(
        select(PromoParticipation)
        .where(PromoParticipation.user_id == int(user.id))
        .order_by(PromoParticipation.id.desc())
        .limit(50)
    ).scalars()
    return {
        "campaigns": [
            {**_campaign_dict(session, c), "metrics": metrics(session, c)} for c in campaigns
        ],
        "participations": [
            {
                **_public_participation(row, viewer_is_owner=False),
                "campaign_title": _campaign_title(session, int(row.campaign_id)),
            }
            for row in participations
        ],
        "daily_limit": DAILY_PARTICIPATION_LIMIT,
        "activities": catalog(),
    }


def admin_overview(session: Session, *, limit: int = 100) -> dict:
    """Vista global para operadores: todas las campanas y sus cifras."""
    campaigns = session.execute(
        select(PromoCampaign).order_by(PromoCampaign.id.desc()).limit(max(1, min(int(limit), 200)))
    ).scalars()
    items = []
    for campaign in campaigns:
        owner = session.get(User, int(campaign.owner_user_id))
        item = _campaign_dict(session, campaign)
        item["metrics"] = metrics(session, campaign)
        item["owner"] = {
            "id": int(campaign.owner_user_id),
            "display_name": owner.display_name if owner else "",
        }
        items.append(item)
    totals = {
        "total_campaigns": len(items),
        "active": sum(1 for item in items if item["status"] == STATUS_ACTIVE),
        "spent_credits": sum(item["spent_credits"] for item in items),
        "reserved_credits": sum(item["reserved_credits"] for item in items),
        "verified": sum(item["metrics"]["verified"] for item in items),
    }
    return {"items": items, "totals": totals}


__all__ = [
    "DAILY_PARTICIPATION_LIMIT",
    "PromoError",
    "ActivityError",
    "admin_overview",
    "cancel",
    "create_campaign",
    "dashboard",
    "detail",
    "join",
    "metrics",
    "public_list",
    "publish",
    "reject",
    "set_status",
    "submit",
    "verify_participation",
]
