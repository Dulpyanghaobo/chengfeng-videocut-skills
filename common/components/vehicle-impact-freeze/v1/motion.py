"""Frame-addressable, deterministic impact animation; only the camera moves on frames 61–90."""

import math
import random
import bpy
import numpy as np
from mathutils import Matrix, Vector
from geometry import coordinates, part_type, split_shell, wheel_sections
from studio import aim, collection

CONTACT = 30
FREEZE = 60
END = 90


def smooth(t):
    t = max(0, min(1, t))
    return t * t * (3 - 2 * t)


def empty(name, col, parent=None):
    ob = bpy.data.objects.new(name, None)
    col.objects.link(ob)
    ob.parent = parent
    ob.empty_display_size = 0.14
    return ob


def place_mesh(name, me, col, parent):
    a = coordinates(me)
    center = (a.max(axis=0) + a.min(axis=0)) * 0.5
    me.transform(Matrix.Translation(Vector((-center).tolist())))
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ob.parent = parent
    ob.location = center.tolist()
    return ob, center


def key(ob, prop, frame, val):
    setattr(ob, prop, val)
    ob.keyframe_insert(data_path=prop, frame=frame)


def visibility(o, pre):
    for f, b in [(1, not pre), (31, not pre), (32, pre)]:
        for prop in ("hide_render", "hide_viewport"):
            key(o, prop, f, b)


def approach(f):
    u = max(0, min(1, (f - 1) / 29))
    return 1 - 0.76 * u - 0.24 * u * u


def root_offset(f, dim):
    if f <= 30:
        return -dim[0] * 0.79 * approach(f)
    crush = dim[0] * 0.083
    if f <= 37:
        return crush * smooth((f - 30) / 7)
    return crush - dim[0] * 0.049 * smooth((f - 37) / 18)


def deform(a, dim):
    x, y, z = a.T
    u = np.clip((x / dim[0] - 0.015) / 0.475, 0, 1)
    compression = u * u * (3 - 2 * u)
    crease = np.sin((x / dim[0] * 8.6 + y / dim[1] * 1.05) * math.pi) * np.sin(math.pi * u)
    dx = -dim[0] * 0.085 * compression
    dy = np.sign(y) * compression * (0.032 + 0.035 * crease) * dim[1]
    dz = dim[2] * (0.074 * compression + 0.050 * crease * u) * np.clip((z - 0.12) / 0.6, 0, 1)
    return np.column_stack((dx, dy, dz))


def add_crush(o, pivot, dim):
    a = coordinates(o.data)
    delta = deform(a + pivot, dim)
    if np.max(np.abs(delta)) < 0.005:
        return
    o.shape_key_add(name="Intact")
    k = o.shape_key_add(name="Longitudinal crush")
    k.data.foreach_set("co", (a + delta).astype(np.float32).ravel())
    for f, v in [(30, 0), (33, 0.34), (37, 1), (60, 1)]:
        key(k, "value", f, v)


def wheel_rig(parts, dim, root, out, seed):
    groups = {}
    for p in parts:
        if not p.wheel:
            continue
        for m in wheel_sections(p, dim):
            a = coordinates(m)
            c = (a.max(0) + a.min(0)) * 0.5
            groups.setdefault((int(c[0] > 0), int(c[1] > 0)), []).append((m, p.name))
    hubs = []
    for j, ((front, side), items) in enumerate(sorted(groups.items())):
        all_bounds = [(a.min(0), a.max(0)) for m, _ in items for a in [coordinates(m)]]
        lo = np.min([x[0] for x in all_bounds], axis=0)
        hi = np.max([x[1] for x in all_bounds], axis=0)
        center = (lo + hi) * 0.5
        rad = max(0.08, (hi[2] - lo[2]) * 0.5)
        # Find the full circular tyre surface rather than pivoting about trim or a brake boss.
        circular = []
        for low, high in all_bounds:
            ext = high - low
            if (
                0.08 * dim[0] < ext[0] < 0.27 * dim[0]
                and 0.89 < ext[0] / max(0.001, ext[2]) < 1.12
            ):
                circular.append((float(min(ext[0], ext[2])), (low + high) * 0.5))
        if circular:
            diameter, axis = max(circular, key=lambda item: item[0])
            center[[0, 2]] = axis[[0, 2]]
            rad = diameter * 0.5
        hub = empty("Wheel carrier", out, root)
        spin = empty("Axle rotation", out, hub)
        hub["physics_role"] = "wheel"
        rng = random.Random(seed + 11 * j)
        for m, name in items:
            fixed = any(s in name.lower() for s in ("caliper", "卡钳"))
            ob, c = place_mesh(name, m, out, hub if fixed else spin)
            ob.location = (c - center).tolist()
        v = (
            np.array(
                [
                    rng.uniform(-0.35, 0.36) + (0.28 if front else -0.20),
                    (1 if side else -1) * rng.uniform(0.36, 0.82),
                    rng.uniform(0.46, 0.86) if front else 0.20,
                ]
            )
            * dim[0]
            / 4.9
        )
        for f in sorted(set([1, 30, 35, 39, 43, 48, 54, 60, 90])):
            q = max(0, min(1, (f - 36) / 24))
            travel = q * (1.52 - 0.52 * q)
            pos = center + v * travel
            pos[2] += 0.25 * q * (1 - q)
            key(hub, "location", f, pos.tolist())
            key(
                hub,
                "rotation_euler",
                f,
                (rng_angle(side) * 0.38 * travel, 0, (1 if front else -1) * 0.21 * travel),
            )
        for f in range(1, 61):
            distance = dim[0] * 0.79 * (1 - approach(f))
            extra = min(1, max(0, (f - 30) / 30))
            key(spin, "rotation_euler", f, (0, distance / rad + extra * 2.5, 0))
        hubs.append(hub)
    return hubs


def rng_angle(side):
    return 1 if side else -1


def flight(o, c, dim, kind, rng):
    length, width, height = dim
    front = float(np.clip(c[0] / length + 0.5, 0, 1))
    strength = (0.38 + 0.86 * front) * (length / 4.9)
    delay = int(round(32 + 6 * (1 - front) + rng.uniform(0.2, 4.4)))
    lateral = (1 if c[1] > 0 else -1) if abs(c[1]) > 0.12 else rng.choice([-1, 1])
    if kind == "glazing":
        v = [
            rng.uniform(-0.74, 1.75),
            lateral * rng.uniform(0.79, 2.0),
            rng.uniform(1.35, 2.95),
        ]
    elif kind in ("shell", "panel"):
        v = [
            rng.uniform(-0.70, 1.55),
            lateral * rng.uniform(0.48, 1.56),
            rng.uniform(0.84, 2.32),
        ]
    else:
        v = [
            rng.uniform(-0.72, 1.38),
            lateral * rng.uniform(0.40, 1.67),
            rng.uniform(0.60, 2.25),
        ]
    v = np.array(v) * strength
    # Keep some quarter panels low to retain a readable chassis beneath the airborne layers.
    if (front <= 0.53 and c[2] < height * 0.43) or ("Undertray" in o.name):
        v *= 0.27
    angular = np.array(
        [rng.uniform(-1.7, 1.7), rng.uniform(-2.1, 2.1), rng.uniform(-1.55, 1.55)]
    )
    if kind == "fitting":
        angular *= 1.55
    if kind == "fitting":
        bias = deform(np.array([c]), dim)[0]
    else:
        bias = np.zeros(3)
    for f in sorted(
        set([1, 30, 32, 35, 37, delay, delay + 3, delay + 8, delay + 14, 55, 60, 90])
    ):
        t = max(0, min(1, (f - delay) / (60 - delay)))
        dist = t * (1.68 - 0.68 * t)
        pos = c + v * dist + bias * smooth((f - 30) / 7)
        pos[2] += 0.78 * strength * t * (1 - t)
        key(o, "location", f, pos.tolist())
        key(o, "rotation_euler", f, (angular * dist).tolist())
    o["physics_role"] = kind
    return o


def build_car(scene, label, parts, dim, offset, side, seed):
    col = collection(label, scene.collection)
    whole = collection(label + " / complete panels", col)
    breakup = collection(label + " / fractured panels and fittings", col)
    running = collection(label + " / wheels", col)
    root = empty(label + " / travel", col)
    root.rotation_euler.z = 0 if side == 1 else math.pi
    for f in range(1, 61):
        key(root, "location", f, (offset + side * root_offset(f, dim), 0, 0))
    key(root, "location", 90, tuple(root.location))
    hubs = wheel_rig(parts, dim, root, running, seed)
    cutter = random.Random(seed)
    pieces = []
    for idx, p in enumerate(parts):
        if p.wheel:
            continue
        kind, count = part_type(p, dim)
        children = split_shell(p.mesh, count, cutter) if count > 1 else [p.mesh]
        if len(children) > 1:
            intact, center = place_mesh(p.name + " / intact", p.mesh, whole, root)
            add_crush(intact, center, dim)
            visibility(intact, True)
        for j, m in enumerate(children):
            ob, c = place_mesh(
                p.name + (f" / {j + 1:02}" if len(children) > 1 else ""), m, breakup, root
            )
            if len(children) > 1:
                visibility(ob, False)
                mod = ob.modifiers.new("Exposed sheet edge", "SOLIDIFY")
                mod.thickness = (0.0045 if kind == "glazing" else 0.0028) * dim[0] / 4.9
                mod.offset = -1
            if kind != "fitting":
                add_crush(ob, c, dim)
            pieces.append(
                flight(ob, c, dim, kind, random.Random(seed + idx * 104729 + j * 1429))
            )
    return root, pieces, hubs


def animate_camera(sc, col, scale):
    data = bpy.data.cameras.new("Impact lens")
    data.sensor_fit = "HORIZONTAL"
    data.sensor_width = 36
    data.clip_start = 0.04
    ob = bpy.data.objects.new("Camera / freeze orbit", data)
    col.objects.link(ob)
    sc.camera = ob
    # Continuous low three-quarter drift; during the hold the arc gains both elevation and parallax.
    poses = [
        (1, (-1.18, -12.2, 1.68), (0, 0, 0.83), 29),
        (15, (-0.65, -11.0, 1.44), (0, 0, 0.85), 30),
        (26, (-0.18, -8.1, 1.25), (0, 0, 0.79), 39),
        (30, (0, -7.10, 1.18), (0, 0, 0.79), 43),
        (34, (0.06, -7.22, 1.22), (0, 0, 0.84), 43),
        (45, (0.31, -7.45, 1.42), (0, 0, 1.06), 43),
        (60, (0.85, -7.30, 1.68), (0, 0, 1.33), 43),
        (70, (1.86, -6.77, 1.82), (0.04, -0.03, 1.38), 42),
        (80, (2.91, -5.93, 2.01), (0.10, -0.04, 1.40), 40.5),
        (90, (3.72, -4.96, 2.21), (0.16, -0.05, 1.40), 39),
    ]
    for f, pos, target, lens in poses:
        ob.location = Vector(pos) * scale
        aim(ob, Vector(target) * scale)
        ob.keyframe_insert(data_path="location", frame=f)
        ob.keyframe_insert(data_path="rotation_euler", frame=f)
        key(data, "lens", f, lens)
    data.dof.use_dof = False
    return ob
