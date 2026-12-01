"""blender -b --python-exit-code 1 -P build.py -- job.json output.blend"""

import hashlib
import json
from pathlib import Path
import sys
import bpy

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))
sys.dont_write_bytecode = True
from geometry import load_vehicle, nose, first_touch
from motion import build_car, animate_camera
from studio import collection, stage

arg = sys.argv[sys.argv.index("--") + 1 :]
job_path = Path(arg[0]).resolve()
out = Path(arg[1]).resolve()
config = json.loads(job_path.read_text(encoding="utf-8-sig"))
if config.get("version") != 1:
    raise ValueError("Expected vehicle-impact-freeze job version 1")
for side in ("left", "right"):
    source = config[side].get("file")
    if source and (job_path.parent / source).resolve() == out:
        raise ValueError("The output must be a different file from either source model")
out.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.name = "Impact • Release • Freeze"
pref = bpy.context.preferences
pref.filepaths.save_version = 0
pref.edit.keyframe_new_interpolation_type = "LINEAR"
assets = [
    load_vehicle(sc, config[side], job_path.parent, side.upper()) for side in ("left", "right")
]
sc.unit_settings.system = "METRIC"
sc.render.fps = 30
sc.frame_start = 1
sc.frame_end = 90
sc.render.resolution_x = 1080
sc.render.resolution_y = 1920
sc.render.resolution_percentage = 100
sc.render.engine = "CYCLES"
sc.cycles.samples = 32
sc.cycles.use_denoising = True
sc.cycles.adaptive_threshold = 0.045
sc.cycles.max_bounces = 5
sc.render.use_motion_blur = True
sc.render.motion_blur_shutter = 0.22
sc.render.image_settings.file_format = "PNG"
sc.render.filepath = "//frames/"
seed = int(config.get("seed", 32))
env = config.get("environment")
env = (job_path.parent / env).resolve() if env else None
if env and not env.is_file():
    raise FileNotFoundError(env)
rig = collection("STUDIO", sc.collection)
stage(sc, rig, env)
(left, ld), (right, rd) = assets
clearance, anchor = first_touch(nose(left, ld, False), nose(right, rd, True), min(ld[0], rd[0]))
scale = (ld[0] + rd[0]) / 9.8
counts = {}
for name, parts, dim, sign in [("LEFT", left, ld, 1), ("RIGHT", right, rd, -1)]:
    offset = -sign * (dim[0] + clearance) / 2
    root, pieces, hubs = build_car(
        sc, name, parts, dim, offset, sign, seed + (1483 if sign < 0 else 0)
    )
    counts[name] = {
        "dimensions_m": dim,
        "detached_objects": len(pieces),
        "wheel_carriers": len(hubs),
        "cut_shell_or_glass_parts": sum(
            p["physics_role"] in ("shell", "glazing", "panel") for p in pieces
        ),
    }
animate_camera(sc, rig, scale)
for f, name in [
    (1, "接近 / Approach"),
    (30, "接触 / Impact"),
    (32, "解体 / Release"),
    (61, "冻结 / Camera only"),
]:
    sc.timeline_markers.new(name, frame=f)
sc["component"] = "vehicle-impact-freeze/v1"
sc["input_config"] = json.dumps(config, ensure_ascii=False)
sc["geometry_report"] = json.dumps(counts)
sc["first_contact_clearance_m"] = clearance
sc["contact_m"] = anchor
sc["source_digest"] = hashlib.sha256(
    b"".join(
        (LIB / n).read_bytes() for n in ("build.py", "geometry.py", "motion.py", "studio.py")
    )
).hexdigest()
sc.frame_set(1)
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type == "VIEW_3D":
            area.spaces.active.region_3d.view_perspective = "CAMERA"
# Drop unlinked source data before packing. The editable shot owns its evaluated geometry and materials.
bpy.data.orphans_purge(do_recursive=True)
missing = [
    im.filepath
    for im in bpy.data.images
    if im.users
    and im.source == "FILE"
    and not im.packed_file
    and not Path(bpy.path.abspath(im.filepath, library=im.library)).is_file()
]
if missing:
    raise ValueError("Missing textures: " + str(missing[:10]))
bpy.ops.file.pack_all()
bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True)
print("BUILT", out, json.dumps(counts), flush=True)
