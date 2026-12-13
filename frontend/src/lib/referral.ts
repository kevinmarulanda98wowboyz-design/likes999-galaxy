const REFERRAL_KEY = "griid:referral";
const REFERRAL_TTL_MS = 30 * 24 * 60 * 60 * 1000;

type StoredReferral = { code: string; expires: number };

export function normaliseReferral(value: string | null | undefined): string {
  return (value || "").trim().toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 16);
}

export function rememberReferral(value: string | null | undefined): string {
  const code = normaliseReferral(value);
  if (!code || typeof window === "undefined") return "";
  try {
    window.localStorage.setItem(
      REFERRAL_KEY,
      JSON.stringify({ code, expires: Date.now() + REFERRAL_TTL_MS } satisfies StoredReferral)
    );
  } catch {
    // El navegador puede bloquear el almacenamiento; el parámetro de la URL
    // sigue funcionando durante esta visita.
  }
  return code;
}

export function storedReferral(): string {
  if (typeof window === "undefined") return "";
  try {
    const raw = window.localStorage.getItem(REFERRAL_KEY);
    if (!raw) return "";
    const parsed = JSON.parse(raw) as Partial<StoredReferral>;
    if (!parsed.code || !parsed.expires || parsed.expires < Date.now()) {
      window.localStorage.removeItem(REFERRAL_KEY);
      return "";
    }
    return normaliseReferral(parsed.code);
  } catch {
    return "";
  }
}
