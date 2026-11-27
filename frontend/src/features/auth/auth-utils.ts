import { ApiError } from "../../lib/api";

export function safeNext(value: string | null): string {
  if (!value) return "/";
  const base = import.meta.env.BASE_URL.replace(/\/$/, "");
  let path = value;
  if (base && path.startsWith(`${base}/`)) path = path.slice(base.length);
  if (!path.startsWith("/") || path.startsWith("//") || path.includes("\\")) return "/";
  return path;
}

export function withNext(path: string, next: string): string {
  return next === "/" ? path : `${path}?next=${encodeURIComponent(next)}`;
}

export function authErrorMessage(reason: unknown): string {
  if (reason instanceof ApiError) {
    const messages: Record<string, string> = {
      credenciales: "Correo o contraseña incorrectos.",
      email_invalido: "El correo no tiene un formato válido.",
      email_ya_registrado: "Ya existe una cuenta con ese correo.",
      password_debil: "La contraseña debe tener al menos 8 caracteres.",
      password_invalida: "La contraseña no es válida.",
      clave_actual: "La contraseña actual no coincide.",
      clave_corta: "La nueva contraseña debe tener al menos 8 caracteres.",
      recuperacion_no_disponible: "La recuperación por correo no está disponible ahora. Usa soporte.",
      codigo_invalido: "El código no es válido o venció. Solicita uno nuevo.",
      token_invalido: "El enlace de recuperación no es válido o venció. Inicia el proceso otra vez."
    };
    return messages[reason.code] || reason.message;
  }
  return reason instanceof Error ? reason.message : "No se pudo completar la operación.";
}
