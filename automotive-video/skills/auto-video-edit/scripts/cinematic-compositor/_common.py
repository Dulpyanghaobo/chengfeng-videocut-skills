"""Common local-only helpers. Do not treat JSON as trusted executable input."""
import json
import re
import subprocess
from pathlib import Path

SEQ_RX = re.compile(r"%0?\d*d")


def load_manifest(path):
    p = Path(path).resolve()
    data = json.loads(p.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('Shot manifest must be an object')
    return p, data


def media_path(manifest_path, value):
    p = Path(value)
    return p if p.is_absolute() else (manifest_path.parent / p).resolve()


def sequence_files(pattern):
    """Find paths for one printf-style frame sequence; no shell glob execution."""
    s = str(pattern)
    match = SEQ_RX.search(s)
    if not match:
        return []
    directory = Path(s).parent
    if not directory.is_dir():
        return []
    width = re.search(r'\d+', match.group())
    digits = int(width.group()) if width else 1
    head, tail = Path(s).name.split(match.group(), 1)
    regex = re.compile(r'^'+re.escape(head)+r'(\d{'+str(digits)+r',})'+re.escape(tail)+r'$')
    matches=[]
    for f in directory.iterdir():
        m=regex.match(f.name)
        if m: matches.append((int(m.group(1)),f))
    return sorted(matches)


def ffprobe(path):
    p = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
        capture_output=True, encoding='utf-8', errors='replace',
    )
    if p.returncode:
        raise RuntimeError(p.stderr.strip() or f'ffprobe failed: {path}')
    return json.loads(p.stdout)


def run(args):
    proc = subprocess.run([str(a) for a in args],capture_output=True,text=True)
    if proc.returncode:
        raise RuntimeError(f"command failed ({proc.returncode}): {' '.join(map(str,args))}\n{proc.stderr[-3000:]}")
    return proc
