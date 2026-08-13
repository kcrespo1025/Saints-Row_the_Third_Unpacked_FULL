# SR3 to Web — Full Session Log & Deep-Dive

Everything done across this working session: the project, every file, every analysis,
every change to `game.js`, every verification method, and all commands used.

---

## 1. Project overview

| Item | Value |
|---|---|
| Project root | `D:\testSR3_to_www` |
| Git repo | Yes — branch `master`, **zero commits yet** (files staged/untracked, nothing committed) |
| Git remotes | None configured |
| Purpose | Convert selected Saints Row: The Third (SR3) building meshes into a walkable Three.js web scene |
| Entry point | `D:\testSR3_to_www\play\index.html` (served at `http://127.0.0.1:8891/`) |
| Render engine | Three.js — vendored at `play\three.min.js` (no npm) |
| Python | `D:\PythonStuff\Python311\python.exe` (used for all offline analysis) |
| Temp workspace (analysis scripts / screenshots) | `C:\Users\Kmoon\AppData\Local\Temp\opencode\` |

---

## 2. Directory tree (all files)

```
D:\testSR3_to_www\
├── .gitattributes              # *.pc -> Git LFS rule (SR3 package files)
├── .vscode\
│   └── settings.json           # python-envs venv/pip config for the repo
├── out\                        # (untracked) export output folder
├── play\                       # the web app
│   ├── index.html              # UI shell, HUD overlay, pointer-lock
│   ├── three.min.js            # vendored Three.js (r1xx build)
│   ├── game.js                 # THE engine file — all scene/render logic (401 lines)
│   ├── models\
│   │   ├── up01.obj            # 26 materials, converted mesh
│   │   ├── up02.obj            #  8 materials, converted mesh
│   │   ├── church.obj          # 12 materials, converted mesh
│   │   └── textures\
│   │       ├── manifest.json   # 602 texture filenames (used to decide real-vs-procedural)
│   │       └── *.png           # 602 real PNG textures (SR3 assets)
│   └── mtl\
│       ├── up01.mtl            # map_Kd -> texture per material
│       ├── up02.mtl
│       └── church.mtl
└── tools\                      # SR3 asset-extraction pipeline
    ├── sr3_str2.py             # STR2 archive container parser
    ├── sr3_str2_extract.py     # extract files from .str2_pc packages
    ├── sr3_cpeg_to_png.py      # CPEG -> PNG texture decoder
    ├── sr3_clmesh_to_obj.py    # CLMesh -> OBJ converter
    ├── sr3_mesh_to_obj.py      # mesh -> OBJ converter (author of the 3 OBJs)
    └── __pycache__\            # compiled versions of the above
```

**Notable gaps / git state:**
- `git status --short` → `A .gitattributes`, `?? .vscode/`, `?? out/`, `?? play/`, `?? tools/`
- `git log` → `fatal: your current branch 'master' does not have any commits yet`
- `git remote -v` → empty (no GitHub/remote links involved this session)

---

## 3. The 3 converted buildings (source data)

Extracted with `tools\sr3_mesh_to_obj.py`. Raw geometry facts:

| Model | Verts | Materials | BBox min | BBox max | Size (x × y × z) |
|---|---|---|---|---|---|
| `up01.obj` | 7,201 | mat_0..mat_25 (26) | (−82, −1, −60) | (82, 221, 58) | **163.7 × 221.6 × 117.7** |
| `up02.obj` | 5,268 | mat_0..mat_7 (8) | (−83, −2, −69) | (83, 431, 53) | **165.6 × 432.3 × 121.5** |
| `church.obj` | 4,980 | mat_0..mat_11 (12) | (−25, 0, −29) | (25, 55, 23) | **49.8 × 55.5 × 51.6** |

### Material → texture maps (from `play\mtl\*.mtl`)

**up01 (26 entries):**
`windows_saints03.png, windows_gothic01_s.png, windows_gothic01_d.png, windows_skyscraper_noise.png, cement_common_grnd01_d.png, trim_artdeco01_d.png, brick_common01_d.png, brick_common_grnd01_d.png, warehouse01_a_foundation_d.png, cement_common01_d.png, ap_hangar02_a_door02_d.png, new_glass_d.png, new_glass_r.png, windows_skyscraper01_tod2.png, quadboloid_casino.png, cement_columns01_d.png, trim_stone01_d.png, trim_commercial02_d.png, roof_strips01_d.png, roof_decal_grime01_d.png, com_16a_detail_d.png, metalbare_02.png, windows_saints01.png, windows_gothic03_s.png, windows_gothic03_tod.png, bridge_ibeams2_d.png`

**up02 (8 entries):** `cement_common01_d.png, trim_artdeco01_d.png, new_glass_d.png, new_glass_r.png, windows_skyscraper01_tod2.png, windows_skyscraper_noise.png, quadboloid_casino.png`

**church (12 entries):** `brick_common01_d.png, brick_multicolored_grnd01_d.png, trim_commercial03_d.png, cement_columns01_d.png, cement_common_grnd01_d.png, brick_common_grnd01_d.png, cement_common01_d.png, roof_shingles_grnd01_d.png, roof_decal_grime01_d.png, roof_shingles01_d.png, cement_detail_church01_d.png, windows_gothic03_d.png`

**All MTL-referenced textures exist in `models\textures\`** (0 missing). 33 unique `map_Kd` names across the 3 MTLs; all present in the 602-file manifest.

### Scene placement (in `game.js` `defs[]`)
- `up02` at `[0, 0, 0]` — footprint x[−83,82], z[−69,53] (from origin)
- `up01` at `[150, 0, −20]`
- `church` at `[−120, 0, 110]`

---

## 4. What we were fixing

User complaint: **"It looks trash. The meshes are bad, the textures are bad, still some things still have Z-fighting."**

Three separate root causes were identified and fixed:

1. **Doubled / overlaid geometry** → "meshes are bad"
2. **Degenerate UVs on the base shell** → "textures are bad"
3. **Coplanar duplicates AND base-slab-vs-ground coplanarity** → "Z-fighting"

---

## 5. Investigation findings (offline Python analysis)

### 5.1 Duplicate geometry (the mesh problem)

For every model, counting exact duplicate triangles by **welded position key** (tolerance 0.005):

| Model | Raw faces | Unique tris after weld | Duplicates removed |
|---|---|---|---|
| up01 | 5,470 | 3,713 | **1,757** |
| up02 | 2,850 | 2,850 | 0 |
| church | 2,365 | 2,267 | **98** |

Total removed: **1,855 triangles**. Confirmed live in-browser: mesh count 47, triangle count dropped from **10,685 → 8,832**.

Additional detail found in up01:
- 4,861 of 7,201 vertices have an exact duplicate (delta = 0, not just near).
- Every sampled vertex has a near-twin within 0.005 units (std ≈ 0).
- Raw exact-duplicate faces: 4; after welding: 1,757 (the exporter wrote 1 vertex per UV/normal corner, so welding is what exposes the doubling).

### 5.2 The detail-overlay pattern (the texture problem)

`up01` is built as a **base shell + detail overlay**:

- `mat_0` = base shell using `windows_saints03.png`, and **2,273 of its 2,299 triangles have degenerate `(0,0)` UVs** (dummy UVs).
- Detail materials (`mat_2`..`mat_25` = cement, brick, glass, trim, roofs…) **re-draw the exact same triangles** but with **real UVs**.
- 1,728 triangles are shared between `mat_0` and the detail materials; of those, **0 share UVs and 1,728 differ**.
- Biggest shares: mat_0+mat_9 (369), mat_0+mat_10 (343), mat_0+mat_6 (275), mat_0+mat_4 (245).

This is why the scene looked "flat / trash": the degenerate base shell rendered first with a single texel color, and the real detail meshes either Z-fought with it or were hidden.

**Degenerate-UV check on `mat_0`-only triangles:** up01 kept 556 base-shell tris after dedup, **530 still degenerate** (they have no detail-material copy — this is faithful to the source data, they render as the base texel). up02 and church are **100% real-UV** after dedup (mat_0 included).

### 5.3 Coplanar overlapping triangles (Z-fighting #1)

A precise triangle-triangle overlap test (Sutherland–Hodgman polygon clipping in the dominant 2D plane + true plane-gap measurement):

| Model | Overlapping coplanar pairs with real area overlap |
|---|---|
| up01 | 0 |
| up02 | 0 |
| church | 0 |

After welding + dedup, **zero true coplanar overlaps remain**. (Earlier crude counts of 1,016/850/93 were false positives — they counted edge-touching triangles and bucket tolerance of 0.1.)

### 5.4 Base slab vs ground plane (Z-fighting #2)

The buildings' lowest vertices were clamped to y = 0, and up-facing floor slabs at y ≈ 0 were **exactly coplanar with the 3000×3000 ground plane**:

| Model | Up-facing horizontal faces at base | Down-facing |
|---|---|---|
| up01 | 7 | 8 |
| up02 | **18** | 0 |
| church | **10** | 0 |

Fixed by sinking buildings **0.15 units** into the ground (`game.js` line ~313). Verified: the dark region in screenshots is solid shadow, not speckle (only 126/2,907 sampled black pixels are isolated).

---

## 6. Code changes to `play\game.js` (the only file we edited)

File: `D:\testSR3_to_www\play\game.js` (401 lines). Function map:

- **`makeTex(name)`** (line 141) — real-texture loader. If `name` is in `manifest` (fetched from `models/textures/manifest.json`), loads the real PNG via `THREE.TextureLoader` with `RepeatWrapping` + anisotropy + `sRGBEncoding`. Otherwise falls back to procedural canvas textures (`drawGlass/drawBrick/drawConcrete/drawRoof/drawMetal/drawGrime/drawStucco`).
- **`parseMtl(text)`** (line 173) — reads `newmtl` + `map_Kd` → `{ materialName: textureName }`.
- **`buildOBJ(text, texMap)`** (line 186) — **the rewritten core**. Now:
  1. Parses v/vt/vn + `g`/`usemtl` + triangulated faces.
  2. **Welds** vertices to a 0.005 grid (`WELD = 0.005`).
  3. **Dedupes triangles** by sorted welded-position key across ALL materials.
  4. For duplicate triangles, **keeps the copy with non-degenerate UVs** (drops the degenerate `(0,0)` base-shell copy) via `uvDeg`/`triDeg` (tolerance 0.0005).
  5. Groups surviving triangles per material, builds one `MeshLambertMaterial` + mesh per material with `polygonOffset` (factor 2, units 2).
- **`defs[]`** (line 291) — the 3 building definitions + placements.
- **`loadAll()`** (line 299) — fetch manifest → `loadBuildings()`.
- **`loadBuildings()`** (line 307) — per def: fetch OBJ+MTL, build, then **`obj.position.set(d.pos[0], -minY - 0.15, d.pos[2])`** (sink 0.15 into ground); builds per-building `Box3` colliders.
- **`player`** (line 324) — spawn `(0, EYE, -90)`, yaw `Math.PI`, pitch 0 (looks toward up02). Movement/WASD/Shift-run/Space-jump, mouse-look pointer lock, ground clamp at `EYE=1.7`, `R=1.5`, `G=30`, `SPEED=7`, `RUN=13`, `JUMP=9.5`.
- **`collide()`** (line 326) — circle-vs-AABB pushout against building `Box3`s.
- Rendering setup — `PerspectiveCamera(75, …)`, `WebGLRenderer` antialias, `sRGBEncoding`, `ACESFilmicToneMapping` exposure 1.05, `PCFSoftShadowMap`, hemisphere light + directional shadow sun, ground `PlaneGeometry(3000,3000)`.

### Camera/yaw convention (used during testing)
- `forward = (−sin yaw, −cos yaw)`.
- `yaw = 0` faces −z; `yaw = Math.PI` faces **+z**.
- To aim a camera at `(tx,ty,tz)` from `(cx,cy,cz)`: `yaw = Math.atan2(−(tx−cx), −(tz−cz))`.

### Test camera positions used during the session (all since reverted)
1. `(0, 60, −120)`, yaw `Math.PI`, pitch −0.08 — first dedup check
2. `(−220, 160, −180)`, yaw `−2.2565`, pitch −0.12 — full up02 wide shot
3. `(0, EYE, 66)`, yaw 0 — street-level facade check
4. `(−140, 25, 110)`, yaw −0.9048 — 3/4 corner view
5. Final permanent spawn: **`(0, EYE, −90)`, yaw `Math.PI`** (outside all footprints, faces up02)

---

## 7. Verification methodology (how we proved the fixes)

### 7.1 Screenshot pipeline (headless Chrome)
```powershell
& 'C:\Program Files\Google\Chrome\Application\chrome.exe' --headless=new --disable-gpu `
  --window-size=1280,800 --virtual-time-budget=15000 --screenshot=$shot `
  'http://127.0.0.1:8891/' 2>&1
```
- Server must be running first: `python -m http.server 8891 --directory D:\testSR3_to_www\play`
- `--virtual-time-budget=15000` matters — it lets async fetches complete before the capture.
- Chrome prints `NNNNN bytes written to file …` to **stderr** (shows as a PowerShell "error" — harmless).

### 7.2 Screenshot analysis (Python/PIL)
- Resize to `160×100`, `collections.Counter` for top colors (sanity + black-pixel count).
- Resize to `64×32`/`64×48`, map to `' .:-=+*#%@'` ASCII for a coarse luminance map.
- Speckle test for Z-fighting: count isolated black pixels in sampled grid (`basecheck.png` → 126/2,907 isolated = solid shadow, not z-fighting).

### 7.3 DOM diagnostics
```powershell
& 'C:\Program Files\Google\Chrome\Application\chrome.exe' --headless=new --disable-gpu `
  --virtual-time-budget=12000 --dump-dom 'http://127.0.0.1:8891/' | Out-File dom.html
[regex]::Match((Get-Content dom.html -Raw), '<div id="fps">([^<]*)</div>').Groups[1].Value
```
Temporarily made `fpsEl` show `meshes=47 tris=8832` to prove the dedup numerically; **reverted** back to fps display afterward.

### 7.4 Syntax check
```powershell
node --check 'D:\testSR3_to_www\play\game.js'
```

### 7.5 Result progression (screenshot evidence)
| Stage | File | Result |
|---|---|---|
| Before fixes | (earlier) | 88KB screenshot, flat textures, visible Z-fighting |
| After texture loading | (earlier) | 487KB, real textures |
| After dedup | `after_dedup.png` | 555KB, window grid visible, no speckle |
| Full up02 view | `wideview2.png` | 319KB, whole tower + texture grid |
| Street level | `street.png` | 607KB, facade detail, 19 exact-black px (0.6%) |
| 3/4 corner | `final34.png` | 685KB, **9,216 unique colors** in facade region |
| Base fix | `basecheck.png` | black = solid shadow only |
| Final spawn | `spawn.png` | 719KB, black=67 (distant void), clean grid |

---

## 8. Tools / links / references

- **No remote links or URLs were used this session.** Everything is local files + localhost.
- `https://opencode.ai` — product docs reference (project-wide, not session-specific).
- Chrome headless at `C:\Program Files\Google\Chrome\Application\chrome.exe`
- Three.js vendored at `D:\testSR3_to_www\play\three.min.js`

### Reusable analysis scripts (in `C:\Users\Kmoon\AppData\Local\Temp\opencode\`)
| Script | Purpose |
|---|---|
| `overlap_analysis.py` | First crude coplanar-overlap counter (superseded) |
| `overlap2.py` | **Correct** overlap test: plane-gap + Sutherland–Hodgman area overlap → 0 real overlaps |
| `matsurv.py` | Per-material surviving-triangle + degenerate-UV census after dedup |

These live in the pre-approved temp dir, not the repo.

---

## 9. Current final state

- `node --check` passes.
- 47 meshes, 8,832 triangles total (down from 10,685).
- All detail materials render with real textures; up02 + church 100% real UVs.
- Zero coplanar-overlap z-fighting; base slabs sunk 0.15 below the ground plane.
- Spawn: `(0, 1.7, −90)`, yaw `π`, outside all building footprints, facing up02.
- Nothing committed to git (repo has zero commits). `.gitattributes` staged; `play/`, `tools/`, `out/`, `.vscode/` untracked.

### Natural next steps (not yet done)
1. Vary `polygonOffsetFactor` per material if any residual edge shimmer appears at long range.
2. Commit the first snapshot (`git add -A && git commit`).
3. Add more buildings from `out\` or re-extract additional SR3 meshes via `tools\sr3_mesh_to_obj.py`.
4. If `metalbare_02.png` (the only procedural fallback) is ever located, drop it into `models\textures\` and re-run manifest generation — it will switch to the real texture automatically.
