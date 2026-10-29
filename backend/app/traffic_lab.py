"""M60 — Traffic Lab.

A local, offline analysis tool for packet captures and event logs. It answers a
narrow, honest question: *what changed between a control capture and an action
capture?* It does **not** claim that a connection near a button press is that
action.

Everything here is pure standard library — no ``scapy``, no ``tshark``, no
``tcpdump`` binary — so it runs in Termux on a phone. The parsers read the
documented on-disk formats directly:

* **PCAP** (classic ``.pcap``): 24-byte global header + per-packet records.
* **PCAPNG** (``.pcapng``): section header, interface description and enhanced
  packet blocks.
* **Text logs** (``.txt``/``.log``/``.csv``/``.jsonl``): timestamped events.

What it can and cannot see
--------------------------
Link layer here is Ethernet and Linux "cooked" (SLL); network layer is IPv4 and
IPv6; transport is TCP and UDP. Anything else is counted as ``otro`` rather than
guessed. Payloads are **never** parsed for content: TLS and QUIC are opaque, and
the tool says so. DNS is only reported when the bytes are a plain DNS message on
port 53/5353; a DNS name inside TLS (DoH/DoT) is invisible and is reported as
unavailable, not invented.

Classification vocabulary (kept from M57 so the two never disagree):

* ``observado``      — a fact read directly from the file (a port, a count).
* ``correlacionado`` — a change seen in both captures, tied to a recorded mark.
* ``probable``       — a pattern that repeats across trials but is not proven.
* ``no_demostrado``  — a claim the data cannot support.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import ipaddress
import json
import struct
from dataclasses import dataclass, field
from pathlib import Path

#: Classification levels, from strongest to weakest. Reused by reports and tests.
LEVELS = ("observado", "correlacionado", "probable", "no_demostrado")

#: Ethernet + Linux cooked link types we can decode. Anything else -> "otro".
LINKTYPE_ETHERNET = 1
LINKTYPE_RAW = 101
LINKTYPE_LINUX_SLL = 113
LINKTYPE_LINUX_SLL2 = 276

ETHERTYPE_IPV4 = 0x0800
ETHERTYPE_IPV6 = 0x86DD

IPPROTO_TCP = 6
IPPROTO_UDP = 17

#: A single capture larger than this is refused by default: it is a guard, not a
#: silent truncation. The operator can raise it explicitly.
DEFAULT_MAX_BYTES = 64 * 1024 * 1024

#: Truncated or non-PCAP files must fail loudly, not parse to empty.
PCAP_MAGICS = {
    b"\xd4\xc3\xb2\xa1": "little",
    b"\xa1\xb2\xc3\xd4": "big",
    b"\x4d\x3c\xb2\xa1": "little",   # nanosecond resolution
    b"\xa1\xb2\x3c\x4d": "big",
}
PCAPNG_MAGIC = b"\x0a\x0d\x0d\x0a"


class CaptureError(Exception):
    """Raised for an unreadable, unsupported or oversized capture."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------------------- #
# Data model
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Connection:
    """One transport-level conversation, as observed. No payload is stored."""

    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    protocol: str            # "tcp" | "udp" | "otro"
    first_seen: float        # epoch seconds
    last_seen: float
    packets: int
    bytes: int
    dns_name: str = ""
    encrypted: bool = False  # TLS/QUIC ports: opaque payload

    @property
    def key(self) -> tuple:
        return (self.src_ip, self.src_port, self.dst_ip, self.dst_port, self.protocol)

    @property
    def service_key(self) -> tuple:
        """Direction-agnostic key, for "did this service appear?" questions."""
        pair = tuple(sorted(((self.src_ip, self.src_port), (self.dst_ip, self.dst_port))))
        return (pair[0], pair[1], self.protocol)

    @property
    def duration(self) -> float:
        return max(0.0, self.last_seen - self.first_seen)

    def to_dict(self) -> dict:
        return {
            "src_ip": self.src_ip,
            "dst_ip": self.dst_ip,
            "src_port": self.src_port,
            "dst_port": self.dst_port,
            "protocol": self.protocol,
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "duration_seconds": round(self.duration, 6),
            "packets": self.packets,
            "bytes": self.bytes,
            "dns_name": self.dns_name,
            "encrypted": self.encrypted,
        }


@dataclass(frozen=True)
class ManualMark:
    """A manual action the operator says they performed, with a timestamp."""

    label: str
    at: float
    tz: str = "UTC"
    note: str = ""

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "at": self.at,
            "at_iso": _iso(self.at, self.tz),
            "tz": self.tz,
            "note": self.note,
        }


@dataclass
class Capture:
    """The parsed contents of one capture or log file."""

    path: str
    sha256: str
    kind: str                       # "pcap" | "pcapng" | "text"
    connections: list[Connection] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    dns_names: list[str] = field(default_factory=list)
    dns_available: bool = True
    encrypted_flows: int = 0
    unsupported_frames: int = 0
    size_bytes: int = 0
    time_range: tuple[float, float] | None = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "path": self.path,
            "sha256": self.sha256,
            "kind": self.kind,
            "size_bytes": self.size_bytes,
            "connections": len(self.connections),
            "events": len(self.events),
            "dns_names": self.dns_names,
            "dns_available": self.dns_available,
            "encrypted_flows": self.encrypted_flows,
            "unsupported_frames": self.unsupported_frames,
            "time_range": self.time_range,
            "warnings": self.warnings,
        }


def _iso(epoch: float, tz: str = "UTC") -> str:
    zone = dt.timezone.utc
    if tz and tz not in ("UTC", "Z", "utc"):
        zone = dt.timezone(dt.timedelta(0))  # named zones need tzdata; keep UTC offset
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).astimezone(zone).isoformat()


def sha256_file(path: str | Path, *, chunk: int = 1 << 20) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


# --------------------------------------------------------------------------- #
# PCAP / PCAPNG parsing (standard library only)
# --------------------------------------------------------------------------- #
def _decode_link_frame(data: bytes, linktype: int) -> tuple[int, bytes] | None:
    """Return ``(ethertype, payload)`` for a link-layer frame, or None."""
    if linktype == LINKTYPE_ETHERNET:
        if len(data) < 14:
            return None
        ethertype = struct.unpack_from("!H", data, 12)[0]
        return ethertype, data[14:]
    if linktype == LINKTYPE_RAW:
        if not data:
            return None
        version = data[0] >> 4
        return (ETHERTYPE_IPV4 if version == 4 else ETHERTYPE_IPV6), data
    if linktype in (LINKTYPE_LINUX_SLL, LINKTYPE_LINUX_SLL2):
        # "Cooked" capture: no MAC addresses, but the protocol type is present.
        if linktype == LINKTYPE_LINUX_SLL:
            if len(data) < 16:
                return None
            ethertype = struct.unpack_from("!H", data, 14)[0]
            return ethertype, data[16:]
        if len(data) < 20:
            return None
        ethertype = struct.unpack_from("!H", data, 0)[0]
        return ethertype, data[20:]
    return None


def _parse_ip(payload: bytes, ethertype: int) -> tuple[str, str, int, bytes, bool] | None:
    """Return ``(src, dst, protocol, l4_payload, fragmented)`` or None."""
    if ethertype == ETHERTYPE_IPV4:
        if len(payload) < 20:
            return None
        ihl = (payload[0] & 0x0F) * 4
        if ihl < 20 or len(payload) < ihl:
            return None
        flags_frag = struct.unpack_from("!H", payload, 6)[0]
        fragmented = (flags_frag & 0x1FFF) != 0
        proto = payload[9]
        src = str(ipaddress.IPv4Address(payload[12:16]))
        dst = str(ipaddress.IPv4Address(payload[16:20]))
        return src, dst, proto, payload[ihl:], fragmented
    if ethertype == ETHERTYPE_IPV6:
        if len(payload) < 40:
            return None
        next_header = payload[6]
        src = str(ipaddress.IPv6Address(payload[8:24]))
        dst = str(ipaddress.IPv6Address(payload[24:40]))
        # Only the common case: no extension header chain is walked here.
        return src, dst, next_header, payload[40:], False
    return None


def _parse_ports(l4: bytes, proto: int) -> tuple[int, int, bool]:
    """Return ``(src_port, dst_port, is_dns)``; ports 0 when not applicable."""
    if proto in (IPPROTO_TCP, IPPROTO_UDP) and len(l4) >= 4:
        src_port, dst_port = struct.unpack_from("!HH", l4, 0)
        return src_port, dst_port, (src_port == 53 or dst_port == 53 or src_port == 5353 or dst_port == 5353)
    return 0, 0, False


def _try_dns_name(l4: bytes, proto: int) -> str:
    """Extract one DNS query name from a plain DNS message, or return "".

    Only a single question is read, and only from an unencrypted DNS message.
    This is deliberately narrow: a name we cannot read is reported as absent.
    ``l4`` is the transport payload including its 8-byte UDP header.
    """
    if proto != IPPROTO_UDP or len(l4) < 20:
        return ""
    dns = l4[8:]  # skip the UDP header
    if len(dns) < 12:
        return ""
    try:
        _tid, flags, qdcount = struct.unpack_from("!HHH", dns, 0)
        if qdcount < 1 or flags & 0x8000:  # a response, not a query
            return ""
        offset = 12
        labels: list[str] = []
        while offset < len(dns):
            length = dns[offset]
            if length == 0:
                break
            if length & 0xC0:  # compression pointer: not expected in a query
                return ""
            offset += 1
            chunk = dns[offset : offset + length]
            if len(chunk) != length:
                return ""
            labels.append(chunk.decode("ascii", errors="ignore"))
            offset += length
        name = ".".join(labels)
        return name if name and all(name) else ""
    except (struct.error, UnicodeDecodeError):
        return ""


def _encrypted(proto: int, src_port: int, dst_port: int) -> bool:
    """Whether the payload is opaque: TLS/HTTPS/QUIC/DoT-style ports."""
    tls_like = {443, 8443, 5228, 5229, 5230, 8883, 993, 995, 853, 2053, 2083, 2087, 2096}
    quic_like = {443, 80}
    ports = {src_port, dst_port}
    if proto == IPPROTO_TCP and ports & tls_like:
        return True
    if proto == IPPROTO_UDP and (ports & tls_like or ports & {80}):
        return True
    return False


class _Aggregator:
    """Folds packets into connections keyed by a canonical tuple."""

    def __init__(self) -> None:
        self._by_key: dict[tuple, dict] = {}
        self.dns_names: set[str] = set()
        self.dns_seen = False
        self.encrypted_flows = 0
        self.unsupported = 0
        self.first: float | None = None
        self.last: float | None = None

    def add(self, ts: float, linktype: int, frame: bytes) -> None:
        decoded = _decode_link_frame(frame, linktype)
        if decoded is None:
            self.unsupported += 1
            return
        ethertype, payload = decoded
        ip = _parse_ip(payload, ethertype)
        if ip is None:
            self.unsupported += 1
            return
        src, dst, proto, l4, _fragmented = ip
        if proto not in (IPPROTO_TCP, IPPROTO_UDP):
            self.unsupported += 1
            return
        src_port, dst_port, is_dns = _parse_ports(l4, proto)
        proto_name = "tcp" if proto == IPPROTO_TCP else "udp"
        dns_name = ""
        if is_dns:
            self.dns_seen = True
            dns_name = _try_dns_name(l4, proto)
            if dns_name:
                self.dns_names.add(dns_name)
        enc = _encrypted(proto, src_port, dst_port)
        if enc:
            self.encrypted_flows += 1
        key = (src, src_port, dst, dst_port, proto_name)
        rec = self._by_key.get(key)
        if rec is None:
            rec = {
                "src_ip": src,
                "dst_ip": dst,
                "src_port": src_port,
                "dst_port": dst_port,
                "protocol": proto_name,
                "first_seen": ts,
                "last_seen": ts,
                "packets": 0,
                "bytes": len(frame),
                "dns_name": dns_name,
                "encrypted": enc,
            }
            self._by_key[key] = rec
        rec["packets"] += 1
        rec["bytes"] += len(frame)
        rec["last_seen"] = max(rec["last_seen"], ts)
        rec["first_seen"] = min(rec["first_seen"], ts)
        if dns_name and not rec["dns_name"]:
            rec["dns_name"] = dns_name
        if self.first is None or ts < self.first:
            self.first = ts
        if self.last is None or ts > self.last:
            self.last = ts

    def connections(self) -> list[Connection]:
        return [Connection(**rec) for rec in self._by_key.values()]


def parse_pcap(data: bytes, *, path: str = "", sha: str = "") -> Capture:
    if len(data) < 24:
        raise CaptureError("pcap_truncado", "El archivo es demasiado pequeno para ser un PCAP.")
    magic = data[:4]
    if magic not in PCAP_MAGICS:
        raise CaptureError("pcap_magico", "Cabecera PCAP desconocida.")
    endian = PCAP_MAGICS[magic]
    nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
    fmt = "<" if endian == "little" else ">"
    linktype = struct.unpack_from(f"{fmt}I", data, 20)[0]
    agg = _Aggregator()
    offset = 24
    truncated = 0
    while offset + 16 <= len(data):
        ts_sec, ts_frac, incl_len, _orig_len = struct.unpack_from(f"{fmt}IIII", data, offset)
        offset += 16
        if offset + incl_len > len(data):
            truncated += 1
            break
        frame = data[offset : offset + incl_len]
        offset += incl_len
        ts = ts_sec + (ts_frac / 1e9 if nano else ts_frac / 1e6)
        agg.add(ts, linktype, frame)
    warnings: list[str] = []
    if truncated:
        warnings.append("El ultimo registro estaba truncado; se detuvo la lectura.")
    if linktype not in (LINKTYPE_ETHERNET, LINKTYPE_RAW, LINKTYPE_LINUX_SLL, LINKTYPE_LINUX_SLL2):
        warnings.append(f"Enlace no soportado (linktype={linktype}); se cuentan como 'otro'.")
    return Capture(
        path=path,
        sha256=sha,
        kind="pcap",
        connections=agg.connections(),
        dns_names=sorted(agg.dns_names),
        dns_available=agg.dns_seen,
        encrypted_flows=agg.encrypted_flows,
        unsupported_frames=agg.unsupported,
        size_bytes=len(data),
        time_range=(agg.first, agg.last) if agg.first is not None else None,
        warnings=warnings,
    )


def parse_pcapng(data: bytes, *, path: str = "", sha: str = "") -> Capture:
    if len(data) < 12 or data[:4] != PCAPNG_MAGIC:
        raise CaptureError("pcapng_magico", "Cabecera PCAPNG desconocida.")
    agg = _Aggregator()
    linktypes: dict[int, int] = {}
    interface_count = 0
    offset = 0
    warnings: list[str] = []
    while offset + 8 <= len(data):
        block_type, block_len = struct.unpack_from("<II", data, offset)
        if block_len < 12 or offset + block_len > len(data):
            warnings.append("Bloque PCAPNG incompleto; se detuvo la lectura.")
            break
        body = data[offset + 8 : offset + block_len - 4]
        if block_type == 0x00000001 and len(body) >= 8:  # Interface Description
            linktype = struct.unpack_from("<H", body, 0)[0]
            linktypes[interface_count] = linktype
            interface_count += 1
        elif block_type == 0x00000006 and len(body) >= 20:  # Enhanced Packet
            iface_id, ts_high, ts_low, cap_len, _orig = struct.unpack_from("<IIIII", body, 0)
            ts = ((ts_high << 32) | ts_low) / 1e6
            frame = body[20 : 20 + cap_len]
            linktype = linktypes.get(iface_id, LINKTYPE_ETHERNET)
            agg.add(ts, linktype, frame)
        offset += block_len
    if not linktypes:
        warnings.append("PCAPNG sin bloque de interfaz: no se puede interpretar el enlace.")
    return Capture(
        path=path,
        sha256=sha,
        kind="pcapng",
        connections=agg.connections(),
        dns_names=sorted(agg.dns_names),
        dns_available=agg.dns_seen,
        encrypted_flows=agg.encrypted_flows,
        unsupported_frames=agg.unsupported,
        size_bytes=len(data),
        time_range=(agg.first, agg.last) if agg.first is not None else None,
        warnings=warnings,
    )


# --------------------------------------------------------------------------- #
# Text / event logs
# --------------------------------------------------------------------------- #
def parse_text_log(text: str, *, path: str = "", sha: str = "") -> Capture:
    """Parse timestamped events from text, CSV or JSONL.

    Recognised forms, one event per line:
    ``ISO_TIMESTAMP label`` (optionally ``key=value`` pairs after the label),
    or JSONL ``{"at": ISO, "label": "...", ...}``.
    """
    events: list[dict] = []
    warnings: list[str] = []
    for lineno, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        event = _parse_log_line(line)
        if event is None:
            warnings.append(f"Linea {lineno} no reconocida; se ignora.")
            continue
        events.append(event)
    first = min((e["at"] for e in events), default=None)
    last = max((e["at"] for e in events), default=None)
    return Capture(
        path=path,
        sha256=sha,
        kind="text",
        events=events,
        dns_available=False,
        size_bytes=len(text.encode("utf-8")),
        time_range=(first, last) if first is not None else None,
        warnings=warnings,
    )


def _parse_log_line(line: str) -> dict | None:
    if line.startswith("{"):
        try:
            obj = json.loads(line)
        except ValueError:
            return None
        at = _to_epoch(obj.get("at") or obj.get("timestamp"))
        if at is None:
            return None
        return {
            "at": at,
            "label": str(obj.get("label") or obj.get("event") or "evento")[:64],
            "fields": {k: v for k, v in obj.items() if k not in ("at", "timestamp", "label", "event")},
        }
    parts = line.split(None, 1)
    if len(parts) < 2:
        return None
    at = _to_epoch(parts[0])
    if at is None:
        return None
    rest = parts[1].strip()
    label, _, kv = rest.partition(" ")
    fields: dict[str, str] = {}
    for pair in kv.split():
        if "=" in pair:
            key, _, value = pair.partition("=")
            fields[key] = value
    return {"at": at, "label": label[:64], "fields": fields}


def _to_epoch(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        moment = dt.datetime.fromisoformat(text)
    except ValueError:
        # A bare number is an epoch second (common in exported logs).
        try:
            return float(text)
        except ValueError:
            return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.timestamp()


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_capture(path: str | Path, *, max_bytes: int = DEFAULT_MAX_BYTES) -> Capture:
    """Load one capture or log file, choosing the parser by magic and suffix."""
    p = Path(path)
    if not p.exists():
        raise CaptureError("archivo_inexistente", f"No existe el archivo: {p}")
    size = p.stat().st_size
    if size == 0:
        raise CaptureError("archivo_vacio", f"El archivo esta vacio: {p}")
    if size > max_bytes:
        raise CaptureError(
            "archivo_demasiado_grande",
            f"{size} bytes supera el limite de {max_bytes}; sube --max-mb si es intencional.",
        )
    digest = sha256_file(p)
    with open(p, "rb") as fh:
        head = fh.read(4)
    if head in PCAP_MAGICS:
        return parse_pcap(p.read_bytes(), path=str(p), sha=digest)
    if head == PCAPNG_MAGIC:
        return parse_pcapng(p.read_bytes(), path=str(p), sha=digest)
    suffix = p.suffix.lower()
    if suffix in (".txt", ".log", ".csv", ".jsonl", ".ndjson", ".json"):
        return parse_text_log(p.read_text(encoding="utf-8", errors="replace"), path=str(p), sha=digest)
    raise CaptureError(
        "formato_no_soportado",
        f"No reconozco el formato de {p.name}: no es PCAP, PCAPNG ni un registro de texto.",
    )


# --------------------------------------------------------------------------- #
# Comparison and classification
# --------------------------------------------------------------------------- #
@dataclass
class Finding:
    """One classified observation about a trial."""

    level: str
    kind: str
    detail: str
    evidence: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"level": self.level, "kind": self.kind, "detail": self.detail, "evidence": self.evidence}


@dataclass
class TrialReport:
    """The full result of one trial (control vs action)."""

    trial_id: str
    generated_at: str
    control: dict
    action: dict
    marks: list[dict]
    new_connections: list[dict]
    persistent_connections: list[dict]
    findings: list[Finding]
    limitations: list[str]
    conclusion: str

    def to_dict(self) -> dict:
        return {
            "trial_id": self.trial_id,
            "generated_at": self.generated_at,
            "control": self.control,
            "action": self.action,
            "marks": self.marks,
            "new_connections": self.new_connections,
            "persistent_connections": self.persistent_connections,
            "findings": [f.to_dict() for f in self.findings],
            "limitations": self.limitations,
            "conclusion": self.conclusion,
        }


def _service_set(capture: Capture) -> set[tuple]:
    return {c.service_key for c in capture.connections}


def compare_trials(
    trial_id: str,
    control: Capture,
    action: Capture,
    *,
    marks: list[ManualMark] | None = None,
    correlation_window: float = 10.0,
) -> TrialReport:
    """Compare a control capture against an action capture, honestly.

    A connection is ``correlacionado`` only when it is new in the action capture
    **and** a manual mark falls inside the correlation window around it. A new
    connection with no mark near it is ``observado`` at best, never
    ``correlacionado``: proximity alone proves nothing.
    """
    marks = marks or []
    findings: list[Finding] = []
    limitations: list[str] = []

    control_services = _service_set(control)
    action_services = _service_set(action)

    new_keys = action_services - control_services
    persistent_keys = action_services & control_services

    new_connections = [c.to_dict() for c in action.connections if c.service_key in new_keys]
    persistent_connections = [c.to_dict() for c in action.connections if c.service_key in persistent_keys]

    # --- facts we can read directly ---
    findings.append(
        Finding(
            level="observado",
            kind="conteo",
            detail=(
                f"control: {len(control.connections)} conexiones, {len(control.dns_names)} nombres DNS; "
                f"accion: {len(action.connections)} conexiones, {len(action.dns_names)} nombres DNS"
            ),
            evidence={"control_connections": len(control.connections), "action_connections": len(action.connections)},
        )
    )
    findings.append(
        Finding(
            level="observado",
            kind="nuevas",
            detail=f"{len(new_connections)} conexion(es) nueva(s) en la captura de accion",
            evidence={"count": len(new_connections)},
        )
    )
    findings.append(
        Finding(
            level="observado",
            kind="persistentes",
            detail=f"{len(persistent_connections)} conexion(es) presente(s) en ambas capturas",
            evidence={"count": len(persistent_connections)},
        )
    )

    # --- correlation with marks ---
    if new_connections and marks:
        matched = 0
        for conn in new_connections:
            for mark in marks:
                if abs(conn["first_seen"] - mark.at) <= correlation_window:
                    matched += 1
                    findings.append(
                        Finding(
                            level="correlacionado",
                            kind="nueva_junto_a_marca",
                            detail=(
                                f"conexion nueva {conn['dst_ip']}:{conn['dst_port']}/{conn['protocol']} "
                                f"dentro de +/-{correlation_window:.0f}s de la marca '{mark.label}'"
                            ),
                            evidence={"connection": conn, "mark": mark.to_dict()},
                        )
                    )
                    break
        if matched == 0:
            findings.append(
                Finding(
                    level="no_demostrado",
                    kind="sin_marca_cercana",
                    detail=(
                        "hay conexiones nuevas, pero ninguna cae dentro de la ventana de "
                        "correlacion de una marca manual"
                    ),
                )
            )
    elif new_connections and not marks:
        findings.append(
            Finding(
                level="no_demostrado",
                kind="sin_marcas",
                detail="hay conexiones nuevas, pero no se registraron marcas manuales para correlacionar",
            )
        )

    # --- DNS comparison ---
    control_dns = set(control.dns_names)
    action_dns = set(action.dns_names)
    if not control.dns_available and not action.dns_available:
        limitations.append("No se observo DNS en texto claro; DoH/DoT es invisible aqui.")
    else:
        new_dns = sorted(action_dns - control_dns)
        if new_dns:
            findings.append(
                Finding(
                    level="probable",
                    kind="dns_nuevo",
                    detail=f"{len(new_dns)} nombre(s) DNS nuevos en la accion",
                    evidence={"names": new_dns},
                )
            )

    # --- encryption is a limitation, not a finding ---
    if action.encrypted_flows or control.encrypted_flows:
        limitations.append(
            f"Flujos cifrados (TLS/QUIC): control={control.encrypted_flows}, "
            f"accion={action.encrypted_flows}. El contenido no es analizable."
        )
    if action.unsupported_frames or control.unsupported_frames:
        limitations.append(
            f"Tramas no interpretadas: control={control.unsupported_frames}, "
            f"accion={action.unsupported_frames} (enlace o protocolo no soportado)."
        )

    conclusion = _conclude(findings, marks, new_connections)

    return TrialReport(
        trial_id=trial_id,
        generated_at=dt.datetime.now(dt.timezone.utc).isoformat(),
        control=control.to_dict(),
        action=action.to_dict(),
        marks=[m.to_dict() for m in marks],
        new_connections=new_connections,
        persistent_connections=persistent_connections,
        findings=findings,
        limitations=limitations,
        conclusion=conclusion,
    )


def _conclude(findings: list[Finding], marks: list[ManualMark], new_connections: list[dict]) -> str:
    correlated = [f for f in findings if f.level == "correlacionado"]
    if correlated:
        return (
            "Se observaron conexiones nuevas dentro de la ventana de una marca manual. "
            "Esto es una CORRELACION TEMPORAL, no una prueba de que esa conexion sea la "
            "accion: el contenido esta cifrado y la causalidad no se puede demostrar asi."
        )
    if new_connections and not marks:
        return (
            "Hubo conexiones nuevas, pero sin marcas manuales no se puede correlacionar. "
            "Clasificado como no demostrado."
        )
    if not new_connections:
        return (
            "No se observaron conexiones nuevas entre el control y la accion. La "
            "herramienta no inventa diferencias que no existen."
        )
    return "Resultado inconcluso: revisa las limitaciones del informe."


# --------------------------------------------------------------------------- #
# Cross-trial pattern detection
# --------------------------------------------------------------------------- #
def repeated_patterns(reports: list[TrialReport], *, min_trials: int = 2) -> list[Finding]:
    """Find connections that appear as *new* in several trials.

    A service that shows up in two or more action captures is ``probable``: it
    repeats, but repetition across trials is still not proof of cause.
    """
    counts: dict[tuple, int] = {}
    for report in reports:
        seen = {
            (c["dst_ip"], c["dst_port"], c["protocol"]) for c in report.new_connections
        }
        for key in seen:
            counts[key] = counts.get(key, 0) + 1
    patterns: list[Finding] = []
    for (ip, port, proto), n in sorted(counts.items(), key=lambda kv: -kv[1]):
        if n >= min_trials:
            patterns.append(
                Finding(
                    level="probable",
                    kind="patron_repetido",
                    detail=f"{ip}:{port}/{proto} aparecio como nueva en {n} de {len(reports)} ensayos",
                    evidence={"dst_ip": ip, "dst_port": port, "protocol": proto, "trials": n},
                )
            )
    return patterns


# --------------------------------------------------------------------------- #
# Report rendering
# --------------------------------------------------------------------------- #
def render_markdown(report: TrialReport, *, patterns: list[Finding] | None = None) -> str:
    lines: list[str] = []
    lines.append(f"# Ensayo {report.trial_id}")
    lines.append("")
    lines.append(f"- Generado: {report.generated_at}")
    lines.append(f"- Control: `{report.control['path']}` (sha256 `{report.control['sha256'][:16]}...`)")
    lines.append(f"- Accion:  `{report.action['path']}` (sha256 `{report.action['sha256'][:16]}...`)")
    lines.append("")
    lines.append("## Marcas manuales")
    if report.marks:
        for mark in report.marks:
            lines.append(f"- {mark['at_iso']} · {mark['label']} ({mark['tz']})")
    else:
        lines.append("- (ninguna)")
    lines.append("")
    lines.append("## Hallazgos")
    for finding in report.findings:
        lines.append(f"- **{finding.level}** ({finding.kind}): {finding.detail}")
    if patterns:
        lines.append("")
        lines.append("## Patrones repetidos")
        for pattern in patterns:
            lines.append(f"- **{pattern.level}** ({pattern.kind}): {pattern.detail}")
    lines.append("")
    lines.append("## Limitaciones")
    for limitation in report.limitations or ["(ninguna detectada)"]:
        lines.append(f"- {limitation}")
    lines.append("")
    lines.append("## Conclusion")
    lines.append(report.conclusion)
    lines.append("")
    return "\n".join(lines)


def write_report(report: TrialReport, out_dir: str | Path, *, patterns: list[Finding] | None = None) -> dict:
    """Write the JSON and Markdown reports; return their paths and hash."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    json_path = directory / f"trial_{report.trial_id}.json"
    md_path = directory / f"trial_{report.trial_id}.md"
    payload = report.to_dict()
    if patterns:
        payload["repeated_patterns"] = [p.to_dict() for p in patterns]
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report, patterns=patterns), encoding="utf-8")
    return {
        "json": str(json_path),
        "markdown": str(md_path),
        "json_sha256": sha256_file(json_path),
        "markdown_sha256": sha256_file(md_path),
    }


__all__ = [
    "LEVELS",
    "Capture",
    "CaptureError",
    "Connection",
    "Finding",
    "ManualMark",
    "TrialReport",
    "compare_trials",
    "load_capture",
    "parse_pcap",
    "parse_pcapng",
    "parse_text_log",
    "render_markdown",
    "repeated_patterns",
    "sha256_file",
    "write_report",
]
