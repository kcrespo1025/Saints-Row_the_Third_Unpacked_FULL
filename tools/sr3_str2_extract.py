#!/usr/bin/env python3
"""Extract Saints Row: The Third .str2_pc (and version-6 .vpp_pc) packfiles.

str2_pc files are v_packfile containers (version 6 on SR3), per
saintsrowmods2/ThomasJepp.SaintsRow Packfiles/Version06.  The data section may
be raw, condensed (files packed tightly), compressed (each file compressed),
or condensed+compressed (whole data section zlib-compressed).
"""

from __future__ import annotations

import argparse
import struct
import zlib
from pathlib import Path

SIGNATURE = 0x51890ACE
FLAG_COMPRESSED = 0x01
FLAG_CONDENSED = 0x02
HEADER_SIZE = 0x17C
ENTRY_SIZE = 0x18
SECTOR = 2048


def align(value: int, size: int) -> int:
    return (value + size - 1) // size * size


class Str2:
    def __init__(self, path: Path):
        self.path = path
        data = path.read_bytes()
        self.data = data

        descriptor, version = struct.unpack_from("<II", data, 0)
        if descriptor != SIGNATURE:
            raise ValueError(f"not a packfile: {path.name}")
        self.version = version
        self.flags = struct.unpack_from("<I", data, 0x14C)[0]
        self.sector = struct.unpack_from("<I", data, 0x150)[0]
        self.num_files = struct.unpack_from("<I", data, 0x154)[0]
        self.packfile_size = struct.unpack_from("<I", data, 0x158)[0]
        self.dir_size = struct.unpack_from("<I", data, 0x15C)[0]
        self.filename_size = struct.unpack_from("<I", data, 0x160)[0]
        self.data_size = struct.unpack_from("<I", data, 0x164)[0]
        self.compressed_data_size = struct.unpack_from("<I", data, 0x168)[0]

        self.is_compressed = bool(self.flags & FLAG_COMPRESSED)
        self.is_condensed = bool(self.flags & FLAG_CONDENSED)

        entry_offset = align(HEADER_SIZE, SECTOR)
        self._raw_entries = []
        for i in range(self.num_files):
            e = struct.unpack_from("<IIIIII", data, entry_offset + i * ENTRY_SIZE)
            self._raw_entries.append({
                "filename_offset": e[0], "sector": e[1], "start": e[2],
                "size": e[3], "compressed_size": e[4], "parent": e[5],
            })

        self.filename_offset = align(entry_offset + self.dir_size, SECTOR)
        self.data_offset = align(self.filename_offset + self.filename_size, SECTOR)

        self.files = []
        for e in self._raw_entries:
            name = self._read_name(e["filename_offset"])
            self.files.append({
                "name": name, "start": e["start"], "size": e["size"],
                "compressed_size": e["compressed_size"],
                "condensed": self.is_condensed, "compressed": self.is_compressed,
            })

        if self.is_condensed and self.is_compressed:
            comp = data[self.data_offset:self.data_offset + self.compressed_data_size]
            dec = zlib.decompressobj(15 + 32)
            self._payload = dec.decompress(comp)
            self._payload += dec.flush()
            self._payload_offset = 0
        else:
            self._payload = data
            self._payload_offset = self.data_offset

    def _read_name(self, rel_offset: int) -> str:
        off = self.filename_offset + rel_offset
        end = self.data.find(b"\x00", off)
        return self.data[off:end].decode("ascii", "replace")

    def read_file(self, entry: dict) -> bytes:
        base = self._payload_offset + entry["start"]
        return self._payload[base:base + entry["size"]]


def extract(path: Path, out_dir: Path, quiet: bool = False) -> Str2:
    s = Str2(path)
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for e in s.files:
        name = e["name"]
        if not name:
            continue
        target = out_dir / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(s.read_file(e))
        count += 1
        if not quiet:
            print(f"  {name}")
    return s


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("str2", type=Path, help=".str2_pc or .vpp_pc file")
    parser.add_argument("-o", "--output", type=Path, help="output directory (default: beside input)")
    parser.add_argument("-q", "--quiet", action="store_true", help="don't list files")
    args = parser.parse_args()

    path = args.str2.resolve()
    out_dir = (args.output or path.parent / path.stem).resolve()

    s = extract(path, out_dir, args.quiet)
    print(f"{path.name}: version={s.version:#x} flags={s.flags:#x} "
          f"compressed={s.is_compressed} condensed={s.is_condensed} "
          f"files={len(s.files)} -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
