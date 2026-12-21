/* Polyfills ES5 para WebViews antiguos de Android. Se carga antes del bundle. */
(function (global) {
  if (typeof global.globalThis === "undefined") {
    global.globalThis = global;
  }

  if (!Object.fromEntries) {
    Object.fromEntries = function (entries) {
      var result = {};
      if (!entries) return result;
      for (var i = 0; i < entries.length; i += 1) {
        var pair = entries[i];
        result[pair[0]] = pair[1];
      }
      return result;
    };
  }

  if (!Object.values) {
    Object.values = function (object) {
      var values = [];
      for (var key in object) {
        if (Object.prototype.hasOwnProperty.call(object, key)) values.push(object[key]);
      }
      return values;
    };
  }

  if (!Object.entries) {
    Object.entries = function (object) {
      var entries = [];
      for (var key in object) {
        if (Object.prototype.hasOwnProperty.call(object, key)) entries.push([key, object[key]]);
      }
      return entries;
    };
  }

  function flatten(input, depth, output) {
    for (var i = 0; i < input.length; i += 1) {
      var value = input[i];
      if (depth > 0 && Object.prototype.toString.call(value) === "[object Array]") {
        flatten(value, depth - 1, output);
      } else {
        output.push(value);
      }
    }
    return output;
  }

  if (!Array.prototype.flat) {
    Array.prototype.flat = function (depth) {
      var level = typeof depth === "number" ? depth : 1;
      return flatten(this, level, []);
    };
  }

  if (!Array.prototype.flatMap) {
    Array.prototype.flatMap = function (callback, thisArg) {
      var mapped = [];
      for (var i = 0; i < this.length; i += 1) {
        mapped.push(callback.call(thisArg, this[i], i, this));
      }
      return flatten(mapped, 1, []);
    };
  }

  if (!Array.prototype.includes) {
    Array.prototype.includes = function (value) {
      return this.indexOf(value) !== -1;
    };
  }

  if (!String.prototype.replaceAll) {
    String.prototype.replaceAll = function (search, replacement) {
      if (search instanceof RegExp) {
        if (!search.global) throw new TypeError("replaceAll requiere una RegExp global");
        return this.replace(search, replacement);
      }
      return this.split(String(search)).join(replacement);
    };
  }

  if (!String.prototype.padStart) {
    String.prototype.padStart = function (length, pad) {
      var text = String(this);
      var fill = pad === undefined ? " " : String(pad);
      while (text.length < length) text = fill + text;
      return text.slice(-length);
    };
  }

  if (!String.prototype.padEnd) {
    String.prototype.padEnd = function (length, pad) {
      var text = String(this);
      var fill = pad === undefined ? " " : String(pad);
      while (text.length < length) text += fill;
      return text.slice(0, length);
    };
  }

  if (!Promise.allSettled) {
    Promise.allSettled = function (values) {
      return Promise.all(
        Array.prototype.map.call(values, function (value) {
          return Promise.resolve(value).then(
            function (result) {
              return { status: "fulfilled", value: result };
            },
            function (reason) {
              return { status: "rejected", reason: reason };
            }
          );
        })
      );
    };
  }

  if (!Promise.prototype.finally) {
    Promise.prototype.finally = function (callback) {
      var promise = this;
      return promise.then(
        function (value) {
          return Promise.resolve(callback()).then(function () {
            return value;
          });
        },
        function (reason) {
          return Promise.resolve(callback()).then(function () {
            throw reason;
          });
        }
      );
    };
  }

  if (typeof global.queueMicrotask !== "function") {
    global.queueMicrotask = function (callback) {
      Promise.resolve().then(callback).catch(function (error) {
        global.setTimeout(function () {
          throw error;
        }, 0);
      });
    };
  }

  if (global.crypto && typeof global.crypto.randomUUID !== "function") {
    global.crypto.randomUUID = function () {
      var bytes = new Uint8Array(16);
      global.crypto.getRandomValues(bytes);
      bytes[6] = (bytes[6] & 0x0f) | 0x40;
      bytes[8] = (bytes[8] & 0x3f) | 0x80;
      var hex = "";
      for (var i = 0; i < bytes.length; i += 1) {
        hex += (bytes[i] + 0x100).toString(16).slice(1);
      }
      return hex.slice(0, 8) + "-" + hex.slice(8, 12) + "-" + hex.slice(12, 16) + "-" + hex.slice(16, 20) + "-" + hex.slice(20);
    };
  }
})(window);
