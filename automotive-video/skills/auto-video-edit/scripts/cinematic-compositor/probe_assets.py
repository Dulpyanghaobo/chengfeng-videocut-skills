"""Local audit. Usage: python probe_assets.py INPUT --output manifest.json"""
import argparse
import json
from pathlib import Path
from _common import ffprobe

VIDEO={'.mp4','.mov','.mkv','.webm','.avi','.m4v','.mpg'}
IMAGE={'.png','.jpg','.jpeg','.tif','.tiff','.webp','.exr'}
OTHER={'.blend','.blend1','.wav','.mp3','.flac','.srt','.json','.cube'}


def inspect(path):
    item={'path':str(path),'size_bytes':path.stat().st_size,'extension':path.suffix.lower()}
    try:
        if path.suffix.lower() in VIDEO or path.suffix.lower() in {'.wav','.mp3','.flac'}:
            p=ffprobe(path)
            item['streams']=[{k:s.get(k) for k in ['codec_type','codec_name','width','height','avg_frame_rate','pix_fmt','color_space','color_primaries','color_transfer','sample_rate','channels'] if k in s} for s in p.get('streams',[])]
            item['duration']=p.get('format',{}).get('duration')
            item['alpha_hint']=any('yuva' in s.get('pix_fmt','') or 'rgba' in s.get('pix_fmt','') or 'argb' in s.get('pix_fmt','') for s in item['streams'])
        elif path.suffix.lower() in IMAGE:
            if path.suffix.lower() != '.exr':
                from PIL import Image
                with Image.open(path) as im:
                    item['width'],item['height']=im.size
                    item['mode']=im.mode
                    if 'A' in im.getbands():
                        extrema=im.getchannel('A').getextrema()
                        item['alpha_extrema']=list(extrema)
                        item['usable_alpha']=extrema[0]<255
                    else: item['usable_alpha']=False
            else:
                item['warning']='EXR channels not inspected; use specialized EXR channel viewer/Blender'
        elif path.suffix.lower()=='.blend': item['note']='Blend exists, internal passes/scene not inspected; open in Blender'
    except Exception as e: item['error']=str(e)
    return item


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('input')
    parser.add_argument('--output',default='asset_audit.json')
    parser.add_argument('--max-files',type=int,default=3000)
    args=parser.parse_args()
    root=Path(args.input).resolve()
    files=[root] if root.is_file() else sorted(f for f in root.rglob('*') if f.is_file() and f.suffix.lower() in VIDEO|IMAGE|OTHER)
    if len(files)>args.max_files: print('WARNING: truncated audit to',args.max_files)
    result={'root':str(root),'count':min(len(files),args.max_files),'files':[inspect(p) for p in files[:args.max_files]]}
    out=Path(args.output)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(f'Audit {result["count"]} files -> {out}')

if __name__=='__main__': main()
