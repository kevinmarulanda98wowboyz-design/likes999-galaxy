const ROOT_PATHS = new Set(["/", "/entrar", "/registro", "/recuperar", "/login-tactico"]);

export function isRootPath(pathname: string) {
  return ROOT_PATHS.has(pathname) || pathname.startsWith("/recuperar/");
}

export function parentPath(pathname: string) {
  const parts = pathname.split("/").filter(Boolean);
  if (parts[0] === "u" && parts[2] === "conexiones") return `/u/${parts[1]}`;
  if (parts[0] === "u" && parts[2] === "trofeos") return `/u/${parts[1]}`;
  if (parts[0] === "u") return "/directorio";
  if (parts[0] === "chat" && parts[1]) return "/chat";
  if ((parts[0] === "grupos" || parts[0] === "clanes") && parts[1]) return `/${parts[0]}`;
  if (parts[0] === "crear" && parts[1] === "historia" && parts[2] === "editar") return "/crear/historia";
  if (parts[0] === "crear" && parts.length > 1) return "/crear";
  if (parts[0] === "ajustes" && parts.length > 1) return "/ajustes";
  if (parts[0] === "comunidad" && parts[1] === "herramientas") return parts[2] ? "/comunidad/herramientas" : "/comunidad";
  if (parts[0] === "directorio" && parts[1]) return "/directorio";
  if (parts[0] === "herramientas" && parts.length > 1) return "/herramientas";
  if (parts[0] === "servicios" && parts.length > 1) return "/servicios";
  if (parts[0] === "planes" && parts[1] === "elite") return "/planes/vip";
  if (parts[0] === "perfil" && parts[1] === "referidos") return parts[2] ? "/perfil/referidos" : "/perfil";
  if (parts[0] === "perfil") return "/perfil";
  if (parts[0] === "soporte" && parts[1]) return "/soporte";
  return "/";
}
