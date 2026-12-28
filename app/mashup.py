"""Edit two explicitly selected, authorized local audio files. No network or synthesis."""
import base64, binascii, json, math, re, shutil, subprocess, tempfile, threading, uuid, os, sys
from pathlib import Path
from music_studio import MusicError
MAX_UPLOAD=50*1024*1024
EXTS=('mp3','wav')
def number(b,k,default,lo,hi):
    x=b.get(k,default)
    if type(x) not in (int,float) or not math.isfinite(x) or not lo<=x<=hi:raise MusicError(f'{k} must be between {lo} and {hi}.')
    return float(x)
def name(b):
    t=b.get('title','Mashup')
    if not isinstance(t,str) or not t.strip() or len(t)>100:raise MusicError('Enter a title up to 100 characters.')
    return t.strip()
def tool(n):
    path=(os.environ.get('FREDDY_FFMPEG') or shutil.which(n)) if n=='ffmpeg' else shutil.which(n)
    if not path and n=='ffmpeg':
        try:
            import imageio_ffmpeg
            path=imageio_ffmpeg.get_ffmpeg_exe()
        except Exception:pass
    if not path:raise MusicError('Repair Freddy’s private FFmpeg runtime first.')
    return path
def probe(path,fmt):
    try:
        if sys.platform=='win32':
            import av
            # Local, explicit file opened in the already installed private PyAV runtime.
            with av.open(str(path),format=fmt,options={'protocol_whitelist':'file,pipe'}) as container:
                if not container.streams.audio:raise ValueError()
                stream=container.streams.audio[0]
                if container.duration is not None:sec=float(container.duration)/av.time_base
                elif stream.duration is not None:sec=float(stream.duration*stream.time_base)
                else:raise ValueError()
        else:
            cmd=[tool('ffprobe'),'-v','error','-protocol_whitelist','file,pipe','-f',fmt,'-i',str(path),'-select_streams','a:0','-show_entries','stream=codec_type:format=duration','-of','json']
            r=subprocess.run(cmd,capture_output=True,timeout=15,check=True)
            data=json.loads(r.stdout);sec=float(data['format']['duration'])
            if not data.get('streams'):raise ValueError()
        if not math.isfinite(sec) or not .25<=sec<=600:raise ValueError()
        return sec
    except (ValueError,KeyError,TypeError,OSError,ImportError,subprocess.SubprocessError) as e:raise MusicError('Not a supported MP3/WAV audio file (maximum ten minutes).') from e
def select(studio,ident):
    if not isinstance(ident,str) or not re.fullmatch(r'[a-f0-9]{32}',ident):raise MusicError('Select a saved audio track.')
    p=studio.dir/(ident+'.json')
    try:
        if p.is_symlink():raise ValueError()
        d=json.loads(p.read_text());fmt='wav' if d.get('kind')=='beat' else d.get('format')
        if d.get('kind') not in ('beat','song','source','mashup') or fmt not in EXTS:raise ValueError()
        f=studio.dir/(ident+'.'+fmt)
        if f.is_symlink() or not f.is_file() or not 0<f.stat().st_size<=150*1024*1024:raise ValueError()
        return f,fmt
    except (OSError,ValueError,TypeError):raise MusicError('Selected audio is missing or unsupported.')
def import_audio(studio,b):
    if b.get('confirm') is not True:raise MusicError('Confirm that you own or are authorized to edit this audio.')
    title=name(b);fmt=b.get('format');raw=b.get('data')
    if fmt not in EXTS or not isinstance(raw,str) or len(raw)>((MAX_UPLOAD+2)//3)*4:raise MusicError('Choose MP3 or WAV, up to 50 MiB.')
    try:data=base64.b64decode(raw,validate=True)
    except (ValueError,binascii.Error):raise MusicError('Invalid audio upload.')
    if not data or len(data)>MAX_UPLOAD:raise MusicError('Audio upload is empty or exceeds 50 MiB.')
    ident=uuid.uuid4().hex;f=studio.dir/(ident+'.'+fmt);tmp=studio.dir/(ident+'.part')
    with studio.lock:
        if len(studio.list())>=250:raise MusicError('Music library full.')
        try:
            tmp.write_bytes(data);dur=probe(tmp,fmt);os.replace(tmp,f)
            studio.meta(ident,{'kind':'source','title':title,'format':fmt,'duration':round(dur,2),'authorized_upload':True})
        except Exception:
            f.unlink(missing_ok=True);raise
        finally:tmp.unlink(missing_ok=True)
    return {'id':ident,'duration':dur}
def prepare(b,durations):
    mode=b.get('mode','crossfade');fmt=b.get('format','mp3')
    if mode not in ('crossfade','layer') or fmt not in EXTS:raise MusicError('Choose crossfade or layer, and MP3 or WAV.')
    opt={'title':name(b),'mode':mode,'format':fmt}
    for k,d in zip(('a','b'),durations):
        start=number(b,k+'_start',0,0,max(0,d-.25))
        length=number(b,k+'_length',0,0,600)
        if length==0:length=d-start
        if length<.25 or length>d-start+.05:raise MusicError('Clip length exceeds the source track.')
        speed=number(b,k+'_speed',1,.5,2)
        gain=number(b,k+'_gain',1,0,1.5)
        opt[k]={'start':start,'length':min(length,d-start),'speed':speed,'gain':gain}
    a,b2=(opt[k]['length']/opt[k]['speed'] for k in ('a','b'))
    fade=number(b,'fade',min(3,a/2,b2/2),.1,15) if mode=='crossfade' else 0
    if mode=='crossfade' and fade>=min(a,b2):raise MusicError('Crossfade must be shorter than both edited clips.')
    opt['fade']=fade;opt['duration']=a+b2-fade if mode=='crossfade' else max(a,b2)
    if opt['duration']>600:raise MusicError('Limit the resulting mix to ten minutes.')
    return opt
def edit(paths,formats,out,opt):
    graph=[]
    for i,k in enumerate(('a','b')):
        v=opt[k]
        graph.append(f'[{i}:a:0]atrim=start={v["start"]:.6f}:duration={v["length"]:.6f},asetpts=PTS-STARTPTS,aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,atempo={v["speed"]:.6f},volume={v["gain"]:.6f}[{k}]')
    if opt['mode']=='crossfade':graph.append(f'[a][b]acrossfade=d={opt["fade"]:.6f}:c1=tri:c2=tri,alimiter=limit=0.95:level=false[out]')
    else:graph.append('[a][b]amix=inputs=2:duration=longest:dropout_transition=0:normalize=1,alimiter=limit=0.95:level=false[out]')
    cmd=[tool('ffmpeg'),'-nostdin','-hide_banner','-loglevel','error','-y']
    for f,fmt in zip(paths,formats):cmd+=['-protocol_whitelist','file,pipe','-f',fmt,'-i',str(f)]
    cmd+=['-filter_complex',';'.join(graph),'-map','[out]','-vn','-t',str(opt['duration']+.2),'-map_metadata','-1','-c:a','libmp3lame' if opt['format']=='mp3' else 'pcm_s16le']
    if opt['format']=='mp3':cmd+=['-b:a','192k']
    cmd+=['-f',opt['format'],str(out)]
    try:subprocess.run(cmd,capture_output=True,timeout=120,check=True,**({'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}))
    except subprocess.SubprocessError as e:raise MusicError('FFmpeg could not edit these audio files. Check formats and the installed codecs.') from e
    return probe(out,opt['format'])
def start(studio,b):
    if b.get('confirm') is not True:raise MusicError('Confirm rights to edit both selected tracks.')
    with studio.lock:
        if studio.active():raise MusicError('Wait for the current audio edit.',409)
        if len(studio.list())>=250:raise MusicError('Music library full.',409)
        paths,formats=zip(select(studio,b.get('a')),select(studio,b.get('b')))
        durations=[probe(f,fmt) for f,fmt in zip(paths,formats)]
        opt=prepare(b,durations);ident=uuid.uuid4().hex
        studio.jobs[ident]={'id':ident,'status':'running'}
    def run():
        dest=studio.dir/(ident+'.'+opt['format'])
        try:
            with tempfile.TemporaryDirectory(prefix='mashup-',dir=studio.dir) as td:
                root=Path(td);copied=[]
                for i,(p,fmt) in enumerate(zip(paths,formats)):
                    q=root/(str(i)+'.'+fmt);shutil.copyfile(p,q);copied.append(q)
                out=root/('mix.'+opt['format']);actual=edit(copied,formats,out,opt);os.replace(out,dest)
                studio.meta(ident,{'kind':'mashup','title':opt['title'],'format':opt['format'],'duration':round(actual,2),'mode':opt['mode'],'source_ids':[b['a'],b['b']],'edit':opt})
            studio.jobs[ident]={'id':ident,'status':'done'}
        except Exception as e:
            dest.unlink(missing_ok=True);studio.jobs[ident]={'id':ident,'status':'error','error':str(e)[:200]}
    threading.Thread(target=run,daemon=True).start()
    return {'id':ident,'status':'running'}
def action(studio,cmd,b):
    if cmd=='upload':return import_audio(studio,b)
    if cmd=='start':return start(studio,b)
    if cmd=='library':
        return {'tracks':[r for r in studio.list() if r.get('kind') in ('beat','song','source','mashup') and (r.get('format') in EXTS or r.get('kind')=='beat')]}
    raise MusicError('Unknown Mashup Studio action.',404)
