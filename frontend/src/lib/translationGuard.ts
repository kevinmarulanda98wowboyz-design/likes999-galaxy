/**
 * Google Translate reescribe el DOM por su cuenta: envuelve nodos de texto en
 * <font> y los mueve de padre. React conserva la referencia al nodo original y,
 * al actualizar, llama a removeChild/insertBefore sobre un nodo que ya no es
 * hijo directo. Eso lanza NotFoundError y desmonta la interfaz.
 *
 * El parche no intenta impedir la traduccion. Solo hace que la reconciliacion
 * de React sea tolerante a que el traductor haya movido el nodo: localiza el
 * hijo directo que lo contiene y opera sobre el. Sin el parche, cualquier
 * cambio de estado posterior a "Traducir pagina" puede romper el arbol.
 */
type NodeLike = {
  parentNode: NodeLike | null;
  removeChild(child: NodeLike): NodeLike;
  insertBefore(newNode: NodeLike, referenceNode: NodeLike | null): NodeLike;
  replaceChild(newNode: NodeLike, oldNode: NodeLike): NodeLike;
};

type GuardedNodePrototype = NodeLike & { __griidTranslationSafe?: boolean };

function directChildOf(parent: NodeLike, node: NodeLike): NodeLike | null {
  let current: NodeLike | null = node;
  while (current && current.parentNode !== parent) current = current.parentNode;
  return current && current.parentNode === parent ? current : null;
}

export function makeTranslationSafe(proto: GuardedNodePrototype): void {
  if (proto.__griidTranslationSafe) return;
  proto.__griidTranslationSafe = true;

  const removeChild = proto.removeChild;
  const insertBefore = proto.insertBefore;
  const replaceChild = proto.replaceChild;

  proto.removeChild = function removeChildSafe(child: NodeLike) {
    if (child.parentNode === this) return removeChild.call(this, child);
    const wrapper = directChildOf(this, child);
    return wrapper ? removeChild.call(this, wrapper) : child;
  };

  proto.insertBefore = function insertBeforeSafe(
    newNode: NodeLike,
    referenceNode: NodeLike | null
  ) {
    if (!referenceNode || referenceNode.parentNode === this) {
      return insertBefore.call(this, newNode, referenceNode);
    }
    const wrapper = directChildOf(this, referenceNode);
    return insertBefore.call(this, newNode, wrapper);
  };

  proto.replaceChild = function replaceChildSafe(
    newNode: NodeLike,
    oldNode: NodeLike
  ) {
    if (oldNode.parentNode === this) {
      return replaceChild.call(this, newNode, oldNode);
    }
    const wrapper = directChildOf(this, oldNode);
    return wrapper
      ? replaceChild.call(this, newNode, wrapper)
      : insertBefore.call(this, newNode, null);
  };
}

export function installTranslationGuard(): void {
  if (typeof Node === "undefined") return;
  makeTranslationSafe(Node.prototype as unknown as GuardedNodePrototype);
}
