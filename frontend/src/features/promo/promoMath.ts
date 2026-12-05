export type PromoCampaignStatus = "draft" | "active" | "paused" | "closed" | "cancelled";
export type PromoParticipationStatus = "assigned" | "completed" | "verified" | "rejected";

export type PromoBudget = {
  budget_credits: number;
  reserved_credits: number;
  spent_credits: number;
  refunded_credits: number;
  available_credits: number;
};

export type PromoMetrics = {
  participants: number;
  assigned: number;
  completed: number;
  verified: number;
  rejected: number;
  paid_credits: number;
};

const CAMPAIGN_LABEL: Record<string, string> = {
  draft: "Borrador",
  active: "Activa",
  paused: "Pausada",
  closed: "Cerrada",
  cancelled: "Cancelada"
};

const PARTICIPATION_LABEL: Record<string, string> = {
  assigned: "Asignada",
  completed: "En verificación",
  verified: "Verificada",
  rejected: "Rechazada"
};

export function campaignStatusLabel(status: string): string {
  return CAMPAIGN_LABEL[status] || "Desconocido";
}

export function participationStatusLabel(status: string): string {
  return PARTICIPATION_LABEL[status] || "Desconocido";
}

/**
 * Un estado desconocido se muestra neutro, nunca como "verificada": pintar de
 * verde lo que el backend no dijo seria afirmar una entrega.
 */
export function participationTone(status: string): "ok" | "warn" | "bad" | "muted" {
  if (status === "verified") return "ok";
  if (status === "completed") return "warn";
  if (status === "rejected") return "bad";
  return "muted";
}

export function budgetBreakdown(campaign: Partial<PromoBudget>): PromoBudget {
  const budget = Number(campaign.budget_credits || 0);
  const reserved = Number(campaign.reserved_credits || 0);
  const spent = Number(campaign.spent_credits || 0);
  const refunded = Number(campaign.refunded_credits || 0);
  return {
    budget_credits: budget,
    reserved_credits: reserved,
    spent_credits: spent,
    refunded_credits: refunded,
    available_credits: Math.max(0, budget - reserved - spent - refunded)
  };
}

export function canJoin(input: {
  status: string;
  is_owner: boolean;
  has_participation: boolean;
}): { ok: boolean; reason: string } {
  if (input.is_owner) return { ok: false, reason: "No puedes participar en tu propia campaña." };
  if (input.status !== "active") return { ok: false, reason: "La campaña no está abierta." };
  if (input.has_participation) return { ok: false, reason: "Ya participas en esta campaña." };
  return { ok: true, reason: "" };
}

export function newIdempotencyKey(prefix = "promo"): string {
  const cryptoObj = globalThis.crypto;
  if (cryptoObj && typeof cryptoObj.randomUUID === "function") {
    return `${prefix}-${cryptoObj.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function formatCredits(value: number): string {
  return new Intl.NumberFormat("es-CO").format(Math.trunc(Number(value) || 0));
}

export function progressPercent(part: number, total: number): number {
  if (!total || total <= 0) return 0;
  return Math.max(0, Math.min(100, Math.round((part / total) * 100)));
}
