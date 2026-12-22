export type BoostLinkResult = {
  alias: string;
  uid: string;
  nivel: number | null;
  already?: boolean;
};

export function boostLinkNotice(result: BoostLinkResult): {
  message: string;
  tone: "info" | "success";
} {
  if (result.already) {
    return { message: `La cuenta ${result.alias} ya está vinculada.`, tone: "info" };
  }
  return {
    message: `Cuenta ${result.alias} (UID ${result.uid}, nivel ${result.nivel ?? "?"}) vinculada.`,
    tone: "success"
  };
}
