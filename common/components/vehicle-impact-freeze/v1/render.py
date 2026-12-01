"""Render deterministic PNG frames from the saved project. Arguments: folder, percent, frame list or all."""

from pathlib import Path
import sys
import bpy

args = sys.argv[sys.argv.index("--") + 1 :]
folder = Path(args[0]).resolve()
folder.mkdir(parents=True, exist_ok=True)
scale = int(args[1])
sc = bpy.context.scene
devices = bpy.context.preferences.addons["cycles"].preferences
sc.cycles.device = "CPU"
for mode in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
    try:
        devices.compute_device_type = mode
        devices.refresh_devices()
    except (TypeError, RuntimeError):
        continue
    compatible = [d for d in devices.devices if d.type == mode]
    if compatible:
        for d in devices.devices:
            d.use = d.type == mode
        sc.cycles.device = "GPU"
        break
sc.render.resolution_percentage = scale
sc.cycles.samples = 32 if scale == 100 else 10
sc.render.threads_mode = "AUTO"
which = range(1, 91) if args[2] == "all" else [int(x) for x in args[2].split(",")]
for f in which:
    sc.frame_set(f)
    sc.render.filepath = str(folder / f"frame-{f:04d}.png")
    bpy.ops.render.render(write_still=True)
    print("FRAME", f, sc.cycles.device, flush=True)
