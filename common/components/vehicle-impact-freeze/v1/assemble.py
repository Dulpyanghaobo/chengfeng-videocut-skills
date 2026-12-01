"""Create an original synchronized stereo FX stem and encode a standalone three-second insert."""

import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import wave
import numpy as np

args = sys.argv[sys.argv.index("--") + 1 :]
frames = Path(args[0])
out = Path(args[1])
if sum(1 for f in frames.glob("frame-*.png")) != 90:
    raise ValueError("Expected exactly 90 rendered frames")
rate = 48000
n = 3 * rate
t = np.arange(n) / rate
signal = np.zeros((n, 2))
rng = np.random.default_rng(1106)


def add(at, waveform, pan=0):
    i = round(at * rate)
    count = min(len(waveform), n - i)
    if count > 0:
        signal[i : i + count] += waveform[:count, None] * np.array(
            [math.sqrt((1 - pan) / 2), math.sqrt((1 + pan) / 2)]
        )


def noise(count, width):
    raw = rng.normal(0, 1, count + width - 1)
    smooth = np.convolve(raw, np.ones(width) / math.sqrt(width), "valid")
    return smooth


# Opposing air rushes, a short common impact, then staggered shell and glass transients.
impact = 29 / 30
for d, p in [(0.025, -0.65), (0, 0.65)]:
    q = np.arange(int((impact - d) * rate)) / rate
    amp = (q / (impact - d)) ** 1.7
    w = 0.105 * (noise(len(q), 24) - 0.6 * noise(len(q), 86)) + 0.035 * np.sin(
        2 * np.pi * (43 * q + 80 * q * q)
    )
    add(d, w * amp * np.minimum(1, (impact - d - q) * 85), p)
q = np.arange(int(0.72 * rate)) / rate
sub = np.sin(2 * np.pi * (45 * q + 1.65 * (1 - np.exp(-28 * q)))) * np.exp(-8.7 * q)
metal = sum(
    np.sin(2 * np.pi * f * q + phase) * np.exp(-q * decay)
    for f, phase, decay in [(164, 0.3, 13), (417, 0.1, 19), (811, 0.6, 24), (1403, 0.8, 31)]
)
w = 0.69 * sub + 0.12 * metal + 0.48 * noise(len(q), 6) * np.exp(-41 * q)
add(impact, w * np.minimum(1, q * 650))
for j, at in enumerate([1.015, 1.063, 1.115, 1.19, 1.255, 1.34, 1.42, 1.51, 1.63, 1.76, 1.86]):
    q = np.arange(int(0.21 * rate)) / rate
    base = rng.uniform(640, 2580)
    chime = np.sin(2 * np.pi * base * q) + 0.35 * np.sin(2 * np.pi * base * 1.47 * q)
    amp = 0.17 * (1 - 0.047 * j)
    part = amp * (0.64 * chime * np.exp(-25 * q) + 0.7 * noise(len(q), 3) * np.exp(-58 * q))
    add(at, part * np.minimum(1, q * 950), rng.uniform(-0.79, 0.79))
q = np.arange(rate) / rate
add(
    2,
    0.036
    * np.sin(2 * np.pi * (335 * q + 16 * q * q))
    * np.exp(-4 * q)
    * np.minimum(1, q * 180),
    0.18,
)
signal *= np.minimum(1, (3 - t)[:, None] * 30)
signal = np.tanh(signal * 1.5)
signal *= 0.79 / max(0.01, np.max(np.abs(signal)))
stem = out.with_name(out.stem + "-音效.wav")
with wave.open(str(stem), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes((signal * 32767).astype("<i2").tobytes())
temp = out.with_name(out.stem + ".encoding.mp4")
ffmpeg = shutil.which("ffmpeg")
probe = shutil.which("ffprobe")
if not ffmpeg or not probe:
    raise RuntimeError("FFmpeg and FFprobe are required")
subprocess.run(
    [
        ffmpeg,
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-framerate",
        "30",
        "-start_number",
        "1",
        "-i",
        str(frames / "frame-%04d.png"),
        "-i",
        str(stem),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "256k",
        "-movflags",
        "+faststart",
        str(temp),
    ],
    check=True,
)
meta = json.loads(
    subprocess.check_output(
        [
            probe,
            "-v",
            "error",
            "-show_entries",
            "stream=codec_type,width,height,nb_frames,duration,r_frame_rate",
            "-of",
            "json",
            str(temp),
        ]
    )
)
v, a = meta["streams"]
if (v["width"], v["height"], v["nb_frames"], v["r_frame_rate"]) != (
    1080,
    1920,
    "90",
    "30/1",
) or abs(float(a["duration"]) - 3) > 0.01:
    raise ValueError(meta)
subprocess.run(
    [ffmpeg, "-v", "error", "-xerror", "-i", str(temp), "-f", "null", "-"], check=True
)
temp.replace(out)
print("DELIVERED", str(out), json.dumps(meta))
