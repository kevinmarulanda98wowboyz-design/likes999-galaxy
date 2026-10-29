"""M60 — synthetic capture builders for tests.

Every byte these helpers produce is **synthetic**: hand-built PCAP / PCAPNG
frames with known addresses. They let the parsers and the comparison engine be
tested without a network, without ``scapy`` and without ever touching Free Fire.

The frames are deliberately simple: Ethernet + IPv4 + TCP/UDP, plus an optional
plain DNS query. Nothing here is a real capture of anything.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

SYNTHETIC_NOTE = "captura sintetica de laboratorio; no es trafico real"


@dataclass(frozen=True)
class SynthPacket:
    """One synthetic frame: addresses, ports and an optional DNS name."""

    src_ip: str
    dst_ip: str
    src_port: int
    dst_port: int
    proto: str = "tcp"          # "tcp" | "udp"
    ts: float = 0.0
    payload: bytes = b""
    dns_name: str = ""          # only used when dst_port == 53 and proto == "udp"


def _ipv4_bytes(addr: str) -> bytes:
    return bytes(int(part) for part in addr.split("."))


def _dns_query(name: str) -> bytes:
    header = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0)
    qname = b"".join(bytes([len(l)]) + l.encode("ascii") for l in name.split(".")) + b"\x00"
    return header + qname + struct.pack("!HH", 1, 1)


def _frame(pkt: SynthPacket) -> bytes:
    payload = pkt.payload
    if pkt.dns_name and pkt.proto == "udp" and pkt.dst_port == 53:
        payload = _dns_query(pkt.dns_name)
    eth = b"\x02\x00\x00\x00\x00\x01" + b"\x02\x00\x00\x00\x00\x02" + struct.pack("!H", 0x0800)
    if pkt.proto == "tcp":
        proto_num = 6
        l4 = struct.pack("!HHIIBBHHH", pkt.src_port, pkt.dst_port, 0, 0, 0x50, 0x18, 65535, 0, 0) + payload
    else:
        proto_num = 17
        l4 = struct.pack("!HHHH", pkt.src_port, pkt.dst_port, 8 + len(payload), 0) + payload
    total_len = 20 + len(l4)
    ip = struct.pack(
        "!BBHHHBBH4s4s",
        0x45, 0, total_len, 0, 0, 64, proto_num, 0,
        _ipv4_bytes(pkt.src_ip), _ipv4_bytes(pkt.dst_ip),
    )
    return eth + ip + l4


def build_pcap(packets: list[SynthPacket], *, linktype: int = 1) -> bytes:
    """A classic little-endian PCAP with the given synthetic packets."""
    header = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, linktype)
    out = bytearray(header)
    for pkt in packets:
        frame = _frame(pkt)
        sec = int(pkt.ts)
        usec = int(round((pkt.ts - sec) * 1_000_000))
        out += struct.pack("<IIII", sec, usec, len(frame), len(frame))
        out += frame
    return bytes(out)


def build_pcapng(packets: list[SynthPacket], *, linktype: int = 1) -> bytes:
    """A minimal PCAPNG: SHB + IDB + one EPB per packet."""
    def block(block_type: int, body: bytes) -> bytes:
        total = 12 + len(body)
        padding = (4 - (len(body) % 4)) % 4
        total += padding
        return struct.pack("<II", block_type, total) + body + b"\x00" * padding + struct.pack("<I", total)

    shb = block(0x0A0D0D0A, struct.pack("<IHHq", 0x1A2B3C4D, 1, 0, -1))
    idb = block(0x00000001, struct.pack("<HHI", linktype, 0, 65535))
    out = bytearray(shb + idb)
    for pkt in packets:
        frame = _frame(pkt)
        sec = int(pkt.ts)
        usec = int(round((pkt.ts - sec) * 1_000_000))
        ts = sec * 1_000_000 + usec
        body = struct.pack("<IIIII", 0, (ts >> 32) & 0xFFFFFFFF, ts & 0xFFFFFFFF, len(frame), len(frame)) + frame
        out += block(0x00000006, body)
    return bytes(out)


__all__ = ["SYNTHETIC_NOTE", "SynthPacket", "build_pcap", "build_pcapng"]
