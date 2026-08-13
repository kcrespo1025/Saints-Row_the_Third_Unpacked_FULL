#!/usr/bin/env python3
"""Export Saints Row: The Third ccmesh_pc/gcmesh_pc pairs to Wavefront OBJ.

Format reference: Yepoleb/saintsrow-python (mesh.py / common.py) plus the
XeNTaX / saintsrowmods thread "Decoding the Saints Row 3 mesh format".

Layouts handled:
  gcmesh_pc = u32 gpu_crc | 12B padding | u16/u32 index buffer
              | align16 | vertex buffer(s) | u32 gpu_crc (copy)

  vertex (32B, format 3) = pos(3xf32) | normal(4xu8 snorm)
              | tangent(4xu8 snorm) | weights(4xu8) | bones(4xi8) | u(2) | v(2)
  vertex (28B, other)     = pos(3xf32) | normal(4xu8 snorm)
              | weights(4xu8) | bones(4xi8) | u(2) | v(2)
"""

from __future__ import annotations

import argparse
import csv
import io
import struct
from pathlib import Path


# --------------------------------------------------------------------------
# binary reader
# --------------------------------------------------------------------------

class VBinIO:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0

    def read(self, n: int) -> bytes:
        out = self.data[self.pos:self.pos + n]
        self.pos += n
        return out

    def seek(self, offset: int, whence: int = io.SEEK_SET) -> None:
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        elif whence == io.SEEK_END:
            self.pos = len(self.data) + offset

    def tell(self) -> int:
        return self.pos

    def skip(self, num: int) -> None:
        self.pos += num

    def align(self, num: int) -> None:
        self.pos = (self.pos + num - 1) & ~(num - 1)

    def unpack(self, fmt: str):
        size = struct.calcsize(fmt)
        out = struct.unpack("<" + fmt, self.read(size))
        return out[0] if len(out) == 1 else out

    u8 = lambda self: self.unpack("B")
    i8 = lambda self: self.unpack("b")
    u16 = lambda self: self.unpack("H")
    u32 = lambda self: self.unpack("I")
    f32 = lambda self: self.unpack("f")
    vec3 = lambda self: self.unpack("3f")
    vec4 = lambda self: self.unpack("4f")

    def read_ptr(self) -> int:
        val = self.u32()
        self.skip(4)
        return val


def _read_ptr(io_):
    val = io_.u32()
    io_.skip(4)
    return val


def _scan_material_records(io_, count):
    """Locate the first of `count` chained material records.

    Each record starts with a u32 size and records are laid out back to
    back, so a chain is valid when every u32 size is sane and the offsets
    line up.  Returns (start_offset, [sizes]) or (start, None).
    """
    start = io_.tell()
    for off in range(0, 64, 8):
        pos = start + off
        sizes = []
        ok = True
        for _ in range(count):
            io_.seek(pos)
            size = io_.u32()
            if not (0x20 <= size <= 0x4000):
                ok = False
                break
            sizes.append(size)
            pos += size
        if ok:
            return start + off, sizes
    return start, None


def read_cstring(io_, maxlen: int = 1 << 20) -> bytes:
    start = io_.tell()
    end = io_.data.find(b"\x00", start, start + maxlen)
    if end < 0:
        end = start
    io_.seek(end + 1)
    return io_.data[start:end]


def _texture_name_at(data: bytes, offset: int) -> bytes:
    if not (0 <= offset < len(data)):
        return b""
    end = data.find(b"\x00", offset)
    if end < 0:
        end = len(data)
    return data[offset:end]


# --------------------------------------------------------------------------
# mesh structures
# --------------------------------------------------------------------------

class IndexBuffer:
    def __init__(self, io_):
        self.num_indices = io_.u32()
        io_.skip(4)
        self.indices_p = _read_ptr(io_)
        self.index_size = io_.u8()
        self.prim_type = io_.u8()
        self.num_blocks = io_.u16()
        io_.skip(4)


class BoneMap:
    def __init__(self, io_):
        self.num_mapped_bones = io_.u16()
        io_.skip(6)
        self.mapped_bone_list_p = _read_ptr(io_)
        self.num_bone_groups = io_.u16()
        io_.skip(6)
        self.bone_group_list_p = _read_ptr(io_)


class VertexBuffer:
    def __init__(self, io_):
        self.num_verts = io_.u32()
        self.vert_stride_0 = io_.u8()
        self.vertex_format = io_.u8()
        self.num_uv_channels = io_.u8()
        self.vert_stride_1 = io_.u8()
        self.render_data_p = _read_ptr(io_)
        self.verts_p = _read_ptr(io_)


class RlMesh:
    def __init__(self, io_):
        mesh_start = io_.tell() - 16
        self.mesh_flags = io_.u32()
        self.num_sub_meshes = io_.u32()
        self.sub_meshes_p = _read_ptr(io_)
        self.num_vertex_buffers = io_.u32()
        io_.skip(4)
        self.vertex_buffers_p = _read_ptr(io_)
        self.index_buffer = IndexBuffer(io_)
        self.bone_map = BoneMap(io_)
        self.position_scale = io_.vec3()
        self.position_offset = io_.vec3()

        io_.seek(mesh_start + self.vertex_buffers_p)
        self.vertex_buffers = [VertexBuffer(io_) for _ in range(self.num_vertex_buffers)]

        io_.seek(mesh_start + self.sub_meshes_p)
        self.sub_meshes = [Submesh(io_) for _ in range(self.num_sub_meshes)]
        for sub_mesh in self.sub_meshes:
            sub_mesh.render_blocks = [RenderBlock(io_) for _ in range(sub_mesh.num_render_blocks)]

        self.crc = io_.u32()


class Submesh:
    def __init__(self, io_):
        self.num_render_blocks = io_.u32()
        self.bmin = io_.vec3()
        self.bmax = io_.vec3()
        io_.skip(4)
        self.render_blocks_p = _read_ptr(io_)
        self.render_blocks_bone_groups_pp = _read_ptr(io_)
        self.render_blocks = []


class RenderBlock:
    def __init__(self, io_):
        self.material_map_idx = io_.u16()
        self.vertex_buffer_idx = io_.u16()
        self.start_index = io_.u32()
        self.num_indices = io_.u32()
        self.minimum_index = io_.u32()
        self.maximum_index = io_.u32()


class MaterialTexture:
    def __init__(self, io_):
        self.texture_handle = io_.u32()
        self.name_checksum = io_.u32()
        self.texture_stage = io_.u16()
        self.texture_flags = io_.u16()
        self.name = None


class Material:
    """SR3 material record (ThomasJepp RenderLibMaterialData layout).

    Layout: u32 size | align(8) | RenderLibMaterialData(0x30)
            | align(4) | NumTextures x TextureDesc(0x0C)
            | align(4) | NumConstants x u32 checksums
            | align(16) | NumConstants x float4.

    Some assets carry an extra 4-byte field between the struct and the
    texture descriptors, so the descriptor block is located by validation.
    """

    def __init__(self, io_):
        mat_start = io_.tell()
        self.size = io_.u32()
        io_.skip(4)
        self.shader_handle = io_.u32()
        self.name_checksum = io_.u32()
        self.mat_flags = io_.u32()
        self.num_textures = io_.u16()
        self.num_constants = io_.u8()
        self.max_constants = io_.u8()
        self.textures_p = _read_ptr(io_)
        self.constant_name_checksum_p = _read_ptr(io_)
        self.constant_block_p = _read_ptr(io_)
        self.alpha_shader_handle = io_.u32()
        io_.skip(4)
        self.textures = self._read_texture_descs(io_, mat_start)
        io_.seek(mat_start + self.size)

    def _read_texture_descs(self, io_, mat_start):
        if not (0 < self.num_textures <= 16):
            return []
        limit = mat_start + self.size
        base = io_.tell()
        for candidate in (base, base - 4):
            if candidate < mat_start or candidate + 12 * self.num_textures > limit:
                continue
            io_.seek(candidate)
            descs = [MaterialTexture(io_) for _ in range(self.num_textures)]
            if all(d.name_checksum != 0 for d in descs):
                io_.seek(candidate + 12 * self.num_textures)
                return descs
        io_.seek(base)
        return [MaterialTexture(io_) for _ in range(self.num_textures)]


class MeshFile:
    """Parsed .ccmesh_pc + its .gcmesh_pc GPU data."""

    def __init__(self, cc_path: Path, gc_path: Path):
        cc = cc_path.read_bytes()
        gc = gc_path.read_bytes()
        io_ = VBinIO(cc)

        self.vfile_version = io_.u16()
        self.vfile_rev = io_.u16()
        self.reference_data_size = io_.u32()
        self.reference_data_start = io_.u32()
        self.reference_count = io_.u32()
        io_.skip(16)
        self.references = [read_cstring(io_) for _ in range(self.reference_count)]
        io_.align(16)

        self.signature = io_.u32()
        self.version = io_.u16()
        self.mesh_flags = io_.u16()

        self.num_navpoints = io_.u16()
        self.num_rig_bones = io_.u16()
        self.num_materials = io_.u16()
        self.num_material_maps = io_.u16()
        self.num_lods_per_submesh = io_.u16()
        self.num_submesh_vids = io_.u16()
        io_.skip(4)

        _read_ptr(io_)          # navpoints_p
        _read_ptr(io_)          # rig_bone_indices_p
        self.bounding_center = io_.vec3()
        self.bounding_radius = io_.f32()
        self.num_cspheres = io_.u16()
        self.num_ccylinders = io_.u16()
        io_.skip(4)
        _read_ptr(io_)          # cspheres_p
        _read_ptr(io_)          # ccylinders_p
        self.mesh_p = _read_ptr(io_)
        _read_ptr(io_)          # material_maps_pp
        _read_ptr(io_)          # material_map_name_crcs_p
        _read_ptr(io_)          # materials_pp
        self.num_logical_submeshes = io_.u32()
        io_.skip(4)
        _read_ptr(io_)          # submesh_vids_p
        _read_ptr(io_)          # submesh_lod_info_p

        self.texture_name_size = io_.u32()
        io_.align(16)
        io_.skip(1)
        self.texture_name_data = io_.read(self.texture_name_size)
        io_.align(16)

        for _ in range(self.num_navpoints):
            io_.skip(64 + 4 + 12 + 16)
        io_.align(16)
        for _ in range(self.num_cspheres):
            io_.skip(4 + 4 + 12 + 4)
        io_.align(16)
        for _ in range(self.num_ccylinders):
            io_.skip(4 + 4 + 12 + 12 + 4 + 4)
        io_.align(16)
        for _ in range(self.num_rig_bones):
            io_.skip(4)
        io_.align(8)

        mesh_start = io_.tell()
        self.mesh_version = io_.u16()
        io_.skip(2)
        self.mesh_gpu_data_crc = io_.u32()
        self.mesh_cpu_data_size = io_.u32()
        self.mesh_gpu_data_size = io_.u32()
        self.rlmesh = RlMesh(io_)
        io_.seek(mesh_start + self.mesh_cpu_data_size)
        io_.align(8)

        for _ in range(self.num_material_maps):
            _read_ptr(io_)
        for _ in range(self.num_material_maps):
            io_.u32()
        for _ in range(self.num_material_maps):
            io_.u32()
        io_.align(8)

        material_start, _ = _scan_material_records(io_, self.num_materials)
        io_.seek(material_start)
        self.materials = [Material(io_) for _ in range(self.num_materials)]
        io_.align(16)

        num_submesh_vids = self.num_submesh_vids
        if self.version < 0x2A:
            num_submesh_vids = self.num_logical_submeshes
        for _ in range(num_submesh_vids):
            io_.u32()
        io_.align(8)
        for _ in range(self.num_logical_submeshes * self.num_lods_per_submesh):
            io_.u16()

        for mat in self.materials:
            for tex in mat.textures:
                name = _texture_name_at(self.texture_name_data, tex.texture_handle)
                tex.name = name if name in self.references else ""

        self._read_gpu(gc)

    def _read_gpu(self, gc: bytes):
        gio = VBinIO(gc)
        self.gpu_crc = gio.u32()
        gio.seek(16)
        ib = self.rlmesh.index_buffer
        if ib.index_size == 2:
            raw = gio.read(ib.num_indices * 2)
            self.indices = struct.unpack("<%dH" % ib.num_indices, raw) if raw else []
        else:
            raw = gio.read(ib.num_indices * 4)
            self.indices = struct.unpack("<%dI" % ib.num_indices, raw) if raw else []
        gio.align(16)

        self.vertices = []
        self.vertex_offsets = []
        for vb in self.rlmesh.vertex_buffers:
            base = len(self.vertices)
            self.vertex_offsets.append(base)
            for _ in range(vb.num_verts):
                self.vertices.append(self._read_vertex(gio, vb.vertex_format))
            self.vertex_offsets.append(base + vb.num_verts)

    def _read_vertex(self, gio, vertex_format: int) -> dict:
        pos = gio.vec3()
        normal = tuple((b - 127) / 128.0 for b in gio.read(4))
        if vertex_format == 3:
            tangent = tuple((b - 127) / 128.0 for b in gio.read(4))
        else:
            tangent = None
        weights = tuple(gio.read(4))
        bones = tuple(gio.read(4))
        u = gio.u16() / 1023.0
        v = gio.u16() / 1023.0
        return {
            "pos": pos,
            "normal": normal,
            "tangent": tangent,
            "weights": weights,
            "bones": bones,
            "uv": (u, v),
        }


# --------------------------------------------------------------------------
# triangle strip decoding
# --------------------------------------------------------------------------

def decode_triangles(indices, prim_type: int):
    """Decode a triangle strip / list into (a, b, c) index triples."""
    if prim_type == 4:  # D3DPT_TRIANGLELIST
        for i in range(0, len(indices) - 2, 3):
            a, b, c = indices[i], indices[i + 1], indices[i + 2]
            if a != b and b != c and a != c:
                yield a, b, c
        return

    if len(indices) < 3:
        return
    a, b = indices[0], indices[1]
    winding = -1
    cursor = 2
    while cursor < len(indices):
        c = indices[cursor]
        cursor += 1
        if c in (0xFFFF, 0xFFFFFFFF):
            if cursor + 1 >= len(indices):
                break
            a, b = indices[cursor], indices[cursor + 1]
            cursor += 2
            winding = -1
            continue
        if a != b and b != c and a != c:
            yield (a, c, b) if winding > 0 else (a, b, c)
        a, b = b, c
        winding = -winding


# --------------------------------------------------------------------------
# export
# --------------------------------------------------------------------------

def export_obj(mesh: MeshFile, output: Path, scale: float = 1.0) -> dict:
    out = []
    mtl_name = output.with_suffix(".mtl").name
    out.append(f"mtllib {mtl_name}")

    tex_names = set()
    for mat in mesh.materials:
        for tex in mat.textures:
            if tex.name:
                tex_names.add(tex.name.decode("ascii", "replace"))

    for v in mesh.vertices:
        x, y, z = v["pos"]
        out.append(f"v {x * scale:.6f} {y * scale:.6f} {z * scale:.6f}")
    for v in mesh.vertices:
        out.append(f"vt {v['uv'][0]:.6f} {v['uv'][1]:.6f}")
    for v in mesh.vertices:
        nx, ny, nz = v["normal"][:3]
        out.append(f"vn {nx:.6f} {ny:.6f} {nz:.6f}")

    for sub_idx, sub in enumerate(mesh.rlmesh.sub_meshes):
        for block in sub.render_blocks:
            mat = None
            if block.material_map_idx < len(mesh.materials):
                mat = mesh.materials[block.material_map_idx]
            mat_name = _material_name(mat, sub_idx, block.material_map_idx)
            base = mesh.vertex_offsets[block.vertex_buffer_idx]
            lo = block.start_index
            hi = min(block.start_index + block.num_indices, len(mesh.indices))
            block_indices = mesh.indices[lo:hi]
            out.append(f"g {mat_name}")
            out.append(f"usemtl {mat_name}")
            for a, b, c in decode_triangles(block_indices, mesh.rlmesh.index_buffer.prim_type):
                ia, ib_, ic = base + a, base + b, base + c
                out.append(f"f {ia + 1}/{ia + 1}/{ia + 1} {ib_ + 1}/{ib_ + 1}/{ib_ + 1} {ic + 1}/{ic + 1}/{ic + 1}")

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(out) + "\n", encoding="ascii", newline="\n")

    mtl_lines = []
    seen = set()
    for mat in mesh.materials:
        name = _material_name(mat, 0, 0, dedupe=False) or "material"
        if name in seen:
            continue
        seen.add(name)
        mtl_lines.append(f"newmtl {name}")
        for tex in mat.textures:
            tex_name = tex.name.decode("ascii", "replace") if tex.name else ""
            if not tex_name:
                continue
            if tex.texture_stage == 0:
                stage = "map_Kd"
            elif tex_name.rstrip("\x00").lower().endswith("_n.tga"):
                stage = "map_Bump"
            else:
                stage = "map_Ks"
            mtl_lines.append(f"{stage} {tex_name}")
    output.with_suffix(".mtl").write_text("\n".join(mtl_lines) + "\n", encoding="ascii", newline="\n")

    return {"vertices": len(mesh.vertices), "triangles": sum(
        1 for s in mesh.rlmesh.sub_meshes for b in s.render_blocks for _ in decode_triangles(
            mesh.indices[b.start_index:b.start_index + b.num_indices], mesh.rlmesh.index_buffer.prim_type))}


def _material_name(mat, sub_idx, block_idx, dedupe=True):
    if mat is None:
        return f"mat_{sub_idx}_{block_idx}"
    name = mat.name_checksum if mat.name_checksum else None
    if mat.num_textures and mat.textures and mat.textures[0].name:
        name = mat.textures[0].name.decode("ascii", "replace")
    return str(name) if name is not None else f"mat_{sub_idx}_{block_idx}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path, help="extracted SR3 root")
    parser.add_argument("-o", "--output", type=Path, help="OBJ output root (default: <root>/obj)")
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
        row = {"source": str(ccmesh.relative_to(root)), "output": "", "vertices": 0, "triangles": 0, "status": ""}
        try:
            if not gcmesh.is_file():
                raise FileNotFoundError(f"missing pair: {gcmesh.name}")
            mesh = MeshFile(ccmesh, gcmesh)
            output = output_root / ccmesh.relative_to(root).with_suffix(".obj")
            info = export_obj(mesh, output)
            row.update(output=str(output.relative_to(output_root)), vertices=info["vertices"],
                       triangles=info["triangles"], status="ok")
            exported += 1
        except (OSError, ValueError, struct.error) as error:
            row.update(status=f"error: {error}")
            failed += 1
        rows.append(row)
    manifest.parent.mkdir(parents=True, exist_ok=True)
    with manifest.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=("source", "output", "vertices", "triangles", "status"))
        writer.writeheader()
        writer.writerows(rows)
    print(f"pairs={len(pairs)} exported={exported} failed={failed} manifest={manifest}")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
