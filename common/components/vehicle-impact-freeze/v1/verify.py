"""Independently validate contact and freeze after reopening a generated .blend."""

import hashlib
import json
import math
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sc = bpy.context.scene
roots = [
    next(o for o in sc.objects if o.name.startswith(side + " / travel"))
    for side in ("LEFT", "RIGHT")
]
meshes = [
    sorted((o for o in r.children_recursive if o.type == "MESH"), key=lambda o: o.name)
    for r in roots
]
objects = [o for r in roots for o in [r, *r.children_recursive]]


def world_mesh(ob, dg):
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    data = np.empty(len(me.vertices) * 3, np.float32)
    me.vertices.foreach_get("co", data)
    m = np.array(e.matrix_world)
    return e, me, data.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def faces_in_front(f):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    result = []
    for side, group in enumerate(meshes):
        vert = []
        faces = []
        for ob in group:
            if ob.hide_render:
                continue
            e, me, a = world_mesh(ob, dg)
            if len(a) and np.min(np.abs(a[:, 0])) < 0.85:
                me.calc_loop_triangles()
                tri = np.empty(3 * len(me.loop_triangles), np.int32)
                me.loop_triangles.foreach_get("vertices", tri)
                t = tri.reshape(-1, 3)
                t = t[(np.abs(a[t, 0]) < 0.85).any(axis=1)]
                if len(t):
                    ids, index = np.unique(t, return_inverse=True)
                    faces.extend((index.reshape(-1, 3) + len(vert)).tolist())
                    vert.extend(a[ids].tolist())
            e.to_mesh_clear()
        if not faces:
            raise RuntimeError("No nose polygons; invalid assembly")
        result.append((vert, faces))
    return result


def intersections(pair, tolerance):
    trees = [BVHTree.FromPolygons(v, f, all_triangles=True, epsilon=tolerance) for v, f in pair]
    return len(trees[0].overlap(trees[1]))


def geometry_hash(f):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    h = hashlib.sha256()
    for ob in [o for group in meshes for o in group if not o.hide_render]:
        e, me, v = world_mesh(ob, dg)
        h.update(ob.name.encode())
        h.update(v.astype("<f4").tobytes())
        e.to_mesh_clear()
    return h.hexdigest()


def state(f, sub=0):
    sc.frame_set(f, subframe=sub)
    matrices = np.array([np.array(o.matrix_world) for o in objects])
    keys = np.array(
        [
            k.value
            for group in meshes
            for ob in group
            if ob.data.shape_keys
            for k in ob.data.shape_keys.key_blocks
        ],
        float,
    )
    visibility = np.array([o.hide_render for o in objects])
    return matrices, keys, visibility


before = faces_in_front(29)
contact = faces_in_front(30)
before_count = intersections(before, 0.00002)
touch = intersections(contact, 0)
near = intersections(contact, 0.00002)
if before_count or not near:
    raise RuntimeError(
        f"Contact misaligned: before={before_count}, impact={touch}, tolerance={near}"
    )
matrix, shapes, visibility = state(61)
start_camera = sc.camera.matrix_world.copy()
worst = 0.0
angles = []
for f in range(61, 91):
    for sub in (0, 0.5) if f < 90 else (0,):
        m, s, v = state(f, sub)
        worst = max(
            worst,
            float(np.max(np.abs(matrix - m))),
            float(np.max(np.abs(shapes - s))) if len(s) else 0,
        )
        if not np.array_equal(v, visibility):
            raise RuntimeError("Visibility changes during hold")
        angles.append((sc.camera.location.x, sc.camera.location.y))
travel = (sc.camera.matrix_world.translation - start_camera.translation).length
if worst > 1e-6 or travel < 0.5 or len(set(angles)) != len(angles):
    raise RuntimeError("Invalid held pose or stationary camera")
h0, h1 = geometry_hash(61), geometry_hash(90)
if h0 != h1:
    raise RuntimeError("Evaluated vertices changed during camera orbit")
start = state(33)[0]
finish = state(60)[0]
moving = int(
    np.count_nonzero(np.linalg.norm(start[:, :3, 3] - finish[:, :3, 3], axis=1) > 0.12)
)
if moving < 12:
    raise RuntimeError("Too few moving components")
report = {
    "fps": sc.render.fps,
    "frames": sc.frame_end,
    "vehicles": json.loads(sc["geometry_report"]),
    "frame29_contact_pairs_at_20um": before_count,
    "frame30_contact_pairs": touch,
    "frame30_contact_pairs_at_20um": near,
    "motion_objects_over_0.12m_f33_f60": moving,
    "world_matrix_or_shape_drift_f61_f90": worst,
    "held_evaluated_geometry_sha256": h0,
    "camera_travel_chord_m_f61_f90": round(travel, 5),
    "freeze_samples_checked": len(angles),
    "component_sha256": sc["source_digest"],
}
if "--" in sys.argv:
    Path(sys.argv[sys.argv.index("--") + 1]).write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8"
    )
print("QA", json.dumps(report, ensure_ascii=True))
