// Captura TLS de Free Fire sin repack.
//
// Uso:
//   frida -H 127.0.0.1:44444 -f com.dts.freefireth -l tools/garena/ssl_capture.js 2>&1 | tee cap.log
//
// No usa libFFWebRequest: engancha todos los módulos que exporten SSL_*.
// Etiquetas: SIN-HOOKS, HOOK-GLOBAL, ARMADO, DESARMADO, TOKEN.

const CAP = 8192;
const SCAN = 4096;
const WINDOW_MS = 240000;
const SCAN_UNTIL = Date.now() + 300000;
const SESSION = /majorlogin|loginbp|freefiremobile|garena/i;
const OAUTH = /accounts\.google\.com|googleapis\.com|facebook\.com|appleid\.apple\.com|\/oauth|id_token/i;
const TRIGGER = /majorlogin|loginbp|freefiremobile|garena|oauth|accounts\.google\.com|facebook\.com|appleid|access_token|id_token/i;
const JWT = /eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}/;

const hooked = new Set();
const hookedAddr = new Set();
let hookedCount = 0;
let armed = false;
let armedKind = 'session';
let until = 0;

let SPEC = [];
try {
  SPEC = JSON.parse(File.readAllText('/data/local/tmp/ssl_hooks.json'));
} catch (e) {
  SPEC = [];
}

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
  if (!bytes.length) return '';
  let out = '';
  for (let i = 0; i < bytes.length; i += 4096) {
    out += String.fromCharCode.apply(null, bytes.subarray(i, i + 4096));
  }
  return out;
}

function hexOf(bytes) {
  let out = '';
  for (let i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, '0');
  return out;
}

function dump(tag, key, p, n) {
  if (!p || !n || n <= 0) return;
  const now = Date.now();
  const scan = ascii(p, Math.min(n, SCAN));
  const session = SESSION.test(scan);
  const oauth = OAUTH.test(scan);

  if (!armed && now < SCAN_UNTIL && (session || oauth || TRIGGER.test(scan))) {
    armed = true;
    armedKind = session ? 'session' : 'oauth';
    until = now + WINDOW_MS;
    console.log('=== ARMADO ===', armedKind);
  }
  if (!armed) return;
  if (now > until) {
    armed = false;
    console.log('=== DESARMADO ===');
    return;
  }

  const len = Math.min(n, CAP);
  const bytes = readBytes(p, len);
  console.log(tag, key, n, n > CAP ? '(truncado)' : '', hexOf(bytes));

  const hit = ascii(p, len).match(JWT);
  if (hit) {
    const kind = oauth || (!session && armedKind !== 'session') ? 'OAUTH' : 'TOKEN';
    console.log(kind, tag, key, hit[0]);
  }
}

function attachBoth(w, r, label) {
  if (w && !hookedAddr.has(w.toString())) {
    hookedAddr.add(w.toString());
    Interceptor.attach(w, {
      onEnter(a) {
        dump('REQ', a[0].toString(), a[1], a[2].toUInt32());
      },
    });
  }
  if (r && !hookedAddr.has(r.toString())) {
    hookedAddr.add(r.toString());
    Interceptor.attach(r, {
      onEnter(a) {
        this.key = a[0].toString();
        this.buf = a[1];
        this.len = a[2].toUInt32();
      },
      onLeave(ret) {
        const got = ret.toInt32();
        if (got > 0) dump('RES', this.key, this.buf, Math.min(got, this.len));
      },
    });
  }
  if (w || r) {
    hookedCount++;
    console.log('hook', label);
  }
}

function attachSpecFor(m) {
  const entries = SPEC.filter((e) => e.lib === m.name);
  if (!entries.length) return false;
  for (const e of entries) {
    const addr = m.base.add(e.offset);
    if (hookedAddr.has(addr.toString())) continue;
    hookedAddr.add(addr.toString());
    if (e.name === 'SSL_write') {
      Interceptor.attach(addr, {
        onEnter(a) { dump('REQ', a[0].toString(), a[1], a[2].toUInt32()); },
      });
    } else {
      Interceptor.attach(addr, {
        onEnter(a) { this.key = a[0].toString(); this.buf = a[1]; this.len = a[2].toUInt32(); },
        onLeave(ret) {
          const got = ret.toInt32();
          if (got > 0) dump('RES', this.key, this.buf, Math.min(got, this.len));
        },
      });
    }
  }
  hookedCount++;
  console.log('hook-spec', m.name, entries.length);
  return true;
}

function hook(m) {
  if (!m || !m.name || hooked.has(m.name)) return;
  const w = m.findExportByName('SSL_write');
  const r = m.findExportByName('SSL_read');
  if (w || r) {
    hooked.add(m.name);
    attachBoth(w, r, m.name);
    return;
  }
  if (attachSpecFor(m)) hooked.add(m.name);
}

Process.enumerateModules().filter((m) => m.name.endsWith('.so')).forEach(hook);

let observer = null;
try {
  observer = Process.attachModuleObserver({ onAdded: hook });
} catch (e) {
  const timer = setInterval(() => {
    Process.enumerateModules().filter((m) => m.name.endsWith('.so')).forEach(hook);
  }, 500);
  setTimeout(() => clearInterval(timer), 300000);
}
setTimeout(() => {
  if (observer) observer.detach();
}, 300000);

setTimeout(() => {
  if (hookedCount > 0) return;
  console.log('=== SIN-HOOKS === ningún módulo exporta SSL_write/SSL_read');
  if (typeof Module.findGlobalExportByName !== 'function') {
    console.log('=== SIN-HOOKS-GLOBAL === sin API de export global');
    return;
  }
  const g = Module.findGlobalExportByName('SSL_write');
  const gr = Module.findGlobalExportByName('SSL_read');
  if (!g && !gr) {
    console.log('=== SIN-HOOKS-GLOBAL === tampoco hay export global');
    return;
  }
  console.log('=== HOOK-GLOBAL ===');
  attachBoth(g, gr, 'global');
}, 12000);
