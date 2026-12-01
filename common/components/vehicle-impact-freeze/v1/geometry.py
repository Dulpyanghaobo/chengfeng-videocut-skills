"""Read a vehicle, bake its visible meshes into local +X, and cut continuous shell surfaces."""

from dataclasses import dataclass
import fnmatch
import math
from pathlib import Path
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from studio import guide


@dataclass
class Part:
    name: str
    mesh: object
    wheel: bool


def coordinates(me):
    a = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def load_vehicle(scene, spec, base, label):
    stage = bpy.data.scenes.new("Loading " + label)
    bpy.context.window.scene = stage
    wheel_ids = set()
    forward = spec.get("forward", "-Y")
    if "file" not in spec:
        if not spec.get("guide"):
            raise ValueError(label + ": file or guide required")
        wheel_ids.update(guide(label, stage.collection, tuple(spec["guide"])))
        forward = "+X"
    else:
        path = (base / spec["file"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        if path.suffix.lower() == ".blend":
            with bpy.data.libraries.load(str(path), link=False) as (src, dst):
                names = spec.get("collections") or (
                    [n for n in ("Vehicle", "Wheels") if n in src.collections]
                )
                if not names:
                    raise ValueError("Specify vehicle collections in " + str(path))
                if set(names) - set(src.collections):
                    raise ValueError(
                        "Unknown collections: " + str(set(names) - set(src.collections))
                    )
                selected_wheels = spec.get(
                    "wheel_collections", [n for n in names if n == "Wheels"]
                )
                if set(selected_wheels) - set(names):
                    raise ValueError("Include wheel_collections in collections")
                dst.collections = list(names)
            for name, col in zip(names, dst.collections):
                stage.collection.children.link(col)
                if name in selected_wheels:
                    wheel_ids.update(o.name for o in col.all_objects)
        elif path.suffix.lower() in (".glb", ".gltf"):
            bpy.ops.import_scene.gltf(filepath=str(path))
        else:
            raise ValueError("Use .blend, .glb or .gltf: " + str(path))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    parts = []
    wheel_patterns = spec.get(
        "wheel_patterns",
        [] if wheel_ids else ["*wheel*", "*tyre*", "*tire*", "*rim*", "*轮胎*", "*轮毂*"],
    )
    for ins in dg.object_instances:
        ob = ins.object
        if ob.type not in ("MESH", "CURVE", "FONT", "SURFACE") or ob.hide_render:
            continue
        me = bpy.data.meshes.new_from_object(ob, preserve_all_data_layers=True, depsgraph=dg)
        if not len(me.polygons):
            bpy.data.meshes.remove(me)
            continue
        # Preserve object-linked material assignments before discarding the source hierarchy.
        for i, slot in enumerate(ob.material_slots):
            if slot.material and i < len(me.materials):
                me.materials[i] = slot.material.original
        me.transform(ins.matrix_world)
        nm = ob.name.lower()
        by_name = any(fnmatch.fnmatchcase(nm, s.lower()) for s in wheel_patterns)
        if "wheel_patterns" not in spec and any(
            k in nm for k in ("arch", "well", "steering", "方向盘", "轮拱")
        ):
            by_name = False
        wheel = ob.original.name in wheel_ids or by_name
        parts.append(Part(ob.name, me, wheel))
    bpy.context.window.scene = scene
    bpy.data.scenes.remove(stage)
    if not parts:
        raise ValueError(label + ": no renderable geometry")
    angle = {"+X": 0, "-X": math.pi, "+Y": -math.pi / 2, "-Y": math.pi / 2}[forward]
    turn = Matrix.Rotation(angle, 4, "Z")
    for part in parts:
        part.mesh.transform(turn)
    mm = [(a.min(axis=0), a.max(axis=0)) for part in parts for a in [coordinates(part.mesh)]]
    low = np.min([p[0] for p in mm], axis=0)
    high = np.max([p[1] for p in mm], axis=0)
    dim = high - low
    length = float(spec.get("length_m", dim[0]))
    if min(dim) <= 1e-6 or not math.isfinite(length) or length <= 0:
        raise ValueError(label + ": invalid size")
    k = length / float(dim[0])
    mid = (low + high) * 0.5
    align = Matrix.Scale(k, 4) @ Matrix.Translation(
        (-float(mid[0]), -float(mid[1]), -float(low[2]))
    )
    for p in parts:
        p.mesh.transform(align)
    return parts, (dim * k).tolist()


def clipped(me, point, normal):
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.bisect_plane(
        bm,
        geom=bm.verts[:] + bm.edges[:] + bm.faces[:],
        dist=1e-6,
        plane_co=point,
        plane_no=normal,
        clear_inner=True,
    )
    if len(bm.faces) < 1:
        bm.free()
        return None
    result = bpy.data.meshes.new("Panel cut")
    for m in me.materials:
        result.materials.append(m)
    bm.to_mesh(result)
    bm.free()
    result.update()
    return result


def bisect(me, point, norm):
    a = clipped(me, point, norm)
    b = clipped(me, point, -norm)
    if a and b:
        return [a, b]
    for child in (a, b):
        if child:
            bpy.data.meshes.remove(child)
    return [me]


def split_shell(me, count, rng):
    cells = [me]
    stalled = set()
    while len(cells) < count:
        candidates = []
        for j, m in enumerate(cells):
            if m.as_pointer() in stalled:
                continue
            xyz = coordinates(m)
            lo = xyz.min(axis=0)
            hi = xyz.max(axis=0)
            dims = hi - lo
            # Prioritise broad panel area so very long, narrow trim stays in one piece.
            rank = np.sort(dims)
            candidates.append((float(rank[2] * (rank[1] + 0.12)), j, lo, hi))
        if not candidates:
            break
        _, j, lo, hi = max(candidates, key=lambda c: c[0])
        current = cells[j]
        widths = hi - lo
        axis = int(np.argmax(widths * np.array([rng.uniform(0.78, 1.13) for _ in range(3)])))
        normal = np.array([rng.uniform(-0.38, 0.38) for _ in range(3)])
        normal[axis] = 1
        norm = Vector(normal.tolist()).normalized()
        center = (hi + lo) * 0.5
        center[axis] += widths[axis] * rng.uniform(-0.14, 0.14)
        halves = bisect(current, Vector(center.tolist()), norm)
        if len(halves) == 1:
            stalled.add(current.as_pointer())
            continue
        cells[j : j + 1] = halves
        if current is not me:
            bpy.data.meshes.remove(current)
    return cells


def wheel_sections(p, dim):
    meshes = [p.mesh]
    for axis, limit in [(0, dim[0] * 0.43), (1, dim[1] * 0.55)]:
        pieces = []
        for me in meshes:
            a = coordinates(me)[:, axis]
            if float(a.max() - a.min()) > limit and a.min() < 0 < a.max():
                n = Vector((int(axis == 0), int(axis == 1), 0))
                sub = bisect(me, Vector((0, 0, 0)), n)
                pieces.extend(sub)
                if len(sub) == 2 and me is not p.mesh:
                    bpy.data.meshes.remove(me)
            else:
                pieces.append(me)
        meshes = pieces
    return meshes


def part_type(p, dim):
    name = p.name.casefold()
    a = coordinates(p.mesh)
    ext = np.ptp(a, axis=0)
    if (
        "glass" in name
        or "windshield" in name
        or "windscreen" in name
        or "canopy" in name
        or "风挡" in name
    ):
        if ext[0] > 0.32 * dim[0] and ext[1] > 0.30 * dim[1]:
            return "glazing", 22
    if ext[0] > 0.46 * dim[0] and ext[1] > 0.38 * dim[1] and ext[2] > 0.1 * dim[2]:
        return "shell", 26
    if np.max(ext) > 0.55 * dim[0] and np.sort(ext)[1] > 0.28:
        return "panel", 6
    return "fitting", 1


def nose(parts, dimensions, mirror):
    verts = []
    faces = []
    xmax = dimensions[0] / 2
    for p in parts:
        if p.wheel:
            continue
        a = coordinates(p.mesh)
        if a[:, 0].max() < xmax - 0.25 * dimensions[0]:
            continue
        me = p.mesh
        me.calc_loop_triangles()
        tri = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", tri)
        tri = tri.reshape(-1, 3)
        tri = tri[(a[tri, 0] > xmax - 0.24 * dimensions[0]).any(axis=1)]
        if not len(tri):
            continue
        used, mapped = np.unique(tri, return_inverse=True)
        coords = a[used].copy()
        coords[:, 0] -= xmax
        if mirror:
            coords[:, :2] *= -1
        faces.extend((mapped.reshape(-1, 3) + len(verts)).tolist())
        verts.extend(coords.tolist())
    if not faces:
        raise ValueError("No nose geometry. Check forward axis and wheel selection.")
    return np.array(verts), faces


def first_touch(left, right, scale):
    a, af = left
    b, bf = right
    fixed = BVHTree.FromPolygons(a.tolist(), af, all_triangles=True)

    def touch(d):
        pos = b.copy()
        pos[:, 0] += d
        return fixed.overlap(BVHTree.FromPolygons(pos.tolist(), bf, all_triangles=True))

    hi = 0.002 * scale
    for lo in np.linspace(0, -0.28 * scale, 60):
        if touch(lo):
            break
        hi = lo
    else:
        raise ValueError(
            "No common bumper contact found. Check ground, orientation and dimensions."
        )
    for _ in range(15):
        mid = (hi + lo) * 0.5
        if touch(mid):
            lo = mid
        else:
            hi = mid
    pairs = touch(lo)
    face = af[pairs[0][0]]
    return float(lo), a[face].mean(axis=0).tolist()
