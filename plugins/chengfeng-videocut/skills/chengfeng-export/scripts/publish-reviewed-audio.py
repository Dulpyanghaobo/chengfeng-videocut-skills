"""封装 Chengfeng 已核验的视频流与剪后同时间轴的 WAV 母带。"""
import argparse
import hashlib
import json
import os
from fractions import Fraction
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def run(*args):
    return subprocess.check_output(list(map(str, args))).decode("utf-8-sig")


def publish(job_id, master, output):
    cli = Path(__file__).resolve().parents[3] / "scripts/videocut-cli.cjs"
    job = json.loads(run("node", cli, "job", "get", job_id, "--json"))["data"]
    if job["kind"] != "export" or job["state"] != "succeeded":
        raise ValueError("需要已成功的 Chengfeng 原生导出任务")
    native = job["result"]
    film = Path(native["outputPath"])
    if native["problems"] or not film.is_file():
        raise ValueError("原生导出尚未通过文件核验")
    with film.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != native["candidateSha256"]:
            raise ValueError("导出文件与任务登记的 SHA-256 不符")
    if output.suffix.lower() != ".mp4" or output.exists():
        raise ValueError("目标必须为新的 MP4 文件")

    home = Path(os.environ.get("CHENGFENG_VIDEOCUT_DATA_DIR", Path.home()/".chengfeng-videocut"))
    tools = json.loads((home/"managed-tools-state.json").read_text("utf-8-sig"))
    tool_dir = Path(tools["path"])
    exe = ".exe" if os.name == "nt" else ""
    ffmpeg, ffprobe = (tool_dir/(name + exe) for name in ("ffmpeg", "ffprobe"))

    def streams(path):
        return json.loads(run(ffprobe, "-v", "error", "-show_streams", "-of", "json", path))["streams"]

    def video_digest(path):
        return run(ffmpeg, "-v", "error", "-i", path, "-map", "0:v:0", "-c", "copy",
                   "-f", "hash", "-hash", "sha256", "-").strip()

    video = next(s for s in streams(film) if s["codec_type"] == "video")
    audio = streams(master)
    if len(audio) != 1 or not audio[0]["codec_name"].startswith("pcm_"):
        raise ValueError("请提供只有一条 PCM 音轨的剪后母带")
    fps = float(Fraction(video["avg_frame_rate"]))
    length = int(video["nb_frames"])/fps
    if abs(float(audio[0]["duration"]) - length) > 1/fps:
        raise ValueError("口播与画面时长相差超过一帧，请核对工程版本")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".chengfeng-audio-", dir=output.parent) as work:
        candidate = Path(work)/"master.mp4"
        run(ffmpeg, "-nostdin", "-v", "error", "-xerror", "-i", film, "-i", master,
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
            "-movflags", "+faststart", candidate)
        picture, sound = streams(candidate)
        if (picture["nb_frames"] != video["nb_frames"] or video_digest(candidate) != video_digest(film)
                or sound["codec_name"] != "aac" or abs(float(sound["duration"]) - length) > 1/fps):
            raise ValueError("音轨、画面帧数或视频流校验失败")
        os.link(candidate, output)
    print(json.dumps(dict(jobId=job_id, path=str(output), frames=int(video["nb_frames"]),
                          duration=length, audioMaster=str(master)), ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", required=True)
    parser.add_argument("--master", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    publish(args.job, args.master.resolve(), args.out.resolve())
