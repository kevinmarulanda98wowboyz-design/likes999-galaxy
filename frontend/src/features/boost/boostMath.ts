export type BoostOrderState = "no-account" | "sold-out" | "no-credit" | "queued" | "ready";

export function capacityMeter(available: number, total: number, segments = 5): boolean[] {
  const safeTotal = Math.max(0, Math.floor(total));
  const safeAvailable = Math.max(0, Math.min(safeTotal, Math.floor(available)));
  if (safeTotal === 0) return Array.from({ length: segments }, () => false);
  const filled = safeAvailable > 0 ? Math.max(1, Math.round((safeAvailable / safeTotal) * segments)) : 0;
  return Array.from({ length: segments }, (_, index) => index < Math.min(segments, filled));
}

export function boostOrderState(input: {
  linked: boolean;
  available: number;
  cost: number;
  balance: number;
  queued?: boolean;
}): BoostOrderState {
  if (input.queued) return "queued";
  if (!input.linked) return "no-account";
  if (input.available < 1) return "sold-out";
  if (input.balance < input.cost) return "no-credit";
  return "ready";
}

export function boostStateLabel(state: BoostOrderState): string {
  switch (state) {
    case "queued":
      return "En cola";
    case "no-account":
      return "Sin vincular";
    case "sold-out":
      return "Sin capacidad";
    case "no-credit":
      return "Sin saldo";
    default:
      return "Listo";
  }
}

export function boostStateTone(state: BoostOrderState): "neutral" | "gold" | "cyan" | "danger" {
  if (state === "queued") return "cyan";
  if (state === "ready") return "gold";
  if (state === "no-credit") return "danger";
  return "neutral";
}

export function formatBoostNumber(value: number): string {
  if (!Number.isFinite(value)) return "0";
  return new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 }).format(Math.max(0, Math.trunc(value)));
}
