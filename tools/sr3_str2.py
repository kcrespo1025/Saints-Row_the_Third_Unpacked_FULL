#!/usr/bin/env python3
"""Parse Saints Row: The Third .str2_pc streaming container files.

Format derived from rodrigonh/ThomasJepp.SaintsRow (SaintsRow/Stream2/).
The SR3 header uses a u32 container count (SR4 uses i16).

Container:
  u16 name_len | name | u8 container_type | u16 flags | u16 primitive_count
  | u32 packfile_base_offset | u8 compression_type | u16 stub_parent_len | stub_parent
  | i32 aux_data_size | aux_data | i32 total_compressed_read_size
  | primitive_sizes[count] (8 bytes: cpu u32 + gpu u32)
  | primitives[count] (u16 name_len | name | 13-byte PrimitiveData)

PrimitiveData (13 bytes): u8 type | u8 allocator | u8 flags | u8 extension_index
  | u32 cpu_size | u32 gpu_size | u8 allocation_group
"""

from __future__ import annotations

import struct
from pathlib import Path

SIGNATURE = 0x51890ACE


class Str2:
    def __init__(self, path: Path):
        self.path = path
        data = path.read_bytes()
        self.signature, self.version, self.num_containers = struct.unpack_from("<III", data, 0)
        if self.signature != SIGNATURE:
            raise ValueError(f"not a str2 file: {path.name}")

        self.allocator_types: dict[int, str] = {}
        self.primitive_types: dict[int, str] = {}
        self.container_types: dict[int, str] = {}

        off = 12

        def read_type_table(target: dict):
            count = struct.unpack_from("<I", data, off)[0]
            off_ = off + 4
            for _ in range(count):
                slen = struct.unpack_from("<H", data, off_)[0]
                off_ += 2
                name = data[off_:off_ + slen].decode("ascii", "replace")
                off_ += slen
                tid = data[off_]
                off_ += 1
                target[tid] = name
            return off_

        off = read_type_table(self.allocator_types)
        off = read_type_table(self.primitive_types)
        off = read_type_table(self.container_types)

        self.containers = []
        for _ in range(self.num_containers):
            container = self._read_container(data, off)
            off = container["end"]
            self.containers.append(container)

    def _read_string(self, data: bytes, off: int):
        slen = struct.unpack_from("<H", data, off)[0]
        off += 2
        s = data[off:off + slen].decode("ascii", "replace")
        return s, off + slen

    def _read_container(self, data: bytes, off: int):
        name, off = self._read_string(data, off)
        container_type = data[off]; off += 1
        flags, prim_count = struct.unpack_from("<HH", data, off); off += 4
        base_offset = struct.unpack_from("<I", data, off)[0]; off += 4
        compression_type = data[off]; off += 1
        stub_name, off = self._read_string(data, off)
        aux_size = struct.unpack_from("<i", data, off)[0]; off += 4
        aux = data[off:off + aux_size]; off += aux_size
        total_read_size = struct.unpack_from("<i", data, off)[0]; off += 4

        sizes = []
        for _ in range(prim_count):
            cpu_sz, gpu_sz = struct.unpack_from("<II", data, off); off += 8
            sizes.append((cpu_sz, gpu_sz))

        primitives = []
        for _ in range(prim_count):
            pname, off = self._read_string(data, off)
            ptype, allocator, pflags, ext_idx = data[off:off + 4]
            cpu_size, gpu_size = struct.unpack_from("<II", data, off + 4)
            alloc_group = data[off + 12]
            off += 13
            primitives.append({
                "name": pname, "type": ptype, "allocator": allocator,
                "flags": pflags, "ext_index": ext_idx,
                "cpu_size": cpu_size, "gpu_size": gpu_size,
                "allocation_group": alloc_group,
            })

        return {
            "name": name, "container_type": container_type, "flags": flags,
            "primitive_count": prim_count, "base_offset": base_offset,
            "compression_type": compression_type, "stub_parent": stub_name,
            "aux_size": aux_size, "total_read_size": total_read_size,
            "sizes": sizes, "primitives": primitives, "end": off,
        }


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("str2", type=Path)
    parser.add_argument("-l", "--list", action="store_true", help="list containers and primitives")
    args = parser.parse_args()
    s = Str2(args.str2.resolve())
    print(f"{s.path.name}: sig={s.signature:#x} version={s.version} containers={s.num_containers}")
    print("allocator_types:", s.allocator_types)
    print("primitive_types:", s.primitive_types)
    print("container_types:", s.container_types)
    for c in s.containers:
        print(f"\n[{c['container_type']}] '{c['name']}' flags={c['flags']:#x} "
              f"prims={c['primitive_count']} base={c['base_offset']:#x} "
              f"comp={c['compression_type']} aux={c['aux_size']} total={c['total_read_size']}")
        for p in c["primitives"]:
            print(f"    type={p['type']} '{p['name']}' ext={p['ext_index']} "
                  f"cpu={p['cpu_size']} gpu={p['gpu_size']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
