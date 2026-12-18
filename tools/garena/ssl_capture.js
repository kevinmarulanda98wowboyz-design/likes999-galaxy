// Captura TLS de Free Fire sin repack. Uso:
//   frida -U -f com.dts.freefireth -l ssl_capture.js 2>&1 | tee cap.log
// No usa libFFWebRequest: engancha todos los módulos que exporten SSL_*.

const hooked = new Set();
const CAP = 8192;
const SCAN = 65536;
let armed = false;
let until = 0;

function readBytes(p, n) {
  try {
    const buf = p.readByteArray(n);
    return buf ? new Uint8Array(buf) : new Uint8Array(0);
  } catch (e) {
    return new Uint8Array(0);
  }
}

function ascii(p, n) {
  const bytes = readBytes(p, n);
  let text = '';
  for (let i = 0; i < bytes.length; i++) text += String.fromCharCode(bytes[i]);
  return text;
}

function dump(tag, key, p, n) {
  if (!p || !n || n <= 0) return;
  const scanLen = Math.min(n, SCAN);
  if (!armed && /MajorLogin|loginbp|client\.us\.freefiremobile/i.test(ascii(p, scanLen))) {
    armed = true;
    until = Date.now() + 90000;
    console.log('=== ARMADO ===');
  }
  if (!armed) return;
  if (Date.now() > until) {
    armed = false;
    return;
  }
  const len = Math.min(n, CAP);
  const bytes = readBytes(p, len);
  const hex = Array.from(bytes)
    .map((b) => b.toString(16).padStart(2, '0'))
    .join('');
  console.log(tag, key, n, n > CAP ? '(truncado)' : '', hex);
}

function hook(m) {
  if (!m || !m.name || hooked.has(m.name)) return;
  const w = m.findExportByName('SSL_write');
  const r = m.findExportByName('SSL_read');
  if (!w && !r) return;
  hooked.add(m.name);
  console.log('hook', m.name);
  if (w) {
    Interceptor.attach(w, {
      onEnter(a) {
        dump('REQ', a[0], a[1], a[2].toInt32());
      },
    });
  }
  if (r) {
    Interceptor.attach(r, {
      onEnter(a) {
        this.key = a[0];
        this.buf = a[1];
        this.len = a[2].toInt32();
      },
      onLeave(ret) {
        const got = ret.toInt32();
        if (got > 0) dump('RES', this.key, this.buf, Math.min(got, this.len));
      },
    });
  }
}

Process.enumerateModules().filter((m) => m.name.endsWith('.so')).forEach(hook);

// Frida 16.2+ evita el sondeo; si no está, se usa el intervalo.
let observer = null;
try {
  observer = Process.attachModuleObserver({ onAdded: hook });
} catch (e) {
  const timer = setInterval(() => {
    Process.enumerateModules().filter((m) => m.name.endsWith('.so')).forEach(hook);
  }, 500);
  setTimeout(() => clearInterval(timer), 180000);
}
setTimeout(() => {
  if (observer) observer.detach();
}, 180000);
