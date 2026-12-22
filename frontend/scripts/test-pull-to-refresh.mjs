import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { pullRefreshEnabled } from "../src/lib/pullToRefreshPolicy.ts";

const read = (path) => readFileSync(new URL(path, import.meta.url), "utf8");

test("notificaciones, mensajes y las páginas de datos permiten refrescar", () => {
  for (const path of [
    "/",
    "/notificaciones",
    "/chat",
    "/chat/42",
    "/comunidad",
    "/explorar",
    "/buscar",
    "/directorio",
    "/u/7",
    "/grupos/1/chat",
    "/clanes/2/chat",
    "/wallet",
    "/servicios",
    "/planes/vip",
    "/perfil/potenciador"
  ]) {
    assert.equal(pullRefreshEnabled(path), true, path);
  }
});

test("formularios, historias y pantallas inmersivas no se recargan al arrastrar", () => {
  for (const path of [
    "/entrar",
    "/registro",
    "/crear/publicacion",
    "/cuenta/editar",
    "/ajustes",
    "/historias",
    "/p/10/0",
    "/admin",
    "/soporte",
    "/grupos/1/configuracion"
  ]) {
    assert.equal(pullRefreshEnabled(path), false, path);
  }
});

test("el gesto exige estar arriba y no roba formularios ni carruseles", () => {
  const hook = read("../src/lib/usePullToRefresh.ts");
  assert.match(hook, /scrollableAncestor/);
  assert.match(hook, /scrollTop/);
  assert.match(hook, /FORM_SELECTOR/);
  assert.match(hook, /isHorizontalScroller/);
  assert.match(hook, /preventDefault/);
  assert.match(hook, /threshold/);
});

test("el refresco invalida las consultas activas de la página actual", () => {
  const global = read("../src/features/pull-to-refresh/GlobalPullToRefresh.tsx");
  assert.match(global, /invalidateQueries\(\{ refetchType: "active" \}\)/);
  assert.match(global, /refreshConfig\(\)/);
  assert.match(global, /refresh\(\)/);
  assert.match(read("../src/App.tsx"), /<GlobalPullToRefresh \/>/);
  assert.doesNotMatch(read("../src/features/home/HomePage.tsx"), /pullIndicator|pullRef/);
});
