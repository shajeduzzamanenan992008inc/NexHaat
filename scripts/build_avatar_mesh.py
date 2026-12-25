#!/usr/bin/env python3
"""Generate src/data/holoAvatarMesh.ts from app/ai/core/face_model.obj.

Pure Python stdlib (no numpy / PyQt6 required). Reproduces the exact geometry,
normalization, vertex normals, rig weights, landmark rings, lip arcs, and bust
from app/ai/core/avatar_mesh.py so the web HoloAvatar renders the exact same
anatomical head and shoulders as the Python core avatar.
"""
from __future__ import annotations

import collections
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OBJ_PATH = ROOT / "app" / "ai" / "core" / "face_model.obj"
OUT_PATH = ROOT / "src" / "data" / "holoAvatarMesh.ts"

# Exact constants from app/ai/core/avatar_mesh.py
SKULL_C = (0.0, 2.0, -1.0)
SKULL_R = (8.4, 12.4, 8.2)
SKULL_POLE = (0.0, 0.42, -1.0)
SKULL_RINGS = 6
SKULL_BLEND = 1.7
SKULL_BULGE = 1.04

NECK_RINGS = 9
NECK_SEGS = 14
NECK_Z = -1.6

LANDMARKS: dict[str, list[int]] = {
    "eye_l": [33, 7, 163, 144, 145, 153, 154, 155, 133, 173, 157, 158, 159, 160, 161, 246],
    "eye_r": [263, 249, 390, 373, 374, 380, 381, 382, 362, 398, 384, 385, 386, 387, 388, 466],
    "brow_l": [70, 63, 105, 66, 107],
    "brow_r": [300, 293, 334, 296, 336],
    "lips_out": [61, 146, 91, 181, 84, 17, 314, 405, 321, 375, 291, 409, 270, 269, 267, 0, 37, 39, 40, 185],
    "lips_in": [78, 95, 88, 178, 87, 14, 317, 402, 318, 324, 308, 415, 310, 311, 312, 13, 82, 81, 80, 191],
}

JAW_PIVOT = (0.0, 0.06, -0.34)
JAW_MAX = 0.115
BROW_LIFT = 0.14


def v_add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def v_sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def v_scale(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def v_dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def v_cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def v_norm(a):
    return math.sqrt(v_dot(a, a))


def v_unit(a):
    ln = max(v_norm(a), 1e-9)
    return (a[0] / ln, a[1] / ln, a[2] / ln)


def mean_pt(pts):
    n = len(pts)
    return (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)


def load_obj(path: Path):
    verts, faces = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("v "):
            p = line.split()
            verts.append((float(p[1]), float(p[2]), float(p[3])))
        elif line.startswith("f "):
            p = line.split()
            faces.append((int(p[1].split("/")[0]) - 1, int(p[2].split("/")[0]) - 1, int(p[3].split("/")[0]) - 1))
    return verts, faces


def check_landmarks(verts):
    for left, right in (("eye_l", "eye_r"), ("brow_l", "brow_r")):
        cl = mean_pt([verts[i] for i in LANDMARKS[left]])
        cr = mean_pt([verts[i] for i in LANDMARKS[right]])
        assert cl[0] < 0 < cr[0], f"{left}/{right} not on opposite sides"
        assert abs(cl[1] - cr[1]) < 0.5, f"{left}/{right} at different heights"
    eye_y = mean_pt([verts[i] for i in LANDMARKS["eye_l"]])[1]
    brow_y = mean_pt([verts[i] for i in LANDMARKS["brow_l"]])[1]
    lips = mean_pt([verts[i] for i in LANDMARKS["lips_out"]])
    assert brow_y > eye_y, "brow not above eye"
    assert lips[1] < eye_y, "lips not below eyes"
    assert abs(lips[0]) < 0.5, "lips not centered"


def boundary_loop(faces):
    seen = collections.Counter()
    for a, b, c in faces:
        for e in ((a, b), (b, c), (c, a)):
            seen[(min(e), max(e))] += 1
    border = [e for e, n in seen.items() if n == 1]
    adj = collections.defaultdict(list)
    for a, b in border:
        adj[a].append(b)
        adj[b].append(a)
    start = border[0][0]
    loop, prev, cur = [start], None, start
    while True:
        nxt = [v for v in adj[cur] if v != prev]
        if not nxt or nxt[0] == start:
            break
        prev, cur = cur, nxt[0]
        loop.append(cur)
    return loop


def slerp(a, b, t: float):
    dot = max(-1.0, min(1.0, v_dot(a, b)))
    om = math.acos(dot)
    so = math.sin(om)
    if so < 1e-6:
        out = (a[0] * (1.0 - t) + b[0] * t, a[1] * (1.0 - t) + b[1] * t, a[2] * (1.0 - t) + b[2] * t)
    else:
        ka = math.sin((1.0 - t) * om) / so
        kb = math.sin(t * om) / so
        out = (ka * a[0] + kb * b[0], ka * a[1] + kb * b[1], ka * a[2] + kb * b[2])
    return v_unit(out)


def unwrap_diff_sum(angles):
    total = 0.0
    for i in range(len(angles) - 1):
        d = angles[i + 1] - angles[i]
        while d > math.pi:
            d -= 2.0 * math.pi
        while d < -math.pi:
            d += 2.0 * math.pi
        total += d
    return total


def add_cranium(verts, faces):
    loop = boundary_loop(faces)
    cx = sum(verts[i][0] for i in loop) / len(loop)
    cy = sum(verts[i][1] for i in loop) / len(loop)
    ang = [math.atan2(verts[i][1] - cy, verts[i][0] - cx) for i in loop]
    if unwrap_diff_sum(ang) < 0:
        loop = list(reversed(loop))

    n = len(loop)
    pole = v_unit(SKULL_POLE)
    chin_y = min(v[1] for v in verts)

    rim_r = []
    rim_d = []
    for i in loop:
        diff = v_sub(verts[i], SKULL_C)
        r = v_norm(diff)
        rim_r.append(r)
        rim_d.append(v_scale(diff, 1.0 / max(r, 1e-9)))

    def ell_r(d):
        s = (d[0] / SKULL_R[0]) ** 2 + (d[1] / SKULL_R[1]) ** 2 + (d[2] / SKULL_R[2]) ** 2
        return 1.0 / math.sqrt(s)

    out_v = list(verts)
    out_f = list(faces)
    prev_idx = loop
    ts = [k / SKULL_RINGS for k in range(1, SKULL_RINGS + 1)]
    pole_pt = v_add(SKULL_C, v_scale(pole, ell_r(pole)))

    for t in ts:
        ring = []
        for i in range(n):
            if t == ts[-1]:
                ring.append(pole_pt)
            else:
                d = slerp(pole, rim_d[i], 1.0 - t)
                w = (1.0 - t) ** SKULL_BLEND
                r = ell_r(d) * (1.0 + (SKULL_BULGE - 1.0) * (math.sin(math.pi * t) ** 0.8))
                pt = v_add(SKULL_C, v_scale(d, w * rim_r[i] + (1.0 - w) * r))
                if pt[1] < chin_y:
                    pt = (pt[0] * 0.55, chin_y, NECK_Z + (pt[2] - NECK_Z) * 0.55)
                ring.append(pt)
        base = len(out_v)
        out_v.extend(ring)
        idx = list(range(base, base + n))
        for i in range(n):
            a0, b0 = prev_idx[i], prev_idx[(i + 1) % n]
            a1, b1 = idx[i], idx[(i + 1) % n]
            out_f.append((a0, a1, b1))
            out_f.append((a0, b1, b0))
        prev_idx = idx
    return out_v, out_f


def add_neck(verts, faces):
    base = len(verts)
    out_v = list(verts)
    out_f = list(faces)
    fade = [1.0] * base

    for i in range(NECK_RINGS):
        y = -5.5 + (-13.0 - (-5.5)) * (i / (NECK_RINGS - 1))
        d = (y + 5.5) / -7.5
        rx = 4.6 * (1.0 + 0.52 * (d ** 1.9))
        rz = 4.1 * (1.0 + 0.38 * (d ** 1.9))
        fd = 1.0 - 0.72 * (max(0.0, min(1.0, d)) ** 1.5)
        for j in range(NECK_SEGS):
            ph = 2.0 * math.pi * j / NECK_SEGS
            out_v.append((rx * math.cos(ph), y, NECK_Z + rz * math.sin(ph)))
            fade.append(fd)

    for i in range(NECK_RINGS - 1):
        for j in range(NECK_SEGS):
            a = base + i * NECK_SEGS + j
            b = base + i * NECK_SEGS + ((j + 1) % NECK_SEGS)
            c = base + (i + 1) * NECK_SEGS + ((j + 1) % NECK_SEGS)
            e = base + (i + 1) * NECK_SEGS + j
            out_f.append((a, b, c))
            out_f.append((a, c, e))
    return out_v, out_f, fade


def vertex_normals(verts, faces, outward):
    n = [[0.0, 0.0, 0.0] for _ in verts]
    for a, b, c in faces:
        va, vb, vc = verts[a], verts[b], verts[c]
        fn = v_cross(v_sub(vb, va), v_sub(vc, va))
        for k in (a, b, c):
            n[k][0] += fn[0]
            n[k][1] += fn[1]
            n[k][2] += fn[2]
    res = []
    for i, ni in enumerate(n):
        u = v_unit((ni[0], ni[1], ni[2]))
        if v_dot(u, outward[i]) < 0:
            u = (-u[0], -u[1], -u[2])
        res.append(u)
    return res


def build_bust():
    profile = [
        (-1.42, 0.34), (-1.56, 0.44), (-1.70, 0.56), (-1.84, 0.72),
        (-1.98, 0.94), (-2.14, 1.20), (-2.34, 1.44), (-2.58, 1.60),
        (-2.86, 1.70),
    ]
    segs = 22
    v = []
    for y, rad in profile:
        for s in range(segs):
            th = 2.0 * math.pi * s / segs
            v.append((rad * math.cos(th) * 1.10, y, rad * math.sin(th) * 0.72))
    f = []
    for r in range(len(profile) - 1):
        for s in range(segs):
            a = r * segs + s
            b = r * segs + ((s + 1) % segs)
            c = (r + 1) * segs + s
            d = (r + 1) * segs + ((s + 1) % segs)
            f.append((a, b, d))
            f.append((a, d, c))
    my = sum(p[1] for p in v) / len(v)
    outward = [(p[0], p[1] - my, p[2]) for p in v]
    n = vertex_normals(v, f, outward)
    return v, n, f


def round_flat(pts, decimals=4):
    out = []
    for p in pts:
        out.extend([round(p[0], decimals), round(p[1], decimals), round(p[2], decimals)])
    return out


def round_list(vals, decimals=4):
    return [round(x, decimals) for x in vals]


def flat_ints(tris):
    out = []
    for a, b, c in tris:
        out.extend([a, b, c])
    return out


def main():
    verts, faces = load_obj(OBJ_PATH)
    check_landmarks(verts)
    n_face = len(verts)

    verts, faces = add_cranium(verts, faces)
    n_head_core = len(verts)
    verts, faces, fade = add_neck(verts, faces)

    head_y = [verts[i][1] for i in range(n_head_core)]
    crown, chin = max(head_y), min(head_y)
    scale = 2.0 / (crown - chin)
    cy_mid = (crown + chin) * 0.5
    verts = [(v[0] * scale, (v[1] - cy_mid) * scale, v[2] * scale) for v in verts]

    mean_head_y = sum(verts[i][1] for i in range(n_head_core)) / n_head_core
    outward = []
    for i, p in enumerate(verts):
        if i < n_head_core:
            outward.append((p[0], p[1] - mean_head_y, p[2]))
        else:
            outward.append((p[0], 0.0, p[2] - NECK_Z * scale))
    normals = vertex_normals(verts, faces, outward)

    mouth_y = sum(verts[i][1] for i in LANDMARKS["lips_out"]) / len(LANDMARKS["lips_out"])
    chin_y = min(verts[i][1] for i in range(n_head_core))
    jaw = []
    for i, p in enumerate(verts):
        if i >= n_head_core:
            jaw.append(0.0)
        else:
            t = max(0.0, min(1.0, (mouth_y - p[1]) / (mouth_y - chin_y))) ** 0.8
            t *= max(0.0, min(1.0, 0.30 + 0.85 * (p[2] / 0.55)))
            jaw.append(t)
    for idx in LANDMARKS["lips_in"][:10]:
        jaw[idx] = 1.0
    for idx in LANDMARKS["lips_out"][:10]:
        jaw[idx] = 0.95

    brow_all = LANDMARKS["brow_l"] + LANDMARKS["brow_r"]
    brow_y = sum(verts[i][1] for i in brow_all) / len(brow_all)
    brow = []
    for i, p in enumerate(verts):
        if i >= n_head_core:
            brow.append(0.0)
        else:
            w = math.exp(-((p[1] - brow_y) / 0.115) ** 2)
            w *= max(0.0, min(1.0, p[2] / 0.35))
            w *= math.exp(-((p[0] / 0.42) ** 2))
            brow.append(w)

    lip_c = mean_pt([verts[i] for i in LANDMARKS["lips_out"]])
    lips = []
    for i, p in enumerate(verts):
        if i >= n_head_core:
            lips.append(0.0)
        else:
            w = math.exp(-((p[1] - lip_c[1]) / 0.155) ** 2)
            w *= math.exp(-((p[0] / 0.30) ** 2))
            w *= max(0.0, min(1.0, p[2] / 0.40))
            lips.append(w)

    # Split inner lip ring into left->right upper & lower arcs
    up_idx = sorted([i for i in LANDMARKS["lips_in"] if verts[i][1] >= lip_c[1]], key=lambda i: verts[i][0])
    lo_idx = sorted([i for i in LANDMARKS["lips_in"] if verts[i][1] < lip_c[1]], key=lambda i: verts[i][0])
    eye_l = LANDMARKS["eye_l"]
    eye_r = LANDMARKS["eye_r"]
    eye_lc = mean_pt([verts[i] for i in eye_l])
    eye_rc = mean_pt([verts[i] for i in eye_r])
    eye_ln = mean_pt([normals[i] for i in eye_l])
    eye_rn = mean_pt([normals[i] for i in eye_r])
    lamp = (0.0, -1.62, 0.42)

    n_base = len(verts)
    ref_v = [verts[i] for i in up_idx] + [verts[i] for i in lo_idx] + [eye_lc, eye_rc, lamp]
    ref_n = [normals[i] for i in up_idx] + [normals[i] for i in lo_idx] + [eye_ln, eye_rn, (0.0, 0.0, 1.0)]
    all_v = verts + ref_v
    all_n = normals + ref_n
    ao = [0.75 + 0.25 * f for f in fade] + [1.0] * len(ref_v)
    jaw_pad = jaw + [0.0] * len(ref_v)
    brow_pad = brow + [0.0] * len(ref_v)
    lips_pad = lips + [0.0] * len(ref_v)

    # Subsampled wireframe edges (same _WIRE_STRIDE=3 feel)
    seen_edges = set()
    for a, b, c in faces:
        for e in ((a, b), (b, c), (c, a)):
            seen_edges.add((min(e), max(e)))
    sorted_edges = sorted(seen_edges)[::3]
    wire_edges = []
    for a, b in sorted_edges:
        wire_edges.extend([a, b])

    bust_v, bust_n, bust_f = build_bust()

    payload = {
        "nFace": n_face,
        "nBase": n_base,
        "nHead": len(all_v),
        "nUp": len(up_idx),
        "nLo": len(lo_idx),
        "upIdx": up_idx,
        "loIdx": lo_idx,
        "eyeLIdx": eye_l,
        "eyeRIdx": eye_r,
        "eyeLc": [round(x, 4) for x in eye_lc],
        "eyeRc": [round(x, 4) for x in eye_rc],
        "lipCentre": [round(x, 4) for x in lip_c],
        "jawPivot": list(JAW_PIVOT),
        "jawMax": JAW_MAX,
        "browLift": BROW_LIFT,
        "v0": round_flat(all_v, 4),
        "n0": round_flat(all_n, 4),
        "ao": round_list(ao, 4),
        "jaw": round_list(jaw_pad, 4),
        "brow": round_list(brow_pad, 4),
        "lips": round_list(lips_pad, 4),
        "faces": flat_ints(faces),
        "wireEdges": wire_edges,
        "bustV": round_flat(bust_v, 4),
        "bustN": round_flat(bust_n, 4),
        "bustFaces": flat_ints(bust_f),
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    ts = (
        "// Auto-generated by scripts/build_avatar_mesh.py from app/ai/core/face_model.obj\n"
        "// and app/ai/core/avatar_mesh.py — MediaPipe canonical 468-vertex human face,\n"
        "// swept cranium, neck stub, bust shoulders, landmark rings & rig weights.\n\n"
        "export interface HoloAvatarMeshData {\n"
        "  nFace: number;\n"
        "  nBase: number;\n"
        "  nHead: number;\n"
        "  nUp: number;\n"
        "  nLo: number;\n"
        "  upIdx: number[];\n"
        "  loIdx: number[];\n"
        "  eyeLIdx: number[];\n"
        "  eyeRIdx: number[];\n"
        "  eyeLc: [number, number, number];\n"
        "  eyeRc: [number, number, number];\n"
        "  lipCentre: [number, number, number];\n"
        "  jawPivot: [number, number, number];\n"
        "  jawMax: number;\n"
        "  browLift: number;\n"
        "  v0: number[];\n"
        "  n0: number[];\n"
        "  ao: number[];\n"
        "  jaw: number[];\n"
        "  brow: number[];\n"
        "  lips: number[];\n"
        "  faces: number[];\n"
        "  wireEdges: number[];\n"
        "  bustV: number[];\n"
        "  bustN: number[];\n"
        "  bustFaces: number[];\n"
        "}\n\n"
        f"export const HOLO_AVATAR_MESH: HoloAvatarMeshData = {json.dumps(payload, separators=(',', ':'))};\n"
    )
    OUT_PATH.write_text(ts, encoding="utf-8")
    print(
        f"Generated {OUT_PATH.relative_to(ROOT)} ({OUT_PATH.stat().st_size:,} bytes): "
        f"face={n_face} base={n_base} head={len(all_v)} head_tris={len(faces)} "
        f"bust_verts={len(bust_v)} bust_tris={len(bust_f)} up={len(up_idx)} lo={len(lo_idx)} "
        f"wire_edges={len(sorted_edges)}"
    )


if __name__ == "__main__":
    main()
