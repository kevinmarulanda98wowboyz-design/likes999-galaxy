import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { makeTranslationSafe } from "../src/lib/translationGuard.ts";

function makeHarness() {
  const proto = makePrototype();
  makeTranslationSafe(proto);
  const makeNode = (name) => {
    const node = Object.create(proto);
    node.name = name;
    node.parentNode = null;
    node.children = [];
    return node;
  };
  return { proto, makeNode };
}

function append(parent, child) {
  if (child.parentNode) child.parentNode.removeChild(child);
  child.parentNode = parent;
  parent.children.push(child);
}

function makePrototype() {
  return {
    removeChild(child) {
      const index = this.children.indexOf(child);
      if (index < 0) throw new Error("removeChild: nodo ajeno");
      this.children.splice(index, 1);
      child.parentNode = null;
      return child;
    },
    insertBefore(newNode, referenceNode) {
      const index = referenceNode
        ? this.children.indexOf(referenceNode)
        : this.children.length;
      if (index < 0) throw new Error("insertBefore: referencia ajena");
      if (newNode.parentNode) newNode.parentNode.removeChild(newNode);
      this.children.splice(index, 0, newNode);
      newNode.parentNode = this;
      return newNode;
    },
    replaceChild(newNode, oldNode) {
      const index = this.children.indexOf(oldNode);
      if (index < 0) throw new Error("replaceChild: nodo ajeno");
      if (newNode.parentNode) newNode.parentNode.removeChild(newNode);
      this.children[index] = newNode;
      newNode.parentNode = this;
      oldNode.parentNode = null;
      return oldNode;
    }
  };
}

test("sin traducción el comportamiento nativo no cambia", () => {
  const { makeNode } = makeHarness();
  const parent = makeNode("parent");
  const text = makeNode("text");
  append(parent, text);
  assert.equal(parent.removeChild(text), text);
  assert.deepEqual(parent.children, []);
});

test("React puede quitar un texto que Google Translate metió en un <font>", () => {
  const { makeNode } = makeHarness();
  const parent = makeNode("parent");
  const text = makeNode("text");
  const font = makeNode("font");
  append(parent, font);
  append(font, text);

  assert.equal(parent.removeChild(text), font);
  assert.deepEqual(parent.children, []);
});

test("React puede insertar antes de un texto que el traductor movió", () => {
  const { makeNode } = makeHarness();
  const parent = makeNode("parent");
  const text = makeNode("text");
  const font = makeNode("font");
  const added = makeNode("added");
  append(parent, font);
  append(font, text);

  parent.insertBefore(added, text);
  assert.deepEqual(parent.children, [added, font]);
});

test("React puede reemplazar un texto traducido sin lanzar", () => {
  const { makeNode } = makeHarness();
  const parent = makeNode("parent");
  const text = makeNode("text");
  const font = makeNode("font");
  const replacement = makeNode("replacement");
  append(parent, font);
  append(font, text);

  assert.equal(parent.replaceChild(replacement, text), font);
  assert.deepEqual(parent.children, [replacement]);
});

test("el parche se instala antes de renderizar React", () => {
  const main = readFileSync(new URL("../src/main.tsx", import.meta.url), "utf8");
  const guard = readFileSync(
    new URL("../src/lib/translationGuard.ts", import.meta.url),
    "utf8"
  );
  assert.match(main, /installTranslationGuard\(\)/);
  assert.ok(main.indexOf("installTranslationGuard()") < main.indexOf("createRoot("));
  assert.match(guard, /Node\.prototype/);
  assert.match(guard, /removeChild/);
  assert.match(guard, /insertBefore/);
});
