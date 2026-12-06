/**
 * Pure helpers for «Potenciar cuenta».
 *
 * The backend decides every number (cost, likes, limits, cooldown, status).
 * These functions only format those values and turn a status into honest copy.
 * No function here can invent a delivery.
 */

import type { BoostHistoryRow, BoostResult, BoostState } from "../../lib/api";

export function formatCredits(value: number | null | undefined): string {
  const n = Number(value);
  return new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(
    Number.isFinite(n) ? n : 0
  );
}

/** Human countdown. Zero or less means "available now". */
export function formatCountdown(seconds: number | null | undefined): string {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  if (total === 0) return "";
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) return `${hours} h ${String(minutes).padStart(2, "0")} min`;
  if (minutes > 0) return `${minutes} min ${String(secs).padStart(2, "0")} s`;
  return `${secs} s`;
}

const REASON_TEXT: Record<string, string> = {
  creditos_insuficientes: "No tienes créditos suficientes para esta solicitud.",
  cooldown_activo: "Debes esperar antes de enviar otra solicitud.",
  limite_diario: "Ya usaste todas las solicitudes de hoy."
};

export function reasonMessage(reason: string): string {
  return REASON_TEXT[reason] || "";
}

/** Digits only, like the server. Length is validated on the server. */
export function uidLooksValid(uid: string): boolean {
  return /^\d+$/.test(String(uid || "").trim());
}

export function submitBlocked(
  state: BoostState,
  uid: string,
  busy = false
): { blocked: boolean; message: string } {
  if (busy) return { blocked: true, message: "" };
  if (!state.provider.delivery_ready) {
    // T-18: el servidor rechaza el cobro sin entrega; el botón lo dice antes.
    return {
      blocked: true,
      message: state.provider.delivery_note || "Entrega no disponible ahora mismo."
    };
  }
  if (!uidLooksValid(uid)) {
    return { blocked: true, message: "Escribe el UID numérico de tu cuenta Free Fire." };
  }
  if (!state.can_send) {
    if (state.reason === "cooldown_activo" && state.cooldown_remaining > 0) {
      return {
        blocked: true,
        message: `Debes esperar ${formatCountdown(state.cooldown_remaining)} antes de la próxima solicitud.`
      };
    }
    return {
      blocked: true,
      message:
        reasonMessage(state.reason) ||
        (state.cooldown_remaining > 0
          ? `Disponible en ${formatCountdown(state.cooldown_remaining)}.`
          : "La solicitud no está disponible ahora mismo.")
    };
  }
  return { blocked: false, message: "" };
}

export type ResultHeadline = { title: string; tone: "ok" | "warn" | "bad" | "info"; note: string };

/**
 * Honest headline for a send result.
 *
 * Order matters: only ``confirmed`` may say a delivery happened. A simulated
 * send is reported as recorded-and-charged, never as sent. An uncertain result
 * is neither success nor failure.
 */
/** Créditos devueltos por esta operación (0 si no hubo devolución). */
export function refundAmount(result: BoostResult): number {
  const amount = Number(result.refund?.amount ?? 0);
  return Number.isFinite(amount) && amount > 0 ? amount : 0;
}

/** Likes realmente medidos: solo si el motor los observó, nunca un relleno. */
export function measuredLikes(result: BoostResult): number | null {
  const value = result.measured_likes ?? result.observed_likes;
  return typeof value === "number" ? value : null;
}

export function resultHeadline(result: BoostResult): ResultHeadline {
  if (result.confirmed) {
    const refunded = refundAmount(result);
    if (refunded > 0) {
      return {
        title: "Entrega parcial confirmada",
        tone: "warn",
        note: `El contador subió ${result.delivered_likes} de ${result.likes} likes. Se devolvieron ${formatCredits(refunded)} créditos por la fracción no medida.`
      };
    }
    return {
      title: "Entrega confirmada",
      tone: "ok",
      note: `El contador medido subió ${result.delivered_likes} likes después de la solicitud.`
    };
  }
  if (result.status === "reembolsado" || result.status === "fallido") {
    return {
      title: "Solicitud fallida (reembolsada)",
      tone: "bad",
      note: "El proveedor confirmó un fallo definitivo. Los créditos se devolvieron a tu saldo."
    };
  }
  if (refundAmount(result) > 0) {
    return {
      title: "Solicitud reembolsada",
      tone: "warn",
      note: "El contador no mostró la entrega: los créditos volvieron a tu saldo."
    };
  }
  if (result.uncertain) {
    return {
      title: "Resultado incierto",
      tone: "warn",
      note: "No se pudo confirmar la entrega. No se reembolsa automáticamente porque pudo haberse entregado."
    };
  }
  if (result.simulated) {
    return {
      title: "Solicitud registrada (simulada)",
      tone: "info",
      note: `Se cobraron ${formatCredits(result.cost)} créditos, pero no se envió nada a Free Fire: no hay proveedor real configurado.`
    };
  }
  if (!result.accepted) {
    return {
      title: "Solicitud no aceptada",
      tone: "bad",
      note: "El motor no aceptó la solicitud. No se descontó ningún crédito."
    };
  }
  return {
    title: "Solicitud registrada",
    tone: "info",
    note: "Pendiente de un proveedor autorizado. Todavía no hay confirmación de entrega."
  };
}

const STATUS_LABEL: Record<string, string> = {
  solicitado: "Pendiente",
  procesando: "Procesando",
  despachando: "Procesando",
  enviado: "Enviada al proveedor",
  esperando_verificacion: "Esperando verificación",
  simulado: "Simulada",
  confirmado: "Confirmada",
  no_confirmado: "No confirmada",
  fallido: "Fallida",
  reembolsado: "Reembolsada",
  rechazado: "Rechazada",
  incierto: "Incierta"
};

/** Spanish label for a raw request status; unknown codes pass through. */
export function statusLabel(status: string): string {
  return STATUS_LABEL[String(status || "")] || String(status || "");
}

/** Charge line for a send result: a replay charges nothing new. */
export function chargeLabel(result: BoostResult): string {
  if (result.status === "reembolsado") return "reembolsado";
  if (result.replayed) return "sin cargo nuevo";
  return `-${formatCredits(result.cost)}`;
}

export function statusBadge(row: BoostHistoryRow): { label: string; tone: string } {
  if (row.simulated) return { label: "Simulada", tone: "dim" };
  return { label: row.status_text || row.status, tone: row.tone || "dim" };
}

/** Idempotency key for one boost attempt; the server truncates it. */
export function newBoostKey(): string {
  const uuid = globalThis.crypto?.randomUUID?.();
  if (uuid) return `boost-${uuid.replace(/-/g, "")}`;
  return `boost-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}
