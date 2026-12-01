"""Technical QC only. WARN is not aesthetic FAIL, and clean QC is not a 9.5 score."""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
from _common import ffprobe


def ffmpeg_log(args):
    p = subprocess.run(args, capture_output=True, encoding='utf-8', errors='replace')
    return {'ok':p.returncode==0,'log':p.stderr[-16000:]}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('video');p.add_argument('--outdir',default='qa');p.add_argument('--width',type=int);p.add_argument('--height',type=int);p.add_argument('--fps',type=float)
    a=p.parse_args()
    video=Path(a.video).resolve();out=Path(a.outdir).resolve();out.mkdir(parents=True,exist_ok=True)
    metadata=ffprobe(video)
    vid=next((s for s in metadata.get('streams',[]) if s.get('codec_type')=='video'),None)
    if not vid: raise ValueError('No video stream')
    dur=float(metadata.get('format',{}).get('duration',0))
    report={'file':str(video),'duration_seconds':dur,'video_stream':{k:vid.get(k) for k in ('width','height','avg_frame_rate','codec_name','pix_fmt','color_primaries','color_transfer')},'errors':[],'warnings':[],'automated_QC_only':True}
    if a.width and vid.get('width')!=a.width:report['errors'].append('Width mismatch')
    if a.height and vid.get('height')!=a.height:report['errors'].append('Height mismatch')
    if a.fps:
        raw=vid.get('avg_frame_rate','0/1');n,d=map(float,raw.split('/'))
        if d and abs(n/d-a.fps)>.02:report['errors'].append('FPS mismatch')
    detections=ffmpeg_log(['ffmpeg','-hide_banner','-i',str(video),'-vf','blackdetect=d=0.2:pix_th=0.04,freezedetect=n=-60dB:d=0.8','-an','-f','null','-'])
    report['black_segments']=re.findall(r'black_start:\s*([\d.]+)\s+black_end:\s*([\d.]+)',detections['log'])
    report['freeze_segments']=re.findall(r'freeze_start:\s*([\d.]+)',detections['log'])
    if report['black_segments']:report['warnings'].append('Black segments detected; intentional black is possible')
    if report['freeze_segments']:report['warnings'].append('Potential freeze frames; static CG camera may be intentional')
    frame_dir=out/'_frames';frame_dir.mkdir(exist_ok=True)
    frame_count=min(12,max(3,int(dur/1.2)))
    thumbs=[]
    for i in range(frame_count):
        at=0 if dur<=0 else max(0,dur*(i+.5)/frame_count)
        target=frame_dir/f'{i:02d}.jpg'
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-ss',str(at),'-i',str(video),'-frames:v','1','-vf','scale=220:-2','-y',str(target)],capture_output=True)
        if target.exists():
            with Image.open(target) as im:thumbs.append((i,im.convert('RGB').copy()))
    if thumbs:
        cols=min(4,len(thumbs));rows=(len(thumbs)+cols-1)//cols
        fw=max(im.width for _,im in thumbs);fh=max(im.height for _,im in thumbs)
        contact=Image.new('RGB',(cols*fw,rows*(fh+22)),(23,28,34));dr=ImageDraw.Draw(contact)
        for idx,(i,im) in enumerate(thumbs):
            x=(idx%cols)*fw;y=(idx//cols)*(fh+22)
            contact.paste(im,(x,y));dr.text((x+5,y+fh+3),f'frame sample {i+1}',fill='white')
        contact.save(out/'contact.jpg',quality=92)
    (out/'qc_report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'report':str(out/'qc_report.json'),'contact':str(out/'contact.jpg'),'errors':report['errors'],'warnings':report['warnings']},ensure_ascii=False,indent=2))
    if report['errors']:sys.exit(2)

if __name__=='__main__':main()
