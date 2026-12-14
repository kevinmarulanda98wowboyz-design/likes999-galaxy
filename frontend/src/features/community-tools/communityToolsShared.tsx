import type { CommunityTool, CommunityToolAnalysisStatus, CommunityToolCategory } from "../../lib/api";

export const TOOL_CATEGORY_OPTIONS: Array<{
  key: CommunityToolCategory;
  label: string;
  icon: string;
  hint: string;
}> = [
  { key: "apps", label: "Aplicaciones", icon: "apps", hint: "APK y utilidades para el juego" },
  { key: "comandos", label: "Packs de comandos", icon: "terminal", hint: "Comandos y macros listos para usar" },
  { key: "sensibilidad", label: "Sensibilidad", icon: "tune", hint: "Configuraciones de puntería y sensi" },
  { key: "configuracion", label: "Configuración", icon: "settings_suggest", hint: "Ajustes y perfiles del dispositivo" },
  { key: "mapas", label: "Mapas y recursos", icon: "map", hint: "Mapas, texturas y recursos visuales" },
  { key: "otros", label: "Otras herramientas", icon: "extension", hint: "Todo lo demás que sirva a la comunidad" }
];

export const TOOL_CATEGORY_META = Object.fromEntries(
  TOOL_CATEGORY_OPTIONS.map((item) => [item.key, item])
) as Record<CommunityToolCategory, (typeof TOOL_CATEGORY_OPTIONS)[number]>;

export const ANALYSIS_META: Record<
  CommunityToolAnalysisStatus,
  { label: string; icon: string; tone: "cyan" | "gold" | "danger" | "neutral"; detail: string }
> = {
  basic_ok: {
    label: "Análisis básico",
    icon: "verified_user",
    tone: "cyan",
    detail: "Se revisaron formato, firma y estructura. No es un antivirus."
  },
  pending: {
    label: "Revisión pendiente",
    icon: "hourglass_top",
    tone: "gold",
    detail: "El contenedor no se pudo inspeccionar por completo. Úsalo bajo tu criterio."
  },
  reported: {
    label: "Reportada",
    icon: "report",
    tone: "danger",
    detail: "Varios usuarios la reportaron. Revísala antes de instalar o ejecutar."
  },
  blocked: {
    label: "Bloqueada",
    icon: "block",
    tone: "danger",
    detail: "La herramienta no está disponible para descarga."
  }
};

export const REPORT_REASONS = [
  { key: "malware", label: "Puede contener malware", icon: "bug_report" },
  { key: "spam", label: "Spam o publicidad", icon: "campaign" },
  { key: "copyright", label: "Infracción de derechos", icon: "gavel" },
  { key: "roto", label: "Archivo roto o no funciona", icon: "broken_image" },
  { key: "otro", label: "Otro motivo", icon: "more_horiz" }
] as const;

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const index = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  const value = bytes / 1024 ** index;
  return `${value.toFixed(index === 0 || value >= 10 ? 0 : 1)} ${units[index]}`;
}

export function formatDate(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("es", { day: "numeric", month: "short", year: "numeric" }).format(date);
}

export function toolAuthorName(tool: Pick<CommunityTool, "author">): string {
  const author = tool.author as { display_name?: string; displayName?: string };
  return author.display_name || author.displayName || "Cuenta GRIID";
}

export function ratingLabel(tool: Pick<CommunityTool, "rating" | "rating_count">): string {
  if (!tool.rating_count) return "Sin valoraciones";
  return `${tool.rating.toFixed(1)} · ${tool.rating_count} ${tool.rating_count === 1 ? "voto" : "votos"}`;
}

export function extensionLabel(tool: Pick<CommunityTool, "extension">): string {
  return (tool.extension || "archivo").toUpperCase();
}
