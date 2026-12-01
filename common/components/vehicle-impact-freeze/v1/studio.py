"""Neutral studio and two original guide vehicles. No episode names or textures."""

import math
import bpy
from mathutils import Vector


def collection(name, parent):
    col = bpy.data.collections.new(name)
    parent.children.link(col)
    return col


def material(name, color, metal=0, rough=0.32):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    n = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    n.inputs["Base Color"].default_value = (*color, 1)
    n.inputs["Metallic"].default_value = metal
    n.inputs["Roughness"].default_value = rough
    return mat


def make_mesh(name, verts, faces, mat, col):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    ob = bpy.data.objects.new(name, data)
    col.objects.link(ob)
    data.materials.append(mat)
    return ob


def guide(label, col, color):
    paint = material(label + " / mica", color, 0.71, 0.26)
    trim = material(label + " / glass", (0.021, 0.035, 0.047), 0.52, 0.18)
    rubber = material(label + " / tyre", (0.012, 0.014, 0.018), 0.05, 0.5)
    alloy = material(label + " / alloy", (0.33, 0.37, 0.41), 0.82, 0.23)

    def loft(name, stations, mat):
        rings = []
        for x, w, b, t in stations:
            rings.extend(
                [
                    (x, -w * 0.91, b),
                    (x, -w, b + 0.08),
                    (x, -w, t - 0.095),
                    (x, -w * 0.87, t),
                    (x, 0, t + 0.017),
                    (x, w * 0.87, t),
                    (x, w, t - 0.095),
                    (x, w, b + 0.08),
                    (x, w * 0.91, b),
                ]
            )
        n = 9
        k = len(stations)
        faces = [tuple(range(n - 1, -1, -1)), tuple((k - 1) * n + i for i in range(n))]
        faces.extend(
            (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
            for j in range(k - 1)
            for i in range(n)
        )
        ob = make_mesh(name, rings, faces, mat, col)
        mod = ob.modifiers.new("Stamped radii", "BEVEL")
        mod.width = 0.044
        mod.segments = 3
        ob.modifiers.new("Normals", "WEIGHTED_NORMAL")
        return ob

    body = loft(
        "Body shell",
        [
            (-2.2, 0.77, 0.28, 0.83),
            (-1.86, 0.92, 0.23, 1.02),
            (-0.6, 0.94, 0.21, 1.04),
            (0.84, 0.94, 0.22, 1.02),
            (1.67, 0.9, 0.24, 0.88),
            (2.2, 0.79, 0.29, 0.76),
        ],
        paint,
    )
    cabin = loft(
        "Panoramic canopy",
        [
            (-1.82, 0.67, 0.98, 1.09),
            (-1.28, 0.74, 0.99, 1.46),
            (-0.54, 0.76, 1, 1.61),
            (0.31, 0.75, 1, 1.58),
            (1.23, 0.70, 0.98, 1.075),
        ],
        trim,
    )
    wheels = []
    for x in (-1.38, 1.37):
        for sign in (-1, 1):
            for radius, width, cy, mat, name in [
                (0.34, 0.205, 0.872, rubber, "Tyre"),
                (0.233, 0.028, 0.975, alloy, "Rim"),
            ]:
                vs = [
                    (
                        x + radius * math.cos(i * math.tau / 48),
                        sign * cy + y,
                        0.34 + radius * math.sin(i * math.tau / 48),
                    )
                    for y in (-width / 2, width / 2)
                    for i in range(48)
                ]
                fs = [tuple(range(47, -1, -1)), tuple(range(48, 96))] + [
                    (i, (i + 1) % 48, (i + 1) % 48 + 48, i + 48) for i in range(48)
                ]
                ob = make_mesh(name, vs, fs, mat, col)
                wheels.append(ob.name)
    return wheels


def aim(ob, target):
    ob.rotation_euler = (Vector(target) - ob.location).to_track_quat("-Z", "Y").to_euler()


def stage(scene, col, env):
    world = bpy.data.worlds.new("Stage / reflection")
    world.use_nodes = True
    scene.world = world
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    bg = next(n for n in nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.23, 0.28, 0.35, 1)
    bg.inputs[1].default_value = 0.30
    if env:
        im = bpy.data.images.load(str(env))
        im.pack()
        image = nodes.new("ShaderNodeTexEnvironment")
        image.image = im
        gamma = nodes.new("ShaderNodeGamma")
        gamma.inputs[1].default_value = 0.64
        links.new(image.outputs[0], gamma.inputs[0])
        links.new(gamma.outputs[0], bg.inputs[0])
        bg.inputs[1].default_value = 0.30
    camera_bg = nodes.new("ShaderNodeBackground")
    camera_bg.inputs[0].default_value = (0.012, 0.018, 0.024, 1)
    mix = nodes.new("ShaderNodeMixShader")
    lp = nodes.new("ShaderNodeLightPath")
    links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(bg.outputs[0], mix.inputs[1])
    links.new(camera_bg.outputs[0], mix.inputs[2])
    links.new(
        mix.outputs[0], next(n for n in nodes if n.type == "OUTPUT_WORLD").inputs["Surface"]
    )
    floor = material("Studio / satin graphite", (0.023, 0.029, 0.037), 0.34, 0.39)
    sec = (
        [(-55, -0.018), (4, -0.018)]
        + [
            (4 + 4 * math.sin(i * math.pi / 90), -0.018 + 4 * (1 - math.cos(i * math.pi / 90)))
            for i in range(1, 46)
        ]
        + [(8, 30)]
    )
    ob = make_mesh(
        "Cyclorama",
        [(x, y, z) for y, z in sec for x in (-65, 65)],
        [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(sec) - 1)],
        floor,
        col,
    )
    for p in ob.data.polygons:
        p.use_smooth = True

    def area(name, pos, target, energy, size, color):
        light = bpy.data.lights.new(name, "AREA")
        light.shape = "RECTANGLE"
        light.size, light.size_y = size
        light.energy = energy
        light.color = color
        ob = bpy.data.objects.new(name, light)
        col.objects.link(ob)
        ob.location = pos
        aim(ob, target)

    area("Long overhead strip", (-1, 1.6, 5.9), (0, 0, 1), 980, (9, 0.72), (0.83, 0.91, 1))
    area("Warm edge", (-5, -1, 3.2), (-1, 0, 1), 470, (4.2, 0.6), (1, 0.76, 0.59))
    area("Cool edge", (4.9, 0.1, 3), (1, 0, 1), 580, (4.5, 0.52), (0.66, 0.84, 1))
    area("Front book light", (0, -5, 3.8), (0, 0, 1), 390, (6.6, 2.8), (0.91, 0.95, 1))
    area("Backdrop pool", (-3, 2, 2), (1, 7, 2), 425, (3, 1.2), (0.49, 0.67, 0.83))
