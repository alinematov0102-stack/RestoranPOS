"""Procedural demo media for ``seed_demo``.

Nothing here talks to the database: it only builds two kinds of demo files.

* ``dish_glb(name)`` — a small, valid glTF 2.0 binary (GLB) model of a dish with
  simple PBR materials. Written with the standard library only, so demo models
  work without Blender, Pillow or any external asset download.
* ``dish_png(name)`` — a 720×540 PNG food-card illustration (gradient scene,
  plate, food mound, garnish and steam), encoded with ``zlib``.

Both are deterministic, so re-running the seeding command produces identical
files.
"""
from __future__ import annotations

import json
import math
import random
import struct
import zlib

# ---------------------------------------------------------------------------
# tiny glTF/GLB writer
# ---------------------------------------------------------------------------


def _glb(document: dict, blob: bytes) -> bytes:
    """Wrap a glTF JSON document and its binary buffer in a GLB container."""
    json_bytes = json.dumps(document, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    total = 12 + 8 + len(json_bytes) + (8 + len(blob) if blob else 0)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(json_bytes), 0x4E4F534A) + json_bytes
    if blob:
        out += struct.pack("<II", len(blob), 0x004E4942) + blob
    return out


def _box(w: float, h: float, d: float):
    hx, hy, hz = w / 2, h / 2, d / 2
    positions, normals, indices = [], [], []
    faces = [
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
        ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
    ]
    for normal, corners in faces:
        base = len(positions)
        positions.extend(corners)
        normals.extend([normal] * 4)
        indices.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    return positions, normals, indices


def _cylinder(r_top: float, r_bottom: float, height: float, segments: int = 40):
    positions, normals, indices = [], [], []
    half = height / 2
    slope = (r_bottom - r_top) / height if height else 0.0
    # side wall
    for i in range(segments):
        a = 2 * math.pi * i / segments
        b = 2 * math.pi * (i + 1) / segments
        ca, sa = math.cos(a), math.sin(a)
        cb, sb = math.cos(b), math.sin(b)
        base = len(positions)
        positions += [
            (r_bottom * ca, -half, r_bottom * sa),
            (r_bottom * cb, -half, r_bottom * sb),
            (r_top * cb, half, r_top * sb),
            (r_top * ca, half, r_top * sa),
        ]
        na = (ca, slope, sa)
        nb = (cb, slope, sb)
        normals += [na, nb, nb, na]
        indices += [base, base + 2, base + 1, base, base + 3, base + 2]

    def cap(radius: float, y: float, normal: tuple[float, float, float], flip: bool):
        center = len(positions)
        positions.append((0.0, y, 0.0))
        normals.append(normal)
        for i in range(segments):
            a = 2 * math.pi * i / segments
            positions.append((radius * math.cos(a), y, radius * math.sin(a)))
            normals.append(normal)
        for i in range(segments):
            nxt = center + 1 + (i + 1) % segments
            cur = center + 1 + i
            indices.extend([center, nxt, cur] if flip else [center, cur, nxt])

    cap(r_top, half, (0.0, 1.0, 0.0), True)
    cap(r_bottom, -half, (0.0, -1.0, 0.0), False)
    return positions, normals, indices


def _sphere(radius: float, segments: int = 28, rings: int = 14):
    positions, normals, indices = [], [], []
    for y in range(rings + 1):
        phi = math.pi * y / rings
        for x in range(segments + 1):
            theta = 2 * math.pi * x / segments
            nx = math.sin(phi) * math.cos(theta)
            ny = math.cos(phi)
            nz = math.sin(phi) * math.sin(theta)
            positions.append((radius * nx, radius * ny, radius * nz))
            normals.append((nx, ny, nz))
    for y in range(rings):
        for x in range(segments):
            a = y * (segments + 1) + x
            b = a + segments + 1
            indices.extend([a, a + 1, b, a + 1, b + 1, b])
    return positions, normals, indices


def _torus(major: float, minor: float, segments: int = 36, rings: int = 12):
    positions, normals, indices = [], [], []
    for i in range(segments + 1):
        u = 2 * math.pi * i / segments
        cu, su = math.cos(u), math.sin(u)
        for j in range(rings + 1):
            v = 2 * math.pi * j / rings
            cv, sv = math.cos(v), math.sin(v)
            positions.append(
                ((major + minor * cv) * cu, minor * sv, (major + minor * cv) * su)
            )
            normals.append((cv * cu, sv, cv * su))
    for i in range(segments):
        for j in range(rings):
            a = i * (rings + 1) + j
            b = a + rings + 1
            indices.extend([a, a + 1, b, a + 1, b + 1, b])
    return positions, normals, indices


def _quat(rx: float = 0.0, ry: float = 0.0, rz: float = 0.0):
    """Euler XYZ (radians) → quaternion [x, y, z, w]."""
    cx, sx = math.cos(rx / 2), math.sin(rx / 2)
    cy, sy = math.cos(ry / 2), math.sin(ry / 2)
    cz, sz = math.cos(rz / 2), math.sin(rz / 2)
    return [
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
        cx * cy * cz + sx * sy * sz,
    ]


def _build_glb(parts: list[dict], materials: dict[str, dict]) -> bytes:
    positions_all: list[tuple] = []
    normals_all: list[tuple] = []
    part_indices: list[list[int]] = []
    accessors: list[dict] = []
    views: list[dict] = []
    nodes: list[dict] = []
    meshes: list[dict] = []
    blob = bytearray()

    material_index = {name: idx for idx, name in enumerate(materials.keys())}

    for part in parts:
        pos, nor, idx = part["geometry"]
        base = len(positions_all)
        positions_all += [(p[0], p[1], p[2]) for p in pos]
        normals_all += [(n[0], n[1], n[2]) for n in nor]
        part_indices.append([base + i for i in idx])

    while len(blob) % 4:
        blob.append(0)
    pos_offset = len(blob)
    pos_flat = [c for p in positions_all for c in p]
    blob += struct.pack("<" + "f" * len(pos_flat), *pos_flat)
    views.append({"buffer": 0, "byteOffset": pos_offset, "byteLength": len(pos_flat) * 4, "target": 34962})
    accessors.append(
        {
            "bufferView": len(views) - 1,
            "componentType": 5126,
            "count": len(positions_all),
            "type": "VEC3",
            "min": [min(p[i] for p in positions_all) for i in range(3)],
            "max": [max(p[i] for p in positions_all) for i in range(3)],
        }
    )
    pos_accessor = len(accessors) - 1

    while len(blob) % 4:
        blob.append(0)
    nor_offset = len(blob)
    nor_flat = [c for n in normals_all for c in n]
    blob += struct.pack("<" + "f" * len(nor_flat), *nor_flat)
    views.append({"buffer": 0, "byteOffset": nor_offset, "byteLength": len(nor_flat) * 4, "target": 34962})
    accessors.append(
        {
            "bufferView": len(views) - 1,
            "componentType": 5126,
            "count": len(normals_all),
            "type": "VEC3",
        }
    )
    nor_accessor = len(accessors) - 1

    # One mesh per part, each with its own index accessor, all sharing the
    # position/normal buffers above.
    for part, indices in zip(parts, part_indices):
        while len(blob) % 4:
            blob.append(0)
        idx_offset = len(blob)
        blob += struct.pack("<" + "I" * len(indices), *indices)
        views.append(
            {"buffer": 0, "byteOffset": idx_offset, "byteLength": len(indices) * 4, "target": 34963}
        )
        accessors.append(
            {
                "bufferView": len(views) - 1,
                "componentType": 5125,
                "count": len(indices),
                "type": "SCALAR",
            }
        )
        idx_accessor = len(accessors) - 1
        node = {"mesh": len(meshes), "name": part.get("name", "part")}
        mesh = {
            "primitives": [
                {
                    "attributes": {"POSITION": pos_accessor, "NORMAL": nor_accessor},
                    "indices": idx_accessor,
                    "material": material_index[part["material"]],
                    "mode": 4,
                }
            ]
        }
        if part.get("translation"):
            node["translation"] = list(part["translation"])
        if part.get("rotation"):
            node["rotation"] = list(part["rotation"])
        if part.get("scale"):
            node["scale"] = list(part["scale"])
        meshes.append(mesh)
        nodes.append(node)

    document = {
        "asset": {"version": "2.0", "generator": "Restoran3D demo media"},
        "scene": 0,
        "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": [
            {
                "name": name,
                "pbrMetallicRoughness": {
                    "baseColorFactor": spec["color"],
                    "metallicFactor": spec.get("metallic", 0.0),
                    "roughnessFactor": spec.get("roughness", 0.55),
                },
                "doubleSided": True,
            }
            for name, spec in materials.items()
        ],
        "accessors": accessors,
        "bufferViews": views,
        "buffers": [{"byteLength": len(blob)}],
    }
    return _glb(document, bytes(blob))


MATERIALS = {
    "ceramic": {"color": [0.95, 0.90, 0.81, 1.0], "roughness": 0.32},
    "ceramic_dark": {"color": [0.15, 0.18, 0.16, 1.0], "roughness": 0.3},
    "slate": {"color": [0.16, 0.20, 0.18, 1.0], "roughness": 0.42},
    "wood": {"color": [0.52, 0.32, 0.17, 1.0], "roughness": 0.7},
    "rice": {"color": [0.88, 0.70, 0.40, 1.0], "roughness": 0.75},
    "pilaf": {"color": [0.72, 0.42, 0.14, 1.0], "roughness": 0.78},
    "carrot": {"color": [0.93, 0.47, 0.10, 1.0], "roughness": 0.62},
    "meat": {"color": [0.44, 0.20, 0.10, 1.0], "roughness": 0.55},
    "green": {"color": [0.25, 0.52, 0.24, 1.0], "roughness": 0.6},
    "tomato": {"color": [0.83, 0.16, 0.10, 1.0], "roughness": 0.35},
    "onion": {"color": [0.97, 0.90, 0.86, 1.0], "roughness": 0.5},
    "broth": {"color": [0.52, 0.24, 0.10, 1.0], "roughness": 0.25},
    "noodle": {"color": [0.94, 0.76, 0.40, 1.0], "roughness": 0.6},
    "bread": {"color": [0.84, 0.60, 0.30, 1.0], "roughness": 0.8},
    "crust": {"color": [0.61, 0.35, 0.14, 1.0], "roughness": 0.85},
    "teapot": {"color": [0.05, 0.32, 0.24, 1.0], "roughness": 0.18, "metallic": 0.15},
    "tea": {"color": [0.55, 0.66, 0.24, 1.0], "roughness": 0.2},
    "cola": {"color": [0.22, 0.06, 0.02, 0.92], "roughness": 0.12},
    "ice": {"color": [0.78, 0.90, 0.93, 0.55], "roughness": 0.05},
    "glass": {"color": [0.80, 0.90, 0.93, 0.28], "roughness": 0.05},
    "honey": {"color": [0.88, 0.55, 0.08, 1.0], "roughness": 0.15},
    "gold": {"color": [0.86, 0.62, 0.20, 1.0], "roughness": 0.45},
    "pistachio": {"color": [0.55, 0.68, 0.24, 1.0], "roughness": 0.6},
    "white": {"color": [0.95, 0.94, 0.90, 1.0], "roughness": 0.5},
}


def _part(geometry, material, translation=(0, 0, 0), scale=None, rotation=None, name="part"):
    return {
        "geometry": geometry,
        "material": material,
        "translation": translation,
        "scale": scale,
        "rotation": rotation,
        "name": name,
    }


def _plate(radius: float = 0.19, color: str = "ceramic"):
    return [
        _part(_cylinder(radius, radius * 0.9, 0.018, 48), color, (0, 0.009, 0), name="plate"),
        _part(_torus(radius * 0.86, 0.0035, 52, 8), color, (0, 0.02, 0), name="rim"),
    ]


def _mound(radius: float, height: float, y: float, material: str, name="food"):
    return _part(_sphere(radius, 34, 18), material, (0, y, 0), scale=(1, height / radius, 1), name=name)


def _dish_parts(name: str) -> list[dict]:
    rnd = random.Random(name)
    if name == "Osh":
        parts = _plate(0.19)
        parts.append(_mound(0.135, 0.055, 0.062, "pilaf"))
        parts.append(_mound(0.10, 0.035, 0.095, "rice", "rice_top"))
        for i in range(7):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.02, 0.11)
            parts.append(
                _part(
                    _box(0.055, 0.008, 0.01),
                    "carrot",
                    (r * math.cos(a), 0.12 - r * 0.12, r * math.sin(a)),
                    rotation=_quat(0, a, 0),
                )
            )
        for i in range(4):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.03, 0.09)
            parts.append(
                _part(_box(0.03, 0.024, 0.028), "meat", (r * math.cos(a), 0.128, r * math.sin(a)), rotation=_quat(0, a, 0))
            )
        for i in range(5):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.04, 0.1)
            parts.append(_part(_sphere(0.009, 12, 8), "green", (r * math.cos(a), 0.142, r * math.sin(a))))
        return parts

    if name == "Lag'mon":
        parts = [
            _part(_cylinder(0.155, 0.085, 0.11, 48), "teapot", (0, 0.055, 0), name="bowl"),
            _part(_cylinder(0.144, 0.144, 0.008, 48), "broth", (0, 0.104, 0), name="broth"),
        ]
        for i in range(3):
            parts.append(
                _part(_torus(0.075 - i * 0.012, 0.006, 40, 8), "noodle", (0, 0.115 + i * 0.011, 0), rotation=_quat(0.25, i, 0))
            )
        for i in range(6):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.02, 0.09)
            parts.append(
                _part(_box(0.035, 0.012, 0.02), "carrot" if i % 2 else "green", (r * math.cos(a), 0.128, r * math.sin(a)), rotation=_quat(0, a, 0))
            )
        for i in range(3):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.02, 0.07)
            parts.append(_part(_box(0.026, 0.02, 0.024), "meat", (r * math.cos(a), 0.13, r * math.sin(a))))
        return parts

    if name == "Shashlik":
        parts = [_part(_box(0.42, 0.022, 0.28), "slate", (0, 0.011, 0), name="board")]
        parts.append(_part(_cylinder(0.0035, 0.0035, 0.4, 10), "white", (0, 0.06, 0), rotation=_quat(0, 0, math.pi / 2), name="skewer"))
        for i, x in enumerate((-0.09, 0.0, 0.09)):
            parts.append(_part(_box(0.075, 0.06, 0.075), "meat", (x, 0.062, 0), rotation=_quat(0, i * 0.4, 0), name=f"meat{i}"))
            parts.append(_part(_box(0.076, 0.012, 0.04), "carrot", (x, 0.094, 0.012), rotation=_quat(0, i * 0.4, 0)))
        for i in range(3):
            parts.append(_part(_torus(0.028, 0.006, 26, 8), "onion", (0.15, 0.035 + i * 0.012, 0.03), rotation=_quat(math.pi / 2, 0, 0)))
        return parts

    if name == "Tandir non":
        parts = [_part(_box(0.4, 0.018, 0.4), "wood", (0, 0.009, 0), name="board")]
        parts.append(_mound(0.17, 0.05, 0.05, "bread", "bread"))
        parts.append(_part(_cylinder(0.052, 0.04, 0.012, 32), "crust", (0, 0.082, 0), name="dimple"))
        for i in range(10):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.03, 0.14)
            parts.append(_part(_sphere(0.006, 10, 6), "onion", (r * math.cos(a), 0.083 - r * 0.1, r * math.sin(a))))
        return parts

    if name == "Achichuq salat":
        parts = [
            _part(_cylinder(0.135, 0.075, 0.075, 44), "glass", (0, 0.038, 0), name="bowl"),
            _part(_cylinder(0.12, 0.12, 0.006, 44), "onion", (0, 0.074, 0), name="base"),
        ]
        for i in range(6):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.015, 0.075)
            parts.append(_part(_sphere(0.03, 20, 12), "tomato", (r * math.cos(a), 0.09, r * math.sin(a)), scale=(1, 0.8, 1)))
        for i in range(4):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.02, 0.08)
            parts.append(_part(_torus(0.026, 0.005, 24, 8), "onion", (r * math.cos(a), 0.1, r * math.sin(a)), rotation=_quat(math.pi / 2, 0, a)))
        for i in range(6):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.02, 0.09)
            parts.append(_part(_box(0.05, 0.008, 0.008), "green", (r * math.cos(a), 0.108, r * math.sin(a)), rotation=_quat(0, a, 0.2)))
        return parts

    if name == "Ko‘k choy":
        parts = [
            _part(_cylinder(0.13, 0.12, 0.012, 44), "ceramic", (0, 0.006, 0.02), name="saucer"),
            _part(_sphere(0.11, 32, 18), "teapot", (0, 0.11, 0), scale=(1, 0.82, 1), name="pot"),
            _part(_cylinder(0.052, 0.038, 0.02, 32), "teapot", (0, 0.2, 0), name="lid"),
            _part(_sphere(0.012, 14, 8), "gold", (0, 0.215, 0), name="knob"),
            _part(_cylinder(0.014, 0.026, 0.14, 18), "teapot", (0.115, 0.145, 0), rotation=_quat(0, 0, -0.95), name="spout"),
            _part(_torus(0.052, 0.009, 32, 10), "teapot", (-0.1, 0.13, 0), rotation=_quat(0, 0, 0.2), name="handle"),
            _part(_cylinder(0.045, 0.037, 0.055, 32), "ceramic", (0.21, 0.028, 0.11), name="cup"),
            _part(_cylinder(0.038, 0.038, 0.004, 32), "tea", (0.21, 0.054, 0.11), name="tea"),
        ]
        return parts

    if name == "Cola 0.5":
        parts = [
            _part(_cylinder(0.043, 0.038, 0.21, 40), "glass", (0, 0.105, 0), name="glass"),
            _part(_cylinder(0.038, 0.033, 0.17, 40), "cola", (0, 0.09, 0), name="liquid"),
        ]
        for i in range(3):
            a = i * 2.1
            parts.append(
                _part(
                    _box(0.032, 0.032, 0.032),
                    "ice",
                    (0.016 * math.cos(a), 0.13 + i * 0.028, 0.016 * math.sin(a)),
                    rotation=_quat(0.5 * i, a, 0.3 * i),
                )
            )
        parts.append(
            _part(_cylinder(0.005, 0.005, 0.27, 12), "white", (0.014, 0.2, 0), rotation=_quat(0.12, 0, 0.16), name="straw")
        )
        return parts

    if name == "Chak-chak":
        parts = _plate(0.17)
        for i in range(16):
            a = rnd.uniform(0, 2 * math.pi)
            r = rnd.uniform(0.01, 0.095)
            h = 0.04 + rnd.uniform(0, 0.055)
            parts.append(_part(_sphere(0.022, 16, 10), "gold", (r * math.cos(a), h, r * math.sin(a))))
        parts.append(_part(_torus(0.06, 0.007, 40, 8), "honey", (0, 0.1, 0), rotation=_quat(0.2, 0, 0), name="honey"))
        for i in range(4):
            a = rnd.uniform(0, 2 * math.pi)
            parts.append(_part(_sphere(0.01, 12, 8), "pistachio", (0.07 * math.cos(a), 0.112, 0.07 * math.sin(a))))
        return parts

    # Generic elegant bowl for any other product.
    parts = [
        _part(_cylinder(0.16, 0.08, 0.09, 44), "ceramic_dark", (0, 0.045, 0), name="bowl"),
        _mound(0.12, 0.06, 0.095, "rice", "food"),
    ]
    return parts


def dish_glb(name: str) -> bytes:
    return _build_glb(_dish_parts(name), MATERIALS)


# ---------------------------------------------------------------------------
# PNG food-card illustrations
# ---------------------------------------------------------------------------

PNG_PALETTES = {
    "Osh": ((0.16, 0.10, 0.05), (0.55, 0.30, 0.09), (0.96, 0.90, 0.79), (0.79, 0.48, 0.16), (0.26, 0.50, 0.20), (0.92, 0.44, 0.10)),
    "Lag'mon": ((0.05, 0.13, 0.11), (0.10, 0.42, 0.32), (0.93, 0.90, 0.82), (0.58, 0.28, 0.11), (0.90, 0.70, 0.31), (0.30, 0.55, 0.26)),
    "Shashlik": ((0.07, 0.08, 0.08), (0.36, 0.20, 0.10), (0.20, 0.24, 0.22), (0.55, 0.26, 0.12), (0.86, 0.20, 0.12), (0.94, 0.86, 0.72)),
    "Tandir non": ((0.13, 0.08, 0.04), (0.55, 0.34, 0.15), (0.95, 0.89, 0.77), (0.84, 0.60, 0.30), (0.60, 0.35, 0.14), (0.97, 0.93, 0.84)),
    "Achichuq salat": ((0.06, 0.12, 0.09), (0.14, 0.44, 0.33), (0.94, 0.91, 0.84), (0.80, 0.17, 0.11), (0.31, 0.55, 0.25), (0.97, 0.92, 0.88)),
    "Ko‘k choy": ((0.04, 0.11, 0.09), (0.07, 0.38, 0.29), (0.93, 0.91, 0.85), (0.56, 0.68, 0.28), (0.85, 0.66, 0.26), (0.20, 0.45, 0.35)),
    "Cola 0.5": ((0.08, 0.04, 0.02), (0.40, 0.14, 0.05), (0.90, 0.88, 0.84), (0.28, 0.09, 0.03), (0.90, 0.66, 0.25), (0.75, 0.88, 0.90)),
    "Chak-chak": ((0.13, 0.09, 0.03), (0.55, 0.36, 0.10), (0.95, 0.90, 0.80), (0.86, 0.62, 0.20), (0.90, 0.53, 0.06), (0.55, 0.68, 0.24)),
}
DEFAULT_PALETTE = ((0.06, 0.12, 0.10), (0.12, 0.40, 0.30), (0.94, 0.91, 0.84), (0.72, 0.42, 0.16), (0.85, 0.58, 0.16), (0.30, 0.55, 0.26))


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def dish_png(name: str, width: int = 720, height: int = 540) -> bytes:
    bg1, bg2, plate, food, accent, accent2 = PNG_PALETTES.get(name, DEFAULT_PALETTE)
    rnd = random.Random(f"png:{name}")
    buf = bytearray(width * height * 3)

    def put(x: int, y: int, color, alpha: float = 1.0):
        if not (0 <= x < width and 0 <= y < height) or alpha <= 0:
            return
        i = (y * width + x) * 3
        a = min(1.0, alpha)
        buf[i] = int(buf[i] * (1 - a) + color[0] * 255 * a)
        buf[i + 1] = int(buf[i + 1] * (1 - a) + color[1] * 255 * a)
        buf[i + 2] = int(buf[i + 2] * (1 - a) + color[2] * 255 * a)

    def ellipse(cx, cy, rx, ry, color, alpha=1.0, softness=1.5):
        x0, x1 = max(0, int(cx - rx - softness)), min(width, int(cx + rx + softness) + 1)
        y0, y1 = max(0, int(cy - ry - softness)), min(height, int(cy + ry + softness) + 1)
        for y in range(y0, y1):
            for x in range(x0, x1):
                d = ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2
                if d <= 1:
                    edge = (1 - d) * min(rx, ry)
                    put(x, y, color, alpha * min(1.0, edge / softness + 0.15))

    # gradient backdrop
    for y in range(height):
        t = y / (height - 1)
        row_color = (
            bg1[0] + (bg2[0] - bg1[0]) * t,
            bg1[1] + (bg2[1] - bg1[1]) * t,
            bg1[2] + (bg2[2] - bg1[2]) * t,
        )
        for x in range(width):
            i = (y * width + x) * 3
            buf[i] = int(row_color[0] * 255)
            buf[i + 1] = int(row_color[1] * 255)
            buf[i + 2] = int(row_color[2] * 255)

    # warm key light from the upper left + soft gold rim light on the right
    for y in range(height):
        for x in range(width):
            d = math.hypot(x - width * 0.18, y - height * 0.12)
            glow = max(0.0, 1 - d / (width * 0.75)) ** 2 * 0.5
            if glow:
                put(x, y, (1.0, 0.86, 0.62), glow)
            d2 = math.hypot(x - width * 0.9, y - height * 0.15)
            glow2 = max(0.0, 1 - d2 / (width * 0.5)) ** 2 * 0.22
            if glow2:
                put(x, y, accent, glow2)

    # wood/table shadow line
    ellipse(width * 0.5, height * 0.86, width * 0.52, height * 0.2, (0, 0, 0), 0.34, 90)

    # plate with rim, shadow and food
    cx, cy = width * 0.5, height * 0.66
    ellipse(cx, cy + 24, 236, 82, (0, 0, 0), 0.32, 40)
    ellipse(cx, cy, 232, 80, plate, 1.0, 2)
    ellipse(cx, cy - 6, 196, 62, tuple(c * 0.94 for c in plate), 0.85, 2)
    ellipse(cx, cy - 12, 158, 46, food, 1.0, 3)
    ellipse(cx - 40, cy - 24, 96, 30, tuple(min(1, c * 1.18) for c in food), 0.55, 6)

    # garnish: layered circles and herb flecks
    for _ in range(26):
        a = rnd.uniform(0, 2 * math.pi)
        r = rnd.uniform(0.1, 0.92)
        gx = cx + math.cos(a) * 150 * r
        gy = cy - 14 + math.sin(a) * 42 * r
        color = accent if rnd.random() < 0.55 else accent2
        ellipse(gx, gy, rnd.uniform(6, 13), rnd.uniform(5, 9), color, 0.92, 3)

    # steam ribbons
    for i in range(3):
        base_x = cx + (i - 1) * 78
        for step in range(120):
            t = step / 119
            sx = base_x + math.sin(t * 7 + i * 2) * 16 * t
            sy = cy - 70 - t * 200
            ellipse(sx, sy, 12 + t * 20, 9 + t * 16, (1.0, 0.97, 0.9), 0.055 * (1 - t), 8)

    # vignette (per pixel so the gradient stays smooth)
    for y in range(height):
        dy = (y - height / 2) / (height / 2)
        for x in range(width):
            d = math.hypot((x - width / 2) / (width / 2), dy)
            if d > 0.72:
                put(x, y, (0, 0, 0), min(0.42, (d - 0.72) * 0.9))

    raw = b"".join(b"\x00" + bytes(buf[y * width * 3 : (y + 1) * width * 3]) for y in range(height))
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _png_chunk(b"IDAT", zlib.compress(raw, 7))
        + _png_chunk(b"IEND", b"")
    )


DISPLAY_DISHES = ("Osh", "Lag'mon", "Shashlik", "Tandir non", "Achichuq salat", "Ko‘k choy", "Cola 0.5", "Chak-chak")
