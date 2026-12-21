"""Incremental emulator PCAP reader. Only inbound game payloads reach the line parser."""
import json
import re
import struct

PORT = 14771
MASK = 0xffffffff


class Capture:
    def __init__(self):
        self.raw = bytearray()
        self.header = False
        self.latest = 0
        self.flow = None
        self.partial = b""
        self.last_data = 0

    def feed(self, chunk):
        self.raw.extend(chunk)
        if not self.header:
            if len(self.raw) < 24:
                return
            magic, major, minor, _, _, _, link = struct.unpack_from("<IHHIIII", self.raw)
            if (magic, major, minor, link) != (0xa1b2c3d4, 2, 4, 1):
                raise ValueError("Expected Ethernet PCAP (little endian, microseconds)")
            del self.raw[:24]
            self.header = True
        offset = 0
        while len(self.raw) - offset >= 16:
            sec, usec, n, original = struct.unpack_from("<IIII", self.raw, offset)
            if n > 65535 or n != original or usec >= 1000000:
                raise ValueError("Invalid or truncated capture record")
            end = offset + 16 + n
            if end > len(self.raw):
                break
            self.latest = sec + usec / 1e6
            yield from self.packet(self.latest, bytes(self.raw[offset+16:end]))
            offset = end
        del self.raw[:offset]

    def lost(self, at, reason):
        self.flow = None
        self.partial = b""
        yield at, "disconnect", {"reason": reason}

    def packet(self, at, frame):
        if len(frame) < 34 or frame[12:14] != b'\x08\x00' or frame[23] != 6:
            return
        ip = frame[14:]
        start = (ip[0] & 15) * 4
        size = int.from_bytes(ip[2:4], 'big')
        if start < 20 or size > len(ip) or size < start+20 or int.from_bytes(ip[6:8], 'big') & 0x3fff:
            yield from self.lost(at, "invalid_or_fragmented_tcp")
            return
        tcp = ip[start:size]
        src, dst, seq, ack = struct.unpack_from("!HHII", tcp)
        flags = tcp[13]
        if dst == PORT:
            # Only transport metadata, never read client commands or credentials.
            if (ip[16:20], ip[12:16], src) == self.flow:
                if flags & 7:
                    yield from self.lost(at, "client_closed")
                elif flags & 16 and 0 < (ack - self.next_seq) & MASK < 2**31:
                    yield from self.lost(at, "ack_gap")
            return
        if src != PORT:
            return
        key = ip[12:16], ip[16:20], dst
        if flags & 2:
            self.flow, self.partial = key, b""
            self.next_seq = seq = (seq + 1) & MASK
            self.last_data = 0
            yield at, "connect", {}
        if key != self.flow:
            return
        if flags & 5:
            yield from self.lost(at, "server_closed")
            return
        offset = (tcp[12] >> 4) * 4
        if not 20 <= offset <= len(tcp):
            yield from self.lost(at, "tcp_header")
            return
        payload = tcp[offset:]
        if not payload:
            return
        overlap = (self.next_seq - seq) & MASK
        if overlap >= 2**31:
            yield from self.lost(at, "sequence_gap")
            return
        payload = payload[overlap:]
        if not payload:
            return
        self.last_data = at
        self.next_seq = (self.next_seq + len(payload)) & MASK
        *lines, self.partial = (self.partial + payload).split(b"\n")
        if len(self.partial) > 65536:
            yield from self.lost(at, "line_overflow")
            return
        for line in lines:
            if not line:
                continue
            prefix, sep, body = line.partition(b"{")
            if not re.fullmatch(rb"[A-Za-z_][A-Za-z_0-9]{0,40}", prefix):
                yield from self.lost(at, "invalid_prefix")
                return
            try:
                fields = json.loads(sep + body) if sep else {}
            except (ValueError, RecursionError):
                yield from self.lost(at, "invalid_json")
                return
            yield at, prefix.decode("ascii"), fields
