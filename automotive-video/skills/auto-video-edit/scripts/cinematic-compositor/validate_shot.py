"""Strictly validate basic compositing inputs. Supports fail-fast instead of pretending advanced VFX."""
import argparse
import json
import re
import sys
from pathlib import Path
from _common import load_manifest,media_path,sequence_files,SEQ_RX,ffprobe

MODES={'fullframe','alpha_overlay','advanced_vfx','motion_graphics'}

def validate(path):
    mp,m=load_manifest(path)
    errors=[];warnings=[];details={}
    for k in ('schema_version','shot_id','mode','fps','width','height','source'):
        if k not in m: errors.append(f'Missing required: {k}')
    if errors: return {'ok':False,'errors':errors,'warnings':warnings}
    if m['schema_version']!='1.0': errors.append('Unsupported schema_version')
    if m['mode'] not in MODES: errors.append('Unknown mode')
    for k in ('fps','width','height'):
        if not isinstance(m[k],(int,float)) or m[k]<=0: errors.append(f'{k} must be positive number')
    if errors: return {'ok':False,'errors':errors,'warnings':warnings}
    source=media_path(mp,m['source'])
    if not source.exists(): errors.append(f'source missing: {source}')
    if m['mode']=='fullframe' and source.suffix.lower() not in ('.mp4','.mkv','.mov','.webm','.avi','.m4v'):
        errors.append('fullframe mode currently accepts video input only')
    if m['mode']=='alpha_overlay':
        if not m.get('cg'): errors.append('alpha_overlay requires cg')
        else:
            cg=media_path(mp,m['cg']); details['cg']=str(cg)
            if SEQ_RX.search(str(cg)):
                frames=sequence_files(cg)
                if not frames: errors.append(f'cg image sequence missing: {cg}')
                else:
                    details['frames']=len(frames)
                    nums=[i for i,_ in frames]
                    if nums[0]!=m.get('cg_start_number',nums[0]): errors.append('cg_start_number does not match first sequence frame')
                    if nums!=list(range(nums[0],nums[-1]+1)): errors.append('image sequence has missing frames')
                    try:
                        from PIL import Image
                        with Image.open(frames[0][1]) as im:
                            if 'A' not in im.getbands():errors.append('CG sequence first frame has no alpha channel')
                            elif im.getchannel('A').getextrema()[0]==255:errors.append('CG sequence first frame is entirely opaque; not usable transparent foreground')
                    except ImportError: warnings.append('Pillow unavailable: cannot verify PNG Alpha')
                    except Exception as e: errors.append(f'CG alpha inspection failed: {e}')
            elif not cg.exists(): errors.append(f'cg file missing: {cg}')
            else:
                p=ffprobe(cg)
                video=next((s for s in p.get('streams',[]) if s.get('codec_type')=='video'),{})
                pix=video.get('pix_fmt','')
                if not any(tag in pix for tag in ('yuva','rgba','argb','bgra')):
                    warnings.append('cg video alpha NOT confirmed from pix_fmt; inspect in target compositor; ffprobe alone can be inconclusive (e.g. ProRes 4444)')
    if m['mode']=='advanced_vfx': warnings.append('advanced_vfx mode requires DCC compositor; basic FFmpeg pipeline cannot render it')
    if m['mode']=='motion_graphics': warnings.append('motion_graphics route to Remotion; basic FFmpeg pipeline does not implement it')
    if any(m.get(k) for k in ('requires_tracking','requires_occlusion','requires_shadow_catcher','requires_z_depth')):
        if m['mode']!='advanced_vfx':
            errors.append('tracking/occlusion/shadow/Z requested: choose advanced_vfx and run a DCC pipeline; cannot use simple overlay')
    if m.get('audio_source') and not media_path(mp,m['audio_source']).exists(): errors.append('Explicit audio_source does not exist')
    if m.get('grade'):
        for k,lo,hi in (('contrast',0.8,1.2),('brightness',-.1,.1),('saturation',.7,1.3),('grain',0,5)):
            v=m['grade'].get(k)
            if v is not None and (not isinstance(v,(int,float)) or not lo<=v<=hi): errors.append(f'grade.{k} out of safe range [{lo},{hi}]')
    if source.exists():
        try:
            p=ffprobe(source); stream=next((s for s in p['streams'] if s.get('codec_type')=='video'),None)
            if stream:
                details['source_video']={k:stream.get(k) for k in ('width','height','avg_frame_rate','pix_fmt','color_primaries','color_transfer')}
                if stream.get('color_transfer') in ('smpte2084','arib-std-b67'):
                    errors.append('HDR source: color-managed conversion required, do not apply basic sRGB grade')
            else: errors.append('source has no video stream')
        except Exception as e:errors.append('ffprobe failed: '+str(e))
    return {'ok':not errors,'errors':errors,'warnings':warnings,'details':details,'shot_id':m['shot_id'],'mode':m['mode']}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('shot');ap.add_argument('--json',dest='json_out')
    a=ap.parse_args();r=validate(a.shot)
    print(json.dumps(r,indent=2,ensure_ascii=False))
    if a.json_out:Path(a.json_out).write_text(json.dumps(r,indent=2,ensure_ascii=False),encoding='utf-8')
    if not r['ok']:sys.exit(2)

if __name__=='__main__':main()
