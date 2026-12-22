export const PULL_DISABLED_PREFIXES = [
  "/entrar",
  "/registro",
  "/recuperar",
  "/r/",
  "/login-tactico",
  "/admin",
  "/design-system",
  "/responsive",
  "/historias",
  "/p/",
  "/crear",
  "/publicar",
  "/soporte",
  "/derechos",
  "/novedades",
  "/cuenta",
  "/ajustes",
  "/api-reventa",
  "/perfil/referidos",
  "/directorio/ranking"
];

const PULL_DISABLED_SUFFIXES = ["/editar", "/subir", "/configuracion", "/panel"];

export function pullRefreshEnabled(pathname: string): boolean {
  if (pathname === "/") return true;
  const blocked = PULL_DISABLED_PREFIXES.some((prefix) =>
    prefix.endsWith("/") ? pathname.startsWith(prefix) : pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
  return !blocked && !PULL_DISABLED_SUFFIXES.some((suffix) => pathname.endsWith(suffix));
}
