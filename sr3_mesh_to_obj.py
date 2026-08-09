#!/usr/bin/env python3
"""Export Saints Row: The Third ccmesh/gcmesh pairs to Wavefront OBJ.

The format notes used here come from the archived XeNTaX SR3 mesh importer:
the ccmesh header carries the vertex count, while the paired gcmesh stores a
16-bit triangle strip followed by 32-byte vertex records.
"""

from __future__ import annotations

import argparse
import csv
import math
import struct
from pathlib import Path


SCALE = 39.3700787
VERTEX_SIZE = 32


def find_mesh_counts(header: bytes) -> tuple[int, int]:
    """Find the SR3 mesh record used by the historical importer."""
    marker = b"\x10\x00\x00\x00\x00\x00\x00\x00\x02"
    start = 0
    while True:
        offset = header.find(marker, start)
        if offset < 0:
            raise ValueError("mesh record marker not found")
        # The old importer skips 63 bytes after the marker's 16 byte value.
        counts = offset + len(marker) + 63
        if counts + 8 <= len(header):
            vertex_count = struct.unpack_from("<I", header, counts)[0]
            index_bytes = struct.unpack_from("<I", header, counts + 16)[0]
            if 0 < vertex_count <= 10_000_000 and index_bytes > 0:
                return vertex_count, index_bytes
        start = offset + 1


def read_mesh(ccmesh: Path, gcmesh: Path) -> tuple[list[tuple[float, float, float]], list[tuple[int, int, int]], str]:
    cc_data = ccmesh.read_bytes()
    gc_data = gcmesh.read_bytes()
    vertex_count, index_bytes = find_mesh_counts(cc_data)
    candidates = [
        (index_bytes, len(gc_data) - 4),
        (index_bytes + 4, len(gc_data)),
    ]
    for stride in range(16, 65, 4):
        candidates.extend(
            (len(gc_data) - vertex_count * stride - trailer, len(gc_data) - trailer)
            for trailer in range(0, 33, 4)
        )
    vertex_data_offset = None
    vertex_stride = None
    best_partial = None
    for candidate_offset, candidate_end in candidates:
        if candidate_offset < 4 or candidate_offset >= len(gc_data):
            continue
        remainder = candidate_end - candidate_offset
        if remainder % vertex_count:
            continue
        candidate_stride = remainder // vertex_count
        if candidate_stride >= 12:
            valid = True
            valid_count = 0
            for index in range(min(vertex_count, 128)):
                x, y, z = struct.unpack_from("<3f", gc_data, candidate_offset + index * candidate_stride)
                if not all(math.isfinite(value) and abs(value) < 1_000_000 for value in (x, y, z)):
                    valid = False
                    break
                valid_count += 1
            if not valid:
                if best_partial is None or valid_count > best_partial[0]:
                    best_partial = (valid_count, candidate_offset, candidate_stride)
                continue
            vertex_data_offset = candidate_offset
            vertex_stride = candidate_stride
            break
    status = "ok"
    if vertex_data_offset is None or vertex_stride is None:
        if best_partial is None or best_partial[0] < 3:
            raise ValueError("invalid vertex/index boundary")
        _, vertex_data_offset, vertex_stride = best_partial
        status = "partial"
    index_count = (vertex_data_offset - 4) // 2
    indices = list(struct.unpack_from(f"<{index_count}H", gc_data, 4))
    vertices = []
    actual_count = vertex_count
    for index in range(vertex_count):
        x, y, z = struct.unpack_from("<3f", gc_data, vertex_data_offset + index * vertex_stride)
        if not all(math.isfinite(value) and abs(value) < 1_000_000 for value in (x, y, z)):
            actual_count = index
            status = "partial"
            break
        vertices.append((x * SCALE, -z * SCALE, y * SCALE))
    if not vertices:
        raise ValueError("empty vertex buffer")

    faces: list[tuple[int, int, int]] = []
    if len(indices) < 3:
        raise ValueError("index stream is too short")
    a, b = indices[0], indices[1]
    winding = -1
    cursor = 2
    while cursor < len(indices):
        c = indices[cursor]
        cursor += 1
        if c >= actual_count:
            if cursor + 1 >= len(indices):
                break
            a, b = indices[cursor], indices[cursor + 1]
            cursor += 2
            winding = -1
            continue
        if a < actual_count and b < actual_count and c < actual_count and len({a, b, c}) == 3:
            faces.append((a, c, b) if winding > 0 else (a, b, c))
        a, b = b, c
        winding = -winding
    if not faces:
        raise ValueError("no valid triangle faces decoded")
    return vertices, faces, status


def write_obj(output: Path, source: Path, vertices, faces, status: str) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="ascii", newline="\n") as stream:
        stream.write(f"# Converted from {source.name} ({status})\n")
        for x, y, z in vertices:
            stream.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        for a, b, c in faces:
            stream.write(f"f {a + 1} {b + 1} {c + 1}\n")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, help="extracted SR3 root")
    parser.add_argument("-o", "--output", type=Path, help="OBJ output root (default: <root>\\obj)")
    parser.add_argument("--limit", type=int, help="export at most this many pairs")
    parser.add_argument("--manifest", type=Path, help="CSV manifest path")
    args = parser.parse_args()

    root = args.root.resolve()
    output_root = (args.output or root / "obj").resolve()
    manifest = (args.manifest or output_root / "mesh_export_manifest.csv").resolve()
    rows = []
    pairs = sorted(root.rglob("*.ccmesh_pc"))
    exported = failed = 0
    for ccmesh in pairs:
        if args.limit is not None and exported >= args.limit:
            break
        gcmesh = ccmesh.with_name(ccmesh.name.replace(".ccmesh_pc", ".gcmesh_pc"))
        row = {"source": str(ccmesh.relative_to(root)), "output": "", "vertices": 0, "faces": 0, "status": ""}
        try:
            if not gcmesh.is_file():
                raise FileNotFoundError(f"missing pair: {gcmesh.name}")
            vertices, faces, status = read_mesh(ccmesh, gcmesh)
            output = output_root / ccmesh.relative_to(root).with_suffix("").with_suffix(".obj")
            write_obj(output, ccmesh, vertices, faces, status)
            row.update(output=str(output.relative_to(output_root)), vertices=len(vertices), faces=len(faces), status=status)
            exported += 1
        except (OSError, ValueError, struct.error) as error:
            row.update(status=f"error: {error}")
            failed += 1
        rows.append(row)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("source", "output", "vertices", "faces", "status"))
        writer.writeheader()
        writer.writerows(rows)
    print(f"pairs={len(pairs)} exported={exported} failed={failed} manifest={manifest}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
