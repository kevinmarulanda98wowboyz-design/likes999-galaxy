// Compatibilidad para WebViews antiguos de Android. La APK usa un bundle IIFE
// clásico, pero algunas APIs nuevas pueden faltar aunque la sintaxis exista.
if (typeof globalThis === "undefined") {
  (window as unknown as { globalThis: Window }).globalThis = window;
}

if (!String.prototype.replaceAll) {
  Object.defineProperty(String.prototype, "replaceAll", {
    configurable: true,
    writable: true,
    value(this: string, search: string | RegExp, replacement: string) {
      if (search instanceof RegExp) {
        if (!search.global) throw new TypeError("replaceAll requiere una RegExp global");
        return this.replace(search, replacement);
      }
      return this.split(String(search)).join(replacement);
    }
  });
}

if (!Promise.allSettled) {
  (Promise as unknown as { allSettled: typeof Promise.allSettled }).allSettled = ((values: Iterable<unknown>) =>
    Promise.all(
      Array.from(values, (value) =>
        Promise.resolve(value).then(
          (result) => ({ status: "fulfilled", value: result }),
          (reason) => ({ status: "rejected", reason })
        )
      )
    )) as typeof Promise.allSettled;
}

if (typeof queueMicrotask !== "function") {
  window.queueMicrotask = (callback: () => void) => {
    Promise.resolve().then(callback).catch((error) => window.setTimeout(() => { throw error; }, 0));
  };
}

const cryptoObject = globalThis.crypto;
if (cryptoObject && typeof cryptoObject.randomUUID !== "function") {
  (cryptoObject as unknown as { randomUUID: () => string }).randomUUID = () => {
    const bytes = new Uint8Array(16);
    cryptoObject.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
  };
}
