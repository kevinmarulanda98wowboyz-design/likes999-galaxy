import type { Mission, Reward, WalletAdState } from "../../lib/api";

export type LedgerFilter = "all" | "income" | "expense";
export type LedgerDirection = "income" | "expense" | "neutral";
export type LedgerRow = {
  id: number;
  reason: string;
  amount: number;
  balance_after: number;
  reference: string;
  created_at: string | null;
};

const REASON_LABELS: Record<string, string> = {
  welcome_bonus: "Bono de bienvenida",
  ad_reward: "Anuncio recompensado",
  mission_reward: "Misión completada",
  reward_redemption: "Canje de recompensa",
  free_send: "Solicitud de likes",
  free_send_reversal: "Reembolso de solicitud",
  referral_bonus: "Bono por referido",
  referral_commission: "Comisión por referido",
  promo_reserve: "Reserva de promoción",
  promo_settle: "Promoción liquidada",
  promo_refund: "Reembolso de promoción"
};

export function ledgerDirection(amount: number): LedgerDirection {
  const value = Number(amount);
  if (value > 0) return "income";
  if (value < 0) return "expense";
  return "neutral";
}

export function ledgerLabel(reason: string): string {
  const key = String(reason || "").trim();
  if (!key) return "Movimiento de GRIID";
  return REASON_LABELS[key] || key.replace(/_/g, " ");
}

export function filterLedger(rows: LedgerRow[], filter: LedgerFilter): LedgerRow[] {
  if (filter === "all") return rows;
  return rows.filter((row) => ledgerDirection(row.amount) === filter);
}

export function formatCredits(value: number): string {
  return new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(
    Number.isFinite(Number(value)) ? Number(value) : 0
  );
}

export function formatDateTime(value: string | null): string {
  if (!value) return "Fecha no disponible";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Fecha no disponible";
  return new Intl.DateTimeFormat("es-CO", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(date);
}

export function stockState(stock: number): "unlimited" | "available" | "sold_out" {
  const value = Number(stock);
  if (value < 0) return "unlimited";
  if (value === 0) return "sold_out";
  return "available";
}

export function stockLabel(stock: number): string {
  const state = stockState(stock);
  if (state === "unlimited") return "Disponible";
  if (state === "sold_out") return "Agotado";
  return `${formatCredits(stock)} disponibles`;
}

export function canRedeem(item: Reward, balance: number): { ok: boolean; reason: string } {
  if (!item.active) return { ok: false, reason: "Esa recompensa no está disponible." };
  if (stockState(item.stock) === "sold_out") return { ok: false, reason: "Esa recompensa está agotada." };
  if (Number(balance) < Number(item.cost_credits)) {
    return {
      ok: false,
      reason: `Te faltan ${formatCredits(Number(item.cost_credits) - Number(balance))} GRIID.`
    };
  }
  return { ok: true, reason: "" };
}

export function adRewardAvailable(ad: WalletAdState | undefined): boolean {
  // Un proveedor configurado no basta: el reproductor del cliente tambien debe
  // estar listo. Mientras no lo este, no se muestra un boton que prometa monedas.
  return Boolean(ad?.provider_configured && ad?.provider_flow_ready);
}

export function missionCanClaim(mission: Mission): boolean {
  return Boolean(mission.complete) && !mission.claimed;
}

export function missionResetLabel(seconds: number): string {
  const total = Math.max(0, Math.floor(Number(seconds) || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  if (hours > 0) return `Reinicia en ${hours}h ${minutes}m`;
  return `Reinicia en ${minutes}m`;
}

export function newIdempotencyKey(): string {
  const uuid = globalThis.crypto?.randomUUID?.();
  if (uuid) return `wallet-${uuid}`;
  return `wallet-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}
