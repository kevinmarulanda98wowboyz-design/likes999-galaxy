import test from "node:test";
import assert from "node:assert/strict";

import { blurhashToDataUrl, encodeBlurhash } from "../src/features/photo-viewer/blurhash.ts";

globalThis.document = {
  createElement() {
    return {
      width: 0,
      height: 0,
      getContext() {
        return {
          createImageData(width, height) {
            return { data: new Uint8ClampedArray(width * height * 4) };
          },
          putImageData() {}
        };
      },
      toDataURL() {
        return "data:image/png;base64,dGVzdA==";
      }
    };
  }
};

test("blurhash encoder emits a valid hash and decoder consumes it", () => {
  const width = 4;
  const height = 3;
  const pixels = new Uint8ClampedArray(width * height * 4);
  for (let index = 0; index < width * height; index += 1) {
    pixels[index * 4] = (index * 37) % 256;
    pixels[index * 4 + 1] = (index * 71) % 256;
    pixels[index * 4 + 2] = (index * 113) % 256;
    pixels[index * 4 + 3] = 255;
  }

  const hash = encodeBlurhash(pixels, width, height);
  assert.match(hash, /^[0-9A-Za-z#$%*+,\-.:;=?@\[\]^_{|}~]{6,100}$/);
  assert.equal(hash.length, 6 + 2 * (4 * 3 - 1));
  assert.equal(blurhashToDataUrl(hash), "data:image/png;base64,dGVzdA==");
});

test("blurhash decoder rejects malformed or empty input", () => {
  assert.equal(blurhashToDataUrl(""), "");
  assert.equal(blurhashToDataUrl("bad"), "");
  assert.equal(
    blurhashToDataUrl("LEHV6nWB2yk8pyo0adR*.7kCMdnj"),
    "data:image/png;base64,dGVzdA=="
  );
});
