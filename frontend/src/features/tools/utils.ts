export type FieldValue = {
  value: unknown;
  status: string;
  note: string;
};

export type UidSource = {
  key: string;
  display_name: string;
  version: string;
  is_remote: boolean;
  returns_real_data: boolean;
  requires_region: boolean;
  configured?: boolean;
};

export type UidProfile = {
  uid: string;
  source: string;
  fetched_at: string | null;
  reported_uid: string;
  reported_uid_issuer: string;
  basic: Record<string, FieldValue>;
  social: Record<string, FieldValue>;
  ranks: Record<string, FieldValue>;
  cosmetics: Record<string, FieldValue>;
  clan: Record<string, FieldValue>;
  pet: Record<string, FieldValue>;
  credit: Record<string, FieldValue>;
  equipped: Array<Record<string, unknown>>;
  sections: Record<string, string>;
};

export type UidLookup = {
  uid: string;
  source: UidSource;
  cache: Record<string, unknown>;
  fetch: {
    status: string;
    region: string | null;
    requested_region: string | null;
    region_mismatch: boolean;
    detail: string;
    http_status: number | null;
    latency_ms: number | null;
    error_code: string | null;
    profile: UidProfile | null;
  };
};

export function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  return message;
}

export async function copyText(text: string): Promise<void> {
  if (navigator.clipboard?.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  document.execCommand("copy");
  area.remove();
}

export function formatBytes(value: number): string {
  if (!Number.isFinite(value) || value <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), units.length - 1);
  return `${(value / 1024 ** index).toFixed(index === 0 ? 0 : 1)} ${units[index]}`;
}

export function fieldText(profile: UidProfile, section: keyof UidProfile, key: string): string {
  const group = profile[section];
  if (!group || typeof group !== "object") return "No disponible";
  const field = (group as Record<string, FieldValue>)[key];
  if (!field || field.value === null || field.value === undefined || field.value === "") {
    return "No disponible";
  }
  return String(field.value);
}

export function fieldNote(profile: UidProfile, section: keyof UidProfile, key: string): string {
  const group = profile[section];
  if (!group || typeof group !== "object") return "";
  const field = (group as Record<string, FieldValue>)[key];
  return field?.note || "";
}

export function fieldAvailable(profile: UidProfile, section: keyof UidProfile, key: string): boolean {
  return fieldText(profile, section, key) !== "No disponible";
}

export function initials(value: string): string {
  return (value.trim().slice(0, 2) || "FF").toUpperCase();
}
