export type BoostLinkResult = {
  alias: string;
  uid: string;
  nivel: number | null;
  already?: boolean;
  replay?: boolean;
};

export function boostLinkNotice(result: BoostLinkResult): {
  message: string;
  tone: "info" | "success";
} {
  if (result.already || result.replay) {
    return { message: `La cuenta ${result.alias} ya está vinculada.`, tone: "info" };
  }
  return {
    message: `Cuenta ${result.alias} (UID ${result.uid}, nivel ${result.nivel ?? "?"}) vinculada.`,
    tone: "success"
  };
}
