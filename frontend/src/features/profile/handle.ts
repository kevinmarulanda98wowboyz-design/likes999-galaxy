export const HANDLE_MIN_LENGTH = 3;
export const HANDLE_MAX_LENGTH = 24;

/** Misma regla que el backend: letras, números, punto interno y guion bajo. */
export const HANDLE_PATTERN = "(?!.*\\.\\.)[a-z0-9_](?:[a-z0-9_.]{1,22}[a-z0-9_])";

export function normalizeHandleInput(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9_.]/g, "")
    .replace(/\.{2,}/g, ".")
    .replace(/^\.+/, "")
    .slice(0, HANDLE_MAX_LENGTH);
}

export function handleError(value: string): string | null {
  const raw = value.trim().toLowerCase().replace(/^@/, "");
  if (!raw) return "Escribe tu @.";
  if (!/^[a-z0-9_.]+$/.test(raw)) return "Usa letras minúsculas, números, punto y guion bajo.";
  if (raw.length < HANDLE_MIN_LENGTH) return `El @ debe tener al menos ${HANDLE_MIN_LENGTH} caracteres.`;
  if (raw.length > HANDLE_MAX_LENGTH) return `El @ no puede superar ${HANDLE_MAX_LENGTH} caracteres.`;
  if (raw.includes("..")) return "El punto no puede repetirse.";
  if (raw.startsWith(".") || raw.endsWith(".")) return "El punto no puede ir al inicio ni al final.";
  return null;
}
