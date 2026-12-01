"""Conservative basic shot render: opaque full-frame or alpha overlay. No fake advanced VFX."""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from _common import load_manifest,media_path,SEQ_RX
from validate_shot import validate


def fit_layer(width, height, color):
    return (
        f"format=rgba,scale=w='min(iw,{width})':h='min(ih,{height})'"
        ":force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color={color}"
    )


def build_command(manifest, output, preview=False):
    mp,m=load_manifest(manifest)
    mode=m['mode']
    if mode not in ('fullframe','alpha_overlay'):
        raise ValueError(f'{mode} requires advanced compositing/Remotion, not a basic FFmpeg render')
    width=int(m['width']);height=int(m['height']);fps=m['fps']
    if preview: width=max(2,int(width/2)//2*2);height=max(2,int(height/2)//2*2)
    if width%2 or height%2: raise ValueError('H.264 yuv420p requires even width and height')
    args=['ffmpeg','-hide_banner','-v','warning','-nostdin','-n']
    args+=['-i',str(media_path(mp,m['source']))]
    if mode=='alpha_overlay':
        cg=media_path(mp,m['cg'])
        if SEQ_RX.search(str(cg)):
            args+=['-framerate',str(fps),'-start_number',str(m.get('cg_start_number',1))]
        args+=['-i',str(cg)]
    audio=m.get('audio_source')
    if audio: args+=['-i',str(media_path(mp,audio))]
    # Default: use mute video. Keep master narration in external editor.
    bg = f"[0:v]fps={fps},{fit_layer(width, height, 'black')}[bg]"
    if mode=='alpha_overlay':
        # default overlay assumes whole-frame RGBA. Different sizes must be authored via cg_width/height/positions.
        cw=int(m.get('cg_width',m['width']));ch=int(m.get('cg_height',m['height']))
        x=int(m.get('cg_x',0));y=int(m.get('cg_y',0))
        if preview:
            cw=max(2,int(cw/2)//2*2);ch=max(2,int(ch/2)//2*2);x=int(x/2);y=int(y/2)
        overlay = f"[1:v]fps={fps},{fit_layer(cw, ch, 'black@0')}[fg]"
        stage=f'[bg][fg]overlay=x={x}:y={y}:shortest=1:format=auto,format=yuv420p[base]'
        graph=';'.join((bg,overlay,stage))
    else:
        graph = bg.replace('[bg]', ',format=yuv420p[base]')
    grade=m.get('grade',{})
    contrast=float(grade.get('contrast',1.0));brightness=float(grade.get('brightness',0.0));saturation=float(grade.get('saturation',1.0));grain=int(grade.get('grain',0))
    graph+=f';[base]eq=contrast={contrast}:brightness={brightness}:saturation={saturation}'
    if grain>0:graph+=f',noise=alls={grain}:allf=t+u'
    graph+='[v]'
    args+=['-filter_complex',graph,'-map','[v]']
    if audio: args+=['-map',f'{2 if mode=="alpha_overlay" else 1}:a:0','-c:a','aac','-b:a','192k','-shortest']
    else:args+=['-an']
    if m.get('duration_seconds') is not None:args+=['-t',str(m['duration_seconds'])]
    args+=['-c:v','libx264','-crf','18' if not preview else '23','-preset','medium' if not preview else 'veryfast','-pix_fmt','yuv420p','-movflags','+faststart','-r',str(fps),str(output)]
    return args


def main():
    p=argparse.ArgumentParser()
    p.add_argument('shot');p.add_argument('--output',required=True);p.add_argument('--preview',action='store_true');p.add_argument('--dry-run',action='store_true')
    a=p.parse_args()
    v=validate(a.shot)
    if not v['ok']:
        print(json.dumps(v,indent=2,ensure_ascii=False));sys.exit(2)
    for warning in v['warnings']:print('WARNING:',warning)
    out=Path(a.output).resolve()
    if out.exists():raise FileExistsError(f'Refusing to overwrite: {out}')
    command=build_command(a.shot,out,a.preview)
    if a.dry_run:
        print(json.dumps(command,ensure_ascii=False,indent=2));return
    out.parent.mkdir(parents=True,exist_ok=True)
    print('Executing:', ' '.join(map(str,command)))
    proc = subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace')
    if proc.returncode:
        print(proc.stderr[-6000:]);sys.exit(proc.returncode)
    print('Rendered:',out)
    audit={'shot':str(Path(a.shot).resolve()),'output':str(out),'mode':load_manifest(a.shot)[1]['mode'],'command':command,'warnings':v['warnings']}
    out.with_suffix(out.suffix+'.manifest.json').write_text(json.dumps(audit,indent=2,ensure_ascii=False),encoding='utf-8')

if __name__=='__main__':main()
