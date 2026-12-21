import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const handler = readFileSync(new URL("../src/app/native/NativeBackHandler.tsx", import.meta.url), "utf8");
const providers = readFileSync(new URL("../src/app/providers/AppProviders.tsx", import.meta.url), "utf8");
const { isRootPath, parentPath } = await import("../src/app/native/backNavigation.ts");

test("Android back vuelve por historial y nunca cierra una pantalla interna", () => {
  assert.match(handler, /App\.addListener\("backButton"/);
  assert.match(handler, /if \(canGoBack \|\| historyIndex > 0\)/);
  assert.match(handler, /navigate\(-1\)/);
  assert.match(handler, /navigate\(parentPath\(location\.pathname\), \{ replace: true \}\)/);
});

test("las rutas internas vuelven a su padre lógico", () => {
  assert.equal(parentPath("/u/13/conexiones"), "/u/13");
  assert.equal(parentPath("/u/13"), "/directorio");
  assert.equal(parentPath("/chat/9"), "/chat");
  assert.equal(parentPath("/grupos/4/configuracion"), "/grupos");
  assert.equal(parentPath("/clanes/4/chat"), "/clanes");
  assert.equal(parentPath("/crear/historia/editar"), "/crear/historia");
  assert.equal(parentPath("/ajustes/seguridad/contrasena"), "/ajustes");
  assert.equal(parentPath("/comunidad/herramientas/7"), "/comunidad/herramientas");
  assert.equal(parentPath("/planes/elite/checkout"), "/planes/vip");
  assert.equal(parentPath("/soporte/arbitraje"), "/soporte");
  assert.equal(parentPath("/u/13/trofeos"), "/u/13");
  assert.equal(parentPath("/crear/publicacion"), "/crear");
  assert.equal(parentPath("/directorio/ranking"), "/directorio");
  assert.equal(parentPath("/herramientas/fps"), "/herramientas");
  assert.equal(parentPath("/servicios/likes"), "/servicios");
  assert.equal(parentPath("/perfil/referidos/5"), "/perfil/referidos");
  assert.equal(parentPath("/perfil/potenciador"), "/perfil");
});

test("Home y entrada son raíces y exigen doble atrás", () => {
  for (const path of ["/", "/entrar", "/registro", "/recuperar", "/recuperar/nueva", "/login-tactico"]) {
    assert.equal(isRootPath(path), true, path);
  }
  assert.equal(isRootPath("/u/13"), false);
  assert.match(handler, /now - lastBackAt\.current < 2000/);
  assert.match(handler, /App\.exitApp\(\)/);
  assert.match(handler, /Presiona atrás otra vez para salir\./);
});

test("atrás con el teclado abierto solo cierra el teclado", () => {
  assert.match(handler, /document\.activeElement/);
  assert.match(handler, /active\.tagName === "INPUT"/);
  assert.match(handler, /active\.blur\(\)/);
});

test("el manejador nativo está montado dentro de los providers", () => {
  assert.match(providers, /NativeBackHandler/);
  assert.match(providers, /<NativeBackHandler \/>/);
});
