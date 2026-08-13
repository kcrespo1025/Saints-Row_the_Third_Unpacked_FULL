#!/usr/bin/env python3
"""Export SR3 building LOD clmesh_pc/glmesh_pc pairs to OBJ+MTL.

Format (T8/v4 static clmesh), measured from test files:
  clmesh: "T8" u16 v=4 | TEXTUREBLOCK | MODELDATA records | ... | render blocks
  MODELDATA (137B, starts Nine=9): crc | sizeMD | sizeG | flags | ... |
      IndicesCount | IndexStride(1B) | ... | VertexCount | VertexStride(1B)
  Render blocks end at crc-copy (base+sizeMD-4); each 5 x u32 =
      [mat|vb(u16/u16), start, count, min_vertex, max_vertex]
      start chains to next block start; final start+count == IndicesCount.
  glmesh region per crc: u32 crc | 12B pad | u16/u32 index buffer | align16 |
      vertex buffer(s) | u32 crc copy (region end).
  Vertex stride 20 = pos(3xf32) + normal(4xu8 snorm) + uv(2xu16 /2048).
  Secondary vertex buffers (vb>0) follow vb0, aligned to 16.
  Index stream is a triangle strip with duplicate degenerate pairs between
  quads; degenerate triangles are dropped during decode.
"""
import argparse, struct
from pathlib import Path

UV_SCALE = 2048.0


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def align16(v):
    return (v + 15) & ~15


def parse_textures(cl):
    count = struct.unpack_from("<I", cl, 12)[0]
    names, off = [], 0x20
    for _ in range(count):
        end = cl.find(b"\x00", off)
        names.append(cl[off:end].decode("ascii", "replace"))
        off = end + 1
    return names


def parse_model(cl, base):
    def u(o):
        return struct.unpack_from("<I", cl, o)[0]
    p = base
    nine = u(p); p += 4
    crc = u(p); p += 4
    size_md = u(p); p += 4
    size_g = u(p); p += 4
    flags = u(p); p += 4
    p += 28
    ind_count = u(p); p += 4
    p += 12
    idx_stride = cl[p]
    p += 1 + 1 + 2 + 4 + 4
    p += 28
    p += 12
    p += 12
    vert_count = u(p); p += 4
    vert_stride = cl[p]
    return dict(base=base, nine=nine, crc=crc, size_md=size_md,
                size_g=size_g, flags=flags, ind_count=ind_count,
                idx_stride=idx_stride, vert_count=vert_count,
                vert_stride=vert_stride)


def find_models(cl, gl):
    models = []
    p = 0
    while True:
        i = cl.find(b"\x09\x00\x00\x00", p)
        if i < 0:
            break
        if i + 137 <= len(cl):
            m = parse_model(cl, i)
            if (m["nine"] == 9 and m["crc"] not in (0, 0xFFFFFFFF)
                    and 0x60 <= m["size_md"] <= 0x4000
                    and 0 < m["size_g"] <= len(gl)
                    and gl.find(struct.pack("<I", m["crc"])) >= 0
                    and m["ind_count"] > 0):
                models.append(m)
        p = i + 1
    return models


def find_blocks(cl, mdl):
    end = mdl["base"] + mdl["size_md"]
    if end < 4 or end > len(cl):
        return None
    if u32(cl, end - 4) != mdl["crc"]:
        return None
    struct_end = mdl["base"] + 137
    for n in range(1, 128):
        start = end - 4 - n * 20
        if start < struct_end:
            break
        prev_end = 0
        blocks = []
        ok = True
        for i in range(n):
            off = start + i * 20
            packed, s, c, mn, mx = struct.unpack_from("<IIIII", cl, off)
            mat, vb = packed & 0xFFFF, packed >> 16
            if (i == 0 and s != 0) or (i > 0 and s != prev_end):
                ok = False
                break
            if c == 0 or mn > mx or mx > 0xFFFFFF:
                ok = False
                break
            prev_end = s + c
            blocks.append((mat, vb, s, c, mn, mx))
        if ok and prev_end == mdl["ind_count"]:
            return start, blocks
    return None


def decode_tris(indices):
    if len(indices) < 3:
        return
    a, b = indices[0], indices[1]
    wind = -1
    for c in indices[2:]:
        if c in (0xFFFF, 0xFFFFFFFF):
            a = b = None
            wind = -1
            continue
        if a is None:
            a = c
            continue
        if b is None:
            b = c
            continue
        if a != b and b != c and a != c:
            yield (a, c, b) if wind > 0 else (a, b, c)
        a, b = b, c
        wind = -wind


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clmesh", type=Path)
    ap.add_argument("-o", "--output", type=Path)
    args = ap.parse_args()
    cl_path = args.clmesh.resolve()
    gl_path = cl_path.with_name(cl_path.name.replace(".clmesh_pc", ".glmesh_pc")
                               .replace(".snap.cl", ".snap.gl"))
    out = (args.output or cl_path.with_suffix(".obj")).resolve()
    if not gl_path.is_file():
        raise SystemExit("missing %s" % gl_path)
    cl, gl = cl_path.read_bytes(), gl_path.read_bytes()
    textures = parse_textures(cl)
    models = find_models(cl, gl)
    if not models:
        raise SystemExit("no MODELDATA found")
    lines = ["mtllib %s" % out.with_suffix(".mtl").name]
    vv, vvt, vvn = [], [], []
    faces, mats = [], {}
    gpu_cursor = 0
    for mdl in models:
        gpu = gl.find(struct.pack("<I", mdl["crc"]), gpu_cursor)
        if gpu < 0:
            raise SystemExit("crc %08x not in glmesh" % mdl["crc"])
        gpu_cursor = gpu + 1
        ib = gpu + 16
        eb = ib + mdl["ind_count"] * (2 if mdl["idx_stride"] == 2 else 4)
        vs = align16(eb)
        blk = find_blocks(cl, mdl)
        if blk is None:
            print("  skip model %04X (no render blocks)" % mdl["base"])
            continue
        start, blocks = blk
        vb_max = max(b[1] for b in blocks)
        nv = mdl["vert_count"]
        ns = mdl["vert_stride"]
        off = vs
        vb_base = {}
        for vb in range(vb_max + 1):
            if vb == 0:
                count, stride = nv, ns
            else:
                count = max(b[5] for b in blocks if b[1] == vb) + 1
                region_end = gpu + mdl["size_g"] - 4
                rem = region_end - align16(off)
                stride = rem // count if count else 0
            base_idx = len(vv)
            vb_base[vb] = base_idx
            for i in range(count):
                o = off + i * stride
                x, y, z = struct.unpack_from("<3f", gl, o)
                u = v = 0.0
                nx = ny = nz = 0.0
                if stride >= 20:
                    b0, b1, b2, b3 = gl[o + 12:o + 16]
                    nx, ny, nz = (b0 - 127) / 128.0, (b1 - 127) / 128.0, (b2 - 127) / 128.0
                    u, v = struct.unpack_from("<HH", gl, o + 16)
                    u, v = u / UV_SCALE, v / UV_SCALE
                vv.append((x, y, z))
                vvt.append((u, v))
                vvn.append((nx, ny, nz))
            off = align16(off + count * stride)
        fmt = "<%d%s" % (mdl["ind_count"], "H" if mdl["idx_stride"] == 2 else "I")
        idx = struct.unpack_from(fmt, gl, ib)
        for mat, vb, s, c, mn, mx in blocks:
            mname = "mat_%d" % mat
            tex = textures[mat] if mat < len(textures) else ""
            mats[mname] = tex
            faces.append("g %s" % mname)
            faces.append("usemtl %s" % mname)
            for t in decode_tris(idx[s:s + c]):
                a0 = vb_base[vb] + t[0] + 1
                a1 = vb_base[vb] + t[1] + 1
                a2 = vb_base[vb] + t[2] + 1
                faces.append("f %d/%d/%d %d/%d/%d %d/%d/%d" % (a0, a0, a0, a1, a1, a1, a2, a2, a2))
    out.parent.mkdir(parents=True, exist_ok=True)
    for x, y, z in vv:
        lines.append("v %.6f %.6f %.6f" % (x, y, z))
    for u, v in vvt:
        lines.append("vt %.6f %.6f" % (u, v))
    for x, y, z in vvn:
        lines.append("vn %.6f %.6f %.6f" % (x, y, z))
    lines += faces
    out.write_text("\n".join(lines) + "\n")
    mtl = []
    for name, tex in mats.items():
        mtl.append("newmtl %s" % name)
        png = tex[:-4] + ".png" if tex.lower().endswith(".tga") else tex
        mtl.append("map_Kd %s" % png)
    out.with_suffix(".mtl").write_text("\n".join(mtl) + "\n")
    tris = sum(f.startswith("f ") for f in faces)
    print("result models=%d verts=%d tris=%d mats=%d" % (len(models), len(vv), tris, len(mats)))


if __name__ == "__main__":
    main()

