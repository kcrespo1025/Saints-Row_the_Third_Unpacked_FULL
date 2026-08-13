#!/usr/bin/env python3
"""Extract Saints Row: The Third textures (cpeg_pc + gpeg_pc) to PNG.

Format reference: scanti's "The format of the SR3 texture files" post on
saintsrowmods.com.  The cpeg_pc/cvbm_pc files hold metadata, the matching
gpeg_pc/gvbm_pc files hold raw DDS payloads (no 128 byte DDS header).

Layout:
  cpeg header: 4s "GEKV" | i32 version(13) | i32 size_cpeg | i32 size_gpeg
               | i32 num_textures | i16 num_textures_dup | i16 unknown
  per texture: u64 data_offset | u16 width | u16 height | u32 format
               | 6 bytes flags | u8 has_alpha | 12 bytes flags2
               | u8 num_mip_levels | u32 data_size | 32 bytes zeros
               followed by a null-terminated texture name.

  Formats: 400=DXT1 401=DXT3 402=DXT5 701=DXT5alt 403=R5G6B5 404=A1R5G5B5
           405=A4R4G4B4 406=R8G8B8 407=A8R8G8B8 408=V8U8 409=CxV8U8 410=A8
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path


class Cpeg:
    def __init__(self, cpeg_path: Path, gpeg_path: Path):
        cpu = cpeg_path.read_bytes()
        self.gpu = gpeg_path.read_bytes()
        magic, self.version, size_cpeg, size_gpeg, self.num_textures, ntd, u3 = \
            struct.unpack_from("<4siiiiih", cpu, 0)
        if magic != b"GEKV":
            raise ValueError(f"not a cpeg file: {cpeg_path.name}")
        self.textures = []
        rec_off = 24
        name_off = 24 + 72 * self.num_textures
        for _ in range(self.num_textures):
            data_offset, width, height = struct.unpack_from("<QHH", cpu, rec_off)
            tex_format = struct.unpack_from("<I", cpu, rec_off + 12)[0]
            flags = cpu[rec_off + 16:rec_off + 22]
            has_alpha = cpu[rec_off + 22]
            flags2 = cpu[rec_off + 23:rec_off + 35]
            num_mips = cpu[rec_off + 35]
            data_size = struct.unpack_from("<I", cpu, rec_off + 36)[0]
            end = cpu.find(b"\x00", name_off)
            name = cpu[name_off:end].decode("ascii", "replace")
            self.textures.append({
                "name": name,
                "data_offset": data_offset,
                "width": width,
                "height": height,
                "format": tex_format,
                "flags": flags,
                "has_alpha": has_alpha,
                "flags2": flags2,
                "num_mips": num_mips,
                "data_size": data_size,
            })
            rec_off += 72
            name_off = end + 1

    def payload(self, tex: dict) -> bytes:
        start = tex["data_offset"]
        return self.gpu[start:start + tex["data_size"]]


# --------------------------------------------------------------------------
# DXT decoding
# --------------------------------------------------------------------------

def _rgb565(value: int):
    return (
        ((value >> 11) & 0x1F) * 255 // 31,
        ((value >> 5) & 0x3F) * 255 // 63,
        (value & 0x1F) * 255 // 31,
    )


def _dxt1_block(block: bytes):
    """Decode one 8 byte DXT1 block to 16 RGB(A) colors."""
    c0 = _rgb565(int.from_bytes(block[0:2], "little"))
    c1 = _rgb565(int.from_bytes(block[2:4], "little"))
    bits = int.from_bytes(block[4:8], "little")
    if c0 > c1:
        table = (c0, c1,
                 ((c0[0] * 2 + c1[0]) // 3, (c0[1] * 2 + c1[1]) // 3, (c0[2] * 2 + c1[2]) // 3),
                 ((c0[0] + c1[0] * 2) // 3, (c0[1] + c1[1] * 2) // 3, (c0[2] + c1[2] * 2) // 3))
        alpha = (255,) * 16
    else:
        table = (c0, c1,
                 ((c0[0] + c1[0]) // 2, (c0[1] + c1[1]) // 2, (c0[2] + c1[2]) // 2),
                 (0, 0, 0))
        alpha = (255,) * 12 + (0,) * 4
    out = []
    for y in range(4):
        for x in range(4):
            idx = (bits >> (2 * (y * 4 + x))) & 3
            r, g, b = table[idx]
            out.append((r, g, b, alpha[y * 4 + x]))
    return out


def _dxt3_block(block: bytes):
    """Decode one 16 byte DXT3 block (alpha nibbles + DXT1 color)."""
    alpha_bits = int.from_bytes(block[0:8], "little")
    colors = _dxt1_block(block[8:16])
    out = []
    for i in range(16):
        a = ((alpha_bits >> (4 * i)) & 0xF) * 17
        r, g, b, _ = colors[i]
        out.append((r, g, b, a))
    return out


def _dxt5_block(block: bytes):
    """Decode one 16 byte DXT5 block (alpha endpoints + DXT1 color)."""
    a0, a1 = block[0], block[1]
    alpha_bits = int.from_bytes(block[2:8], "little")
    if a0 > a1:
        atable = (a0,) + (a1,) + tuple(
            ((8 - i) * a0 + (i - 1) * a1) // 7 for i in range(2, 8))
    else:
        atable = (a0,) + (a1,) + tuple(
            ((6 - i) * a0 + (i - 1) * a1) // 5 for i in range(2, 6)) + (0, 255)
    colors = _dxt1_block(block[8:16])
    out = []
    for i in range(16):
        a = atable[(alpha_bits >> (3 * i)) & 7]
        r, g, b, _ = colors[i]
        out.append((r, g, b, a))
    return out


def _decode_block(block: bytes, tex_format: int):
    if tex_format == 400:
        return _dxt1_block(block)
    if tex_format == 401:
        return _dxt3_block(block)
    if tex_format == 402 or tex_format == 701:
        return _dxt5_block(block)
    raise ValueError(f"unsupported format {tex_format}")


def decode_dxt(payload: bytes, width: int, height: int, tex_format: int):
    block_size = 8 if tex_format == 400 else 16
    bw = (width + 3) // 4
    bh = (height + 3) // 4
    rows = bytearray()
    offset = 0
    for by in range(bh):
        row = bytearray()
        for bx in range(bw):
            raw = payload[offset:offset + block_size]
            offset += block_size
            block = _decode_block(raw, tex_format)
            for i in range(16):
                px = bx * 4 + i % 4
                py = by * 4 + i // 4
                if px >= width or py >= height:
                    continue
                row += bytes(block[i])
        rows.extend(row)
    return bytes(rows)


def decode_uncompressed(payload: bytes, width: int, height: int, tex_format: int):
    count = width * height
    if tex_format == 403:  # R5G6B5
        vals = struct.unpack(f"<{count}H", payload[:count * 2])
        out = bytearray()
        for v in vals:
            out += bytes(_rgb565(v)) + b"\xff"
        return bytes(out)
    if tex_format == 404:  # A1R5G5B5
        vals = struct.unpack(f"<{count}H", payload[:count * 2])
        out = bytearray()
        for v in vals:
            out += bytes((((v >> 10) & 0x1F) * 255 // 31,
                          ((v >> 5) & 0x1F) * 255 // 31,
                          (v & 0x1F) * 255 // 31,
                          ((v >> 15) & 1) * 255))
        return bytes(out)
    if tex_format == 405:  # A4R4G4B4
        vals = struct.unpack(f"<{count}H", payload[:count * 2])
        out = bytearray()
        for v in vals:
            out += bytes((((v >> 8) & 0xF) * 17, ((v >> 4) & 0xF) * 17,
                          (v & 0xF) * 17, ((v >> 12) & 0xF) * 17))
        return bytes(out)
    if tex_format == 406:  # R8G8B8
        out = bytearray()
        for i in range(count):
            out += payload[i * 3:i * 3 + 3] + b"\xff"
        return bytes(out)
    if tex_format == 407:  # A8R8G8B8
        out = bytearray()
        for i in range(count):
            out += payload[i * 4:i * 4 + 3] + payload[i * 4 + 3:i * 4 + 4]
        return bytes(out)
    if tex_format == 410:  # A8
        return bytes(b for px in range(count) for b in (255, 255, 255, payload[px]))
    raise ValueError(f"unsupported format {tex_format}")


def decode_image(payload: bytes, width: int, height: int, tex_format: int) -> bytes:
    if tex_format in (400, 401, 402, 701):
        return decode_dxt(payload, width, height, tex_format)
    return decode_uncompressed(payload, width, height, tex_format)


# --------------------------------------------------------------------------
# PNG output
# --------------------------------------------------------------------------

def write_png(path: Path, rgba: bytes, width: int, height: int):
    import zlib
    stride = width * 4
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw += rgba[y * stride:(y + 1) * stride]
    png = bytearray()
    png += b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png += b"\x00\x00\x00\rIHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr) & 0xFFFFFFFF)
    compressed = zlib.compress(bytes(raw), 6)
    png += struct.pack(">I", len(compressed)) + b"IDAT" + compressed
    png += struct.pack(">I", zlib.crc32(b"IDAT" + compressed) & 0xFFFFFFFF)
    png += b"\x00\x00\x00\x00IEND" + struct.pack(">I", zlib.crc32(b"IEND") & 0xFFFFFFFF)
    path.write_bytes(png)


def convert(cpeg_path: Path, gpeg_path: Path, out_dir: Path) -> dict:
    cpeg = Cpeg(cpeg_path, gpeg_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    info = []
    for tex in cpeg.textures:
        if tex["format"] not in (400, 401, 402, 701, 403, 404, 405, 406, 407, 410):
            info.append((tex["name"], "unsupported", tex["format"]))
            continue
        rgba = decode_image(cpeg.payload(tex), tex["width"], tex["height"], tex["format"])
        out = out_dir / (tex["name"].rstrip("\x00") + ".png")
        write_png(out, rgba, tex["width"], tex["height"])
        info.append((tex["name"], "ok", tex["format"]))
    return {"textures": len(cpeg.textures), "info": info}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("cpeg", type=Path, help=".cpeg_pc or .cvbm_pc file")
    parser.add_argument("-o", "--output", type=Path, help="output directory (default: beside input)")
    args = parser.parse_args()
    cpeg = args.cpeg.resolve()
    gpeg = cpeg.with_name(cpeg.name.replace(".cpeg_pc", ".gpeg_pc").replace(".cvbm_pc", ".gvbm_pc"))
    if not gpeg.is_file():
        print(f"missing GPU data file: {gpeg}")
        return 1
    out_dir = (args.output or cpeg.parent).resolve()
    result = convert(cpeg, gpeg, out_dir)
    for name, status, fmt in result["info"]:
        print(f"{status}: {name} (format {fmt})")
    print(f"done: {result['textures']} textures -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
