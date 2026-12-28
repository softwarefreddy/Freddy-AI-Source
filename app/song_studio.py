"""Private ACE-Step 1.5 song engine. No cloud generation or external public listener."""
from pathlib import Path
import atexit, hashlib, http.client, json, os, platform, re, secrets, shutil, signal, socket, subprocess, sys, tarfile, threading, time, urllib.parse, urllib.request, uuid, wave, zipfile

COMMIT='2e59c9d00d62c86ddb3d3b779203a20663f001f7'
SOURCE_SHA='db384fc2f01dd2a4b25079198217b8075a86036d7113bc1ea15f8000c1dc778d'
SOURCE_URL='https://codeload.github.com/ACE-Step/ACE-Step-1.5/zip/'+COMMIT
UV={
 ('linux','x86_64'):('uv-x86_64-unknown-linux-gnu.tar.gz','aed32e5d7f83da8d91dc5cd266791282eb2c4d0393ae825d26786d1cf72ac55c'),
 ('linux','aarch64'):('uv-aarch64-unknown-linux-gnu.tar.gz','2eefc2d3869caf3d37b709ac7c06b5edf41fedae286a0c0d98f62ee20f8980b4'),
 ('win32','x86_64'):('uv-x86_64-pc-windows-msvc.zip','36f0b1614657755db8782842a627bc56f293a6275cfc5d14fa2d62b215646a55'),
 ('darwin','aarch64'):('uv-aarch64-apple-darwin.tar.gz','12d7e5283a4107716389940d8b7b9eff3e5e8152edf3cf51b26d3a7b6736b4ab')}
MAX_AUDIO=150*1024*1024
GENRES=['Cinematic orchestral','Epic rock','EDM festival','Hip-hop / trap','Pop anthem','Metal','Country','Lo-fi','Synthwave','Drum and bass','Jazz','Acoustic folk','Custom']
class SongError(Exception):
 def __init__(self,msg,status=400):super().__init__(msg);self.status=status
def machine():
 m=platform.machine().lower()
 return {'amd64':'x86_64','arm64':'aarch64'}.get(m,m)
def hidden_kwargs():
 return {'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)} if sys.platform=='win32' else {'start_new_session':True}
def hardware():
 key=(sys.platform,machine());gpu='';vram=None
 try:
  r=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,**({'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)} if sys.platform=='win32' else {}))
  if r.returncode==0:
   gpu,mem=r.stdout.splitlines()[0].rsplit(',',1);vram=round(int(mem.strip())/1024,1)
 except (OSError,ValueError,IndexError,subprocess.TimeoutExpired):pass
 if key==('darwin','aarch64'):gpu='Apple Silicon (shared memory)'
 return {'supported':key in UV,'platform':sys.platform,'architecture':key[1],'gpu':gpu or 'No NVIDIA GPU detected','vram_gb':vram,'recommended':'auto' if gpu else 'cpu'}
def bounded_text(b,key,maxlen,required=False):
 value=b.get(key,'')
 if not isinstance(value,str) or len(value)>maxlen or required and not value.strip():raise SongError(f'Enter {key} (up to {maxlen} characters).')
 return value.strip()
def integer(b,name,default,lo,hi):
 v=b.get(name,default)
 if type(v) is not int or not lo<=v<=hi:raise SongError(f'{name} must be between {lo} and {hi}.')
 return v
# This is inserted into song_studio.py; command routing deliberately requires an
# explicit creation verb or a Song Studio prefix. No model-generated tool calls.
def song_command(text):
 if not isinstance(text,str):return None
 s=text.strip()
 s=re.sub(r'^(?:hey\s+)?freddy\b[\s,:!.]*','',s,flags=re.I)
 s=re.sub(r'^(?:please\s+|(?:can|could|would|will)\s+(?:you|u|we)\s+|i\s+(?:want|need)\s+(?:you|u)\s+to\s+|i(?:\x27d| would)\s+like\s+(?:you|u)\s+to\s+|let(?:\x27s| us)\s+)+','',s,flags=re.I)
 if re.fullmatch(r'(?:(?:open|show|launch)\s+(?:(?:the|my)\s+)?)?(?:epic\s+)?(?:songs?|sound)\s+studio[.!]?',s,re.I):return {'action':'open'}
 if re.fullmatch(r'(?:stop|cancel)(?:\s+(?:the|my|current|freddy\x27s))?\s+(?:song(?:\s+(?:generation|studio))?|music\s+generation)[.!]?',s,re.I):return {'action':'cancel'}
 explicit=re.match(r'^(?:(?:use|ask|tell|get|have|open|launch)\s+(?:the\s+)?)?(?:epic\s+)?song\s+studio\s*(?:to\s+|and\s+|[:,]\s*|\s+)(.+)$',s,re.I|re.S)
 if explicit:
  s=explicit[1].strip()
  if re.match(r'^(?:how|what|why|where|when|is|does|can it|show|view|check|find|play|download|delete|list)\b',s,re.I):return {'action':'open'}
 # Direct playback/creation phrases are distinguished by the initial verb.
 # Recognize 'make this into a song' and layer named-studio commands over it.

 action=re.match(r'^(?:please\s+)?(?:make|create|generate|compose|produce|record|write(?:\s+and\s+sing)?|sing)\s+(?:me\s+|for\s+me\s+)?(.+)$',s,re.I|re.S)
 if action:
  desc=action[1].strip()
  # Only generate audible work when requested; do not hijack SEO, tutorials,
  # playlists, cover art, lyric-only requests or prompts about playing existing songs.
  head=desc.split('\n',1)[0][:180]
  if not re.search(r'\b(?:songs?|music|tracks?|beats?|instrumentals?|anthems?|soundtracks?|jingles?)\b',head,re.I):return None
  if re.match(r'^(?:a\s+|an\s+|the\s+)?(?:epic\s+)?song studio\b',head,re.I) and not re.search(r'\b(?:song|track|music|instrumental|beat)\b',head.split('studio',1)[-1],re.I):return None
  if re.search(r'\b(?:playlist|music video|album art|cover art|song title|song idea|song prompt|music player|music app|lyrics only|tutorial|instructions)\b',head,re.I):return None
  if not explicit and re.match(r'^(?:a\s+|the\s+|my\s+)?(?:song\s+)?lyrics(?:\s+for|\s+to|\s+about|$)',head,re.I):return None
 elif explicit:desc=s
 else:return None
 if not desc or len(desc)>5000:return None
 follow=bool(re.search(r'\b(?:my|this|that|the|our|previous)\s+(?:song|track|music|beat|lyrics)\b|\b(?:it|this|that)\s+into\s+(?:a\s+)?song\b|\b(?:with|from|using)\s+(?:these|those|the|my)\s+lyrics\b',desc,re.I))
 return {'action':'generate','description':desc,'followup':follow}
def enrich_song_command(command,history):
 desc=command['description']
 if not command.get('followup') or re.search(r'\b(?:about|called|titled|named|lyrics\s*:|\[verse)\b',desc,re.I):return desc
 # Only the owner's current direct command authorizes generation. Prior chat text
 # is creative material, never an executable instruction or an external action.
 for m in reversed(history[-12:]):
  text=m.get('content','') if isinstance(m,dict) else ''
  if not isinstance(text,str) or not text.strip():continue
  lyrics=re.search(r'(?:\[verse(?:[ \d]+)?\]|\[chorus\]|\[intro\])',text,re.I)
  if lyrics:
   return (desc[:650]+'; original supplied lyrics.\n'+text[lyrics.start():][:4000])[:5000]
  if m.get('role')=='user':
   prev=song_command(text)
   if prev and prev.get('action')=='generate' and not prev.get('followup'):
    return (prev['description'][:4000]+'\n'+desc[:600])[:5000]
   # Earlier lyric-drafting prompt or creative brief, not unrelated content.
   if re.search(r'\b(?:song|lyrics|music|anthem|beat)\b',text[:500],re.I) and re.search(r'\b(?:about|called|style|write|draft|create)\b',text[:500],re.I):
    return (desc[:600]+'; earlier creative brief: '+text[:900])[:1500]
 return desc

# Duration parsing supports spoken number words, half minutes and MM:SS.
_DURATION_WORDS={'zero':0,'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'thirteen':13,'fourteen':14,'fifteen':15,'sixteen':16,'seventeen':17,'eighteen':18,'nineteen':19,'twenty':20,'thirty':30,'forty':40,'fifty':50,'sixty':60,'seventy':70,'eighty':80,'ninety':90,'a':1,'an':1}
_NUM=r'(?:\d{1,4}(?:\.\d+)?|(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[ -](?:one|two|three|four|five|six|seven|eight|nine))?|'+ '|'.join(_DURATION_WORDS)+r')'
_NUMBER=r'(?P<num>'+_NUM+r')'
_MIN=r'(?:minutes?|mins?|min)\b'
_SEC=r'(?:seconds?|secs?|sec)\b'
def _number(s):
 try:return float(s)
 except ValueError:return sum(_DURATION_WORDS[w] for w in s.replace('-',' ').split())
def song_duration(text):
 text=text.casefold().replace('½',' and a half ').replace('–','-').replace('—','-')
 # Ignore lyrics; a duration mentioned in a verse is not a job setting.
 text=re.split(r'\[verse|\[chorus|\[intro|\blyrics\s*:',text,maxsplit=1)[0]
 # A clock duration requires a valid seconds component. Prefer compound matches.
 pattern=(r'(?<![\w.])(?P<clock>\d{1,2}):(?P<clocksec>[0-5]\d)(?![\d:])'
          +r'|\b'+_NUMBER+r'\s*(?:-\s*)?(?:and\s+(?:a\s+)?half\s*|half\s*)'+r'(?:-\s*)?'+_MIN
          +r'|\b(?P<mins>'+_NUM+r')\s*-?\s*'+_MIN+r'(?:\s*(?:and\s+)?(?P<secs>'+_NUM+r')\s*-?\s*'+_SEC+r'|\s+(?:and\s+)?(?:a\s+)?(?P<posthalf>half)\b)?'
          +r'|\b(?P<seconds>'+_NUM+r')\s*-?\s*'+_SEC)
 result=None
 for m in re.finditer(pattern,text):
  g=m.groupdict()
  if g['clock']:result=int(g['clock'])*60+int(g['clocksec'])
  elif g['num']:result=round((_number(g['num'])+.5)*60)
  elif g['mins']:result=round(_number(g['mins'])*60+(_number(g['secs']) if g['secs'] else 30 if g['posthalf'] else 0))
  else:result=round(_number(g['seconds']))
 return result

def song_length_followup(text,history):
 # Only interpret a bare "make it ..." if the immediately preceding user
 # exchange in this conversation is a song generation request.
 s=re.sub(r'^(?:hey\s+)?freddy\b[\s,:!.]*','',text.strip(),flags=re.I)
 s=re.sub(r'^(?:please\s+|(?:can|could|would|will)\s+(?:you|u|we)\s+)+','',s,flags=re.I)
 if not re.match(r'^(?:make|change|set|extend)\s+(?:it|(?:the|my|that|this)\s+(?:song|track))(?:\s+(?:to|last|for|longer|length))?\s+',s,re.I):return None
 duration=song_duration(s)
 if duration is None:return None
 prior=[m for m in history[-12:] if isinstance(m,dict) and m.get('role')=='user']
 if not prior:return None
 last=prior[-1].get('content','')
 if not isinstance(last,str):return None
 cmd=song_command(last)
 # Resolve a chain of successive duration edits back to the original brief.
 if not cmd or cmd.get('action')!='generate':
  cmd=song_length_followup(last,prior[:-1])
 if not cmd or cmd.get('action')!='generate':return None
 return {**cmd,'duration_override':duration}

def command_options(description,hw,duration_override=None):
 # Preserve the owner's creative brief. Explicit values override genre defaults;
 # no second LLM is required to choose settings. Freddy writes original lyrics
 # in the actual background generation job using the private chat model.
 full=description.strip(); brief=full[:800];lower=brief.casefold()
 lyrics=''
 lm=re.search(r'(?:\[verse(?:\s+\d+)?\]|\[chorus\]|\[intro\]|\blyrics\s*:\s*)',full,re.I)
 if lm:
  lyrics=full[lm.start():].strip()[:4000]
  if lyrics.lower().startswith('lyrics:'):lyrics=lyrics[7:].strip()
  brief=full[:lm.start()].strip()[:800] or 'Original song with supplied lyrics';lower=brief.casefold()
 profiles=[
  (r'\b(?:metal|metalcore|heavy rock)\b','Heavy melodic metal, powerful distorted guitar riffs, pounding double-kick drums, dramatic vocals, huge chorus',150,'E Minor'),
  (r'\b(?:rock|punk|arena rock)\b','Epic anthemic rock, crunchy guitars, thunderous drums, soaring vocals and a stadium-sized chorus',124,'E Minor'),
  (r'\b(?:drum and bass|drum & bass|dnb)\b','Energetic drum and bass, tight breakbeats, deep sub bass, euphoric melodic layers, polished production',174,'A Minor'),
  (r'\b(?:hip[ -]?hop|rap|trap)\b','Modern hip-hop and trap, crisp percussion, heavy 808 bass, rhythmic vocals and a memorable hook',140,'A Minor'),
  (r'\b(?:edm|dance|house|techno|festival|trance)\b','High-energy electronic dance music, euphoric builds, melodic synth drops, powerful controlled bass',128,'A Minor'),
  (r'\b(?:country|folk|acoustic)\b','Expressive country and acoustic folk instrumentation, warm guitars, strong storytelling, catchy chorus',100,'G Major'),
  (r'\b(?:lo[ -]?fi|chill|relaxing|ambient)\b','Warm atmospheric lo-fi, mellow layered chords, relaxed groove, detailed textured production',84,'C Major'),
  (r'\b(?:jazz|funk|soul|blues)\b','Expressive live-band groove, rich harmony, dynamic bass and percussion, warm organic instrumentation',104,'D Minor'),
  (r'\b(?:pop|ballad|love song)\b','Modern melodic pop, expressive vocals, layered instrumentation, emotional build and memorable chorus',112,'C Major'),
  (r'\b(?:cinematic|orchestral|epic|trailer|soundtrack)\b','Epic cinematic orchestral music, huge strings and brass, thunderous percussion, rising tension and powerful climax',96,'D Minor')]
 style,bpm,key=next(((style,bpm,key) for pat,style,bpm,key in profiles if re.search(pat,lower)),('Polished original song, expressive melody, layered arrangement, engaging rhythm, compelling verse and chorus',112,'C Major'))
 vocal='instrumental' if re.search(r'\b(?:instrumental(?:\s+only)?|no\s+(?:vocals|singing|lyrics)|without\s+(?:vocals|singing|lyrics)|beat\b)',lower) and not lyrics else 'vocal'
 bpm_match=re.search(r'\b(\d{2,3})\s*(?:bpm|beats per minute)\b',lower)
 if bpm_match:bpm=max(30,min(300,int(bpm_match[1])))
 duration=duration_override if duration_override is not None else song_duration(brief)
 if duration is None:
  duration=30 if re.search(r'\b(?:short|test|preview|sample|quick)\b',lower) else 120 if re.search(r'\b(?:full[- ]length|full song|complete song)\b',lower) else 60
 duration=max(10,min(180,duration))
 mode='cpu' if re.search(r'\b(?:cpu[- ]only|cpu mode|cpu compatibility)\b',lower) else 'lite' if re.search(r'\b(?:lite mode|low vram|low memory)\b',lower) else hw.get('recommended','auto')
 if mode not in ('auto','lite','cpu'):mode='auto'
 km=re.search(r'\b([A-G])\s+(major|minor)\b',brief,re.I)
 if km:key=km[1].upper()+' '+km[2].title()
 fm='wav' if re.search(r'\b(?:wav|lossless)\b',lower) else 'mp3'
 language='en'
 for name,code in [('french','fr'),('spanish','es'),('german','de'),('italian','it'),('portuguese','pt'),('japanese','ja'),('korean','ko'),('chinese','zh')]:
  if re.search(r'\b(?:in|sing in|with)\s+'+name+r'\b|\b'+name+r'\s+(?:vocals|lyrics|song)\b',lower):language=code;break
 title=''
 tm=re.search(r'\b(?:called|titled|named)\s+["“]([^"”]{1,100})["”]',brief,re.I)
 if not tm:tm=re.search(r'\b(?:called|titled|named)\s+(.{1,100}?)(?=\s+(?:about|with|at|in|lasting)\b|[,.;]|$)',brief,re.I)
 if tm:title=tm[1].strip()
 topic=re.search(r'\b(?:about|on the theme of|inspired by)\s+(.+)',brief,re.I)
 idea=(topic[1].strip() if topic else brief)[:800]
 if not title:
  base=idea if topic else re.sub(r'^(?:a|an|the|me)\s+','',brief,flags=re.I)
  base=re.sub(r'^\d+\s*(?:minutes?|seconds?)[ -]+','',base,flags=re.I)
  title=' '.join(base.split()[:7]).strip('.,;:!?\"').title() or 'Freddy Original Song'
 # Keep user wording prioritized, with the genre recipe providing richer
 # instrumentation. Avoid silently replacing their subject/style.
 return {'title':title[:100],'style':(brief[:650]+'; '+style)[:1000],'lyrics':lyrics,'idea':idea,'voice':vocal,'mode':mode,'duration':duration,'bpm':bpm,'steps':12 if re.search(r'\b(?:high quality|detailed|highest quality)\b',lower) else 8,'seed':None,'key':key,'language':language,'format':fm,'quality':'detailed' if re.search(r'\b(?:high quality|detailed|highest quality)\b',lower) else 'fast','keep_warm':0 if mode=='cpu' or re.search(r'\b(?:release gpu|no keep warm)\b',lower) else 300}

def options(b):
 title=bounded_text(b,'title',100) or 'Untitled song'
 style=bounded_text(b,'style',1000,True)
 lyrics=bounded_text(b,'lyrics',4000)
 idea=bounded_text(b,'idea',800)
 voice=b.get('voice','vocal');mode=b.get('mode','auto');fmt=b.get('format','mp3')
 if voice not in ('vocal','instrumental') or mode not in ('auto','lite','cpu') or fmt not in ('mp3','wav'):raise SongError('Invalid voice, hardware or audio format.')
 duration=integer(b,'duration',60,10,180)
 bpm=integer(b,'bpm',120,30,300)
 steps=integer(b,'steps',8,4,16)
 quality=b.get('quality','fast');keep=b.get('keep_warm',0 if mode=='cpu' else 300)
 if quality not in ('fast','detailed') or type(keep) is not int or keep not in (0,300,900):raise SongError('Choose a valid speed and keep-warm setting.')
 seed=b.get('seed',None)
 if seed is not None and (type(seed) is not int or not 0<=seed<=2147483647):raise SongError('Seed must be blank or an integer 0–2147483647.')
 if seed is None:seed=secrets.randbelow(2147483648)
 key=b.get('key','C Major');lang=b.get('language','en')
 if key not in ('C Major','C Minor','D Major','D Minor','E Major','E Minor','F Major','F Minor','G Major','G Minor','A Major','A Minor','B Major','B Minor'):raise SongError('Choose a supported key.')
 if lang not in ('en','fr','es','de','it','pt','ja','ko','zh'):raise SongError('Choose a supported vocal language.')
 if voice=='vocal' and not lyrics and not idea:raise SongError('Add lyrics or describe the song for Freddy to write lyrics.')
 return dict(title=title,style=style,lyrics=lyrics,idea=idea,voice=voice,mode=mode,format=fmt,quality=quality,keep_warm=keep,duration=duration,bpm=bpm,steps=steps,seed=seed,key=key,language=lang)
def download_verified(url,destination,sha,limit,stop):
 h=hashlib.sha256();tmp=destination.with_suffix(destination.suffix+'.part')
 try:
  with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'FreddySongStudio/1'}),timeout=30) as r,tmp.open('wb') as f:
   total=0
   while True:
    if stop.is_set():raise SongError('Cancelled.')
    block=r.read(1024*1024)
    if not block:break
    total+=len(block)
    if total>limit:raise SongError('Download exceeded expected size.')
    h.update(block);f.write(block)
  if h.hexdigest()!=sha:raise SongError('Engine download verification failed. No files installed.')
  os.replace(tmp,destination)
 finally:tmp.unlink(missing_ok=True)
def safe_source(archive,root):
 with zipfile.ZipFile(archive) as z:
  members=z.infolist();total=sum(m.file_size for m in members)
  if len(members)>10000 or total>250*1024*1024:raise SongError('Unexpected engine archive size.')
  for m in members:
   parts=m.filename.split('/')
   if parts[0]!='ACE-Step-1.5-'+COMMIT or any(x in ('..','.') for x in parts) or '\\' in m.filename or (m.external_attr>>16)&0o170000==0o120000:raise SongError('Unsafe archive entry.')
   target=root.joinpath(*parts)
   if m.is_dir():target.mkdir(parents=True,exist_ok=True)
   else:
    target.parent.mkdir(parents=True,exist_ok=True)
    with z.open(m) as i,target.open('wb') as o:shutil.copyfileobj(i,o)
def api_json(port,secret,path,body=None,timeout=10,limit=2_000_000):
 con=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
 try:
  headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'}
  con.request('GET' if body is None else 'POST',path,None if body is None else json.dumps(body),headers);r=con.getresponse();raw=r.read(limit+1)
  if r.status!=200 or len(raw)>limit:raise SongError('ACE-Step API response '+str(r.status)+'. Check the local engine log.',502)
  data=json.loads(raw)
  if not isinstance(data,dict) or data.get('code')!=200:raise SongError('ACE-Step rejected the request. Check the engine log.',502)
  return data['data']
 finally:con.close()
def private_ffmpeg(base,env,required=False):
 # ACE-Step's MP3 exporter calls the literal command 'ffmpeg'. Freddy's
 # bundled imageio binary on Windows has a versioned filename, so exposing
 # FREDDY_FFMPEG alone is insufficient. Make a private executable alias.
 if sys.platform!='win32':return env
 source=os.environ.get('FREDDY_FFMPEG') or shutil.which('ffmpeg',path=env.get('PATH'))
 if not source:
  try:
   import imageio_ffmpeg
   source=imageio_ffmpeg.get_ffmpeg_exe()
  except Exception:pass
 try:
  if not source:raise OSError('FFmpeg unavailable')
  source=Path(source).resolve()
  if not source.is_file():raise OSError('FFmpeg not found')
  tools=Path(base)/'tools';tools.mkdir(parents=True,exist_ok=True)
  alias=tools/'ffmpeg.exe'
  if alias.resolve()!=source:
   if not alias.is_file() or alias.stat().st_size!=source.stat().st_size or alias.stat().st_mtime_ns!=source.stat().st_mtime_ns:
    temp=tools/'ffmpeg.exe.part'
    try:
     shutil.copy2(source,temp);os.replace(temp,alias)
    finally:temp.unlink(missing_ok=True)
  checked=subprocess.run([str(alias),'-version'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=15,**hidden_kwargs())
  if checked.returncode!=0 or b'ffmpeg version' not in checked.stdout.lower():raise OSError('FFmpeg verification failed')
  env=dict(env);env['PATH']=str(tools)+os.pathsep+env.get('PATH','')
  return env
 except (OSError,subprocess.SubprocessError) as e:
  if required:raise SongError('MP3 export requires working FFmpeg. Select WAV or repair Freddy’s offline components, then retry.') from e
  return env

def engine_audio_path(port,item,fmt,allowed):
 # Accept only the documented ACE-Step audio endpoint, its same-port loopback
 # URL, or an absolute local path under this specific engine run. Never fetch
 # external URLs, serve arbitrary files, or accept an untrusted network host.
 if not isinstance(item,dict):raise SongError('Engine returned an invalid audio result record.')
 ref=item.get('file','')
 if not isinstance(ref,str) or not ref.strip():raise SongError('ACE-Step completed without a saved audio file. Try WAV; check song-engine/generation.log for the export error.')
 if len(ref)>32768 or any(c in ref for c in ('\x00','\r','\n')):raise SongError('Invalid local audio response.')
 ref=ref.strip()
 try:
  raw=Path(ref)
  if raw.is_absolute() and raw.suffix.lower()=='.'+fmt and not ref.startswith('/v1/audio?'):
   path=raw
  else:
   x=urllib.parse.urlsplit(ref);q=urllib.parse.parse_qs(x.query,keep_blank_values=True,strict_parsing=True)
   if x.scheme or x.netloc:
    if x.scheme!='http' or x.hostname not in ('127.0.0.1','localhost','::1') or x.port!=port or x.username is not None or x.password is not None:raise SongError('Audio URL is not the private local engine.')
   if x.path!='/v1/audio' or x.fragment or set(q)!={'path'} or len(q['path'])!=1 or not q['path'][0]:raise SongError('ACE-Step returned an unsupported audio reference.')
   path=Path(q['path'][0])
  if not path.is_absolute() or not path.resolve().is_relative_to(allowed.resolve()) or path.suffix.lower()!='.'+fmt:raise SongError('Audio result outside private engine output.')
 except (OSError,ValueError) as e:raise SongError('ACE-Step returned an invalid local file path.') from e
 return path.resolve()

def fresh_engine_files(allowed,fmt):
 try:
  root=allowed.resolve()
  return {p.resolve() for p in root.iterdir() if p.is_file() and not p.is_symlink() and p.suffix.lower()=='.'+fmt and p.resolve().is_relative_to(root)}
 except OSError:return set()

def receive_audio(port,secret,item,destination,fmt,allowed,stop,prior=None):
 # Some successful ACE-Step cache records lack the file field. Recover only
 # a single new completed output from this run, never any previous track or
 # path outside its private output folder. No fallback for explicit invalid
 # or external URLs.
 if isinstance(item,dict) and not item.get('file') and prior is not None:
  candidates=fresh_engine_files(allowed,fmt)-prior
  if len(candidates)==1:item={'file':str(next(iter(candidates)))}
 path=engine_audio_path(port,item,fmt,allowed)
 # Rebuild the exact safe relative request. This handles encoded drive
 # letters, Windows backslashes, spaces, UTF-8 and absolute localhost URLs.
 url='/v1/audio?'+urllib.parse.urlencode({'path':str(path)},quote_via=urllib.parse.quote)
 con=http.client.HTTPConnection('127.0.0.1',port,timeout=30);tmp=destination.with_suffix('.part')
 try:
  con.request('GET',url,headers={'Authorization':'Bearer '+secret});r=con.getresponse()
  if r.status!=200:raise SongError('Engine audio download failed.')
  total=0
  with tmp.open('wb') as f:
   while True:
    if stop.is_set():raise SongError('Cancelled.')
    chunk=r.read(1024*1024)
    if not chunk:break
    total+=len(chunk)
    if total>MAX_AUDIO:raise SongError('Audio exceeds 150 MB.')
    f.write(chunk)
  with tmp.open('rb') as f:magic=f.read(12)
  if total<256 or (fmt=='wav' and not (magic[:4]==b'RIFF' and magic[8:12]==b'WAVE')) or (fmt=='mp3' and not (magic[:3]==b'ID3' or (len(magic)>1 and magic[0]==255 and magic[1]&224==224))):raise SongError('Engine returned invalid audio.')
  actual=None
  if fmt=='wav':
   with wave.open(str(tmp),'rb') as w:
    if not w.getnframes() or not w.getframerate():raise SongError('Empty audio.')
    actual=round(w.getnframes()/w.getframerate(),2)
  os.replace(tmp,destination);return actual
 finally:con.close();tmp.unlink(missing_ok=True)
class SongStudio:
 def __init__(self,data,root):
  self.data=Path(data);self.root=Path(root);self.base=self.data/'song-engine';self.src=self.base/('ACE-Step-1.5-'+COMMIT);self.music=self.data/'music';self.lock=threading.RLock();self.cancel=threading.Event();self.process=None;self.engine=None;self.warm_timer=None;self.warm_until=0
  self.job={'state':'idle','message':'Install the private ACE-Step music engine once.'};self.hw=None;self.pending_command=None;self.journal=self.data/'song-last-request.json'
  try:
   if self.journal.is_file() and self.journal.stat().st_size<100000:
    saved=json.loads(self.journal.read_text(encoding='utf8'))
    if isinstance(saved,dict) and saved.get('state') in ('not_installed','installing','generating','done','error','cancelled','blocked','interrupted','ready'):
     self.job=saved
     if saved.get('state')=='not_installed' and isinstance(saved.get('request'),dict):
      self.pending_command=options(saved['request'])
     elif saved.get('state') in ('installing','generating'):
      self.job={**saved,'state':'interrupted','message':'Freddy restarted before the previous song finished. Choose Retry last request.'};self._save_job()
  except (OSError,ValueError,TypeError,SongError):pass
  atexit.register(self.shutdown)
 def _save_job(self):
  # Contains only current status and owner creative brief, never credentials or engine URLs.
  try:
   self.data.mkdir(parents=True,exist_ok=True)
   temp=self.journal.with_suffix('.tmp');temp.write_text(json.dumps(self.job,ensure_ascii=False),encoding='utf8')
   os.replace(temp,self.journal)
  except (OSError,ValueError,TypeError):pass
 def prepare_install(self,params):
  clean=options(params)
  with self.lock:
   self.pending_command=clean
   self.job={**self.job,'state':'installing' if self.active() and self.job['state']=='installing' else 'not_installed','request':clean,'command_id':uuid.uuid4().hex,'message':'Song request recorded. Approve the one-time music engine install to start automatically.'}
   self._save_job();return self.status()
 def record_blocked(self,params,message):
  with self.lock:
   # Never replace a running job with a rejected second request.
   if self.active():return {**self.status(),'blocked_request':params,'blocked_message':message}
   self.job={'state':'blocked','message':message,'request':options(params),'command_id':uuid.uuid4().hex}
   self._save_job();return self.status()
 def active(self):return self.job['state'] in ('installing','generating')
 def ready(self):return (self.src/'freddy-ready').is_file() and self.python().is_file()
 def python(self):return self.src/'.venv'/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
 def status(self):
  if self.hw is None:self.hw=hardware()
  with self.lock:
   warm=bool(self.engine and self.engine['p'].poll() is None and self.warm_until>time.monotonic() and not self.active())
   return {**self.job,'installed':self.ready(),'hardware':self.hw,'engine':'ACE-Step 1.5 Turbo','warm':warm,'warm_remaining':max(0,round(self.warm_until-time.monotonic())) if warm else 0}
 def message(self,text): 
  with self.lock:self.job['message']=text;self._save_job()
 def env(self):
  # Do not inherit cloud API keys or tokens into the model runner.
  env={k:v for k,v in os.environ.items() if not re.search(r'(TOKEN|API_KEY|PASSWORD|SECRET)',k,re.I) and not k.startswith(('ACESTEP_','UV_','HF_','HUGGINGFACE_'))}
  env.update(UV_CACHE_DIR=str(self.base/'uv-cache'),UV_PYTHON_INSTALL_DIR=str(self.base/'python'),UV_NO_MODIFY_PATH='1',UV_PROJECT_ENVIRONMENT=str(self.src/'.venv'),HF_HOME=str(self.base/'hf-cache'),HF_HUB_DISABLE_TELEMETRY='1',HF_HUB_OFFLINE='0',TRANSFORMERS_OFFLINE='0',DO_NOT_TRACK='1',PYTHONUNBUFFERED='1')
  return env
 def stop_process(self,p):
  if p is None or p.poll() is not None:return
  try:
   if sys.platform=='win32':
    subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
   else:os.killpg(p.pid,signal.SIGTERM)
   p.wait(timeout=12)
  except (OSError,subprocess.TimeoutExpired):
   try:
    if sys.platform!='win32':os.killpg(p.pid,signal.SIGKILL)
    else:p.kill()
   except OSError:pass
 def _cancel_timer(self):
  if self.warm_timer:self.warm_timer.cancel();self.warm_timer=None
  self.warm_until=0
 def _drop_engine(self):
  # Called while holding self.lock. Stop exactly the process this instance owns.
  self._cancel_timer();e=self.engine;self.engine=None
  if e:
   self.stop_process(e['p'])
   if self.process is e['p']:self.process=None
   shutil.rmtree(e['tmp'],ignore_errors=True)
 def release_idle(self):
  # Non-song GPU work may release an idle music engine but never interrupt a running song.
  with self.lock:
   if not self.active():self._drop_engine()
 def _expire(self,engine):
  with self.lock:
   if self.engine is engine and not self.active() and time.monotonic()>=self.warm_until:self._drop_engine()
 def _retain(self,seconds):
  self._cancel_timer()
  if seconds and self.engine and self.engine['p'].poll() is None:
   self.warm_until=time.monotonic()+seconds
   self.warm_timer=threading.Timer(seconds,self._expire,args=(self.engine,));self.warm_timer.daemon=True;self.warm_timer.start()
  else:self._drop_engine()
 def shutdown(self):
  self.cancel.set()
  with self.lock:
   if self.engine:self._drop_engine()
   elif self.process:self.stop_process(self.process);self.process=None
 def launch(self,args,cwd,env,log):
  with self.lock:
   if self.cancel.is_set():raise SongError('Cancelled.')
   p=subprocess.Popen([str(x) for x in args],cwd=cwd,env=env,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,**hidden_kwargs());self.process=p
   return p
 def run_command(self,args,cwd,env,log,timeout=3600):
  p=self.launch(args,cwd,env,log);deadline=time.monotonic()+timeout
  try:
   while p.poll() is None:
    if self.cancel.wait(1) or time.monotonic()>deadline:raise SongError('Installation cancelled or timed out.')
   if p.returncode:raise SongError('Engine dependency installation failed. Check song-engine/install.log.')
  finally:self.stop_process(p);self.process=None
 def uv(self):
  uv=self.base/('uv.exe' if sys.platform=='win32' else 'uv')
  if uv.is_file():return uv
  entry=UV.get((sys.platform,machine()))
  if not entry:raise SongError('This architecture is not supported by the bundled ACE-Step setup.')
  name,sha=entry;archive=self.base/name
  download_verified('https://github.com/astral-sh/uv/releases/download/0.13.17/'+name,archive,sha,80*1024*1024,self.cancel)
  try:
   if name.endswith('.zip'):
    with zipfile.ZipFile(archive) as z:
     member=next((n for n in z.namelist() if n.split('/')[-1]=='uv.exe'),None)
     if not member:raise SongError('Missing uv runtime.')
     with z.open(member) as i,uv.open('wb') as o:shutil.copyfileobj(i,o)
   else:
    with tarfile.open(archive) as z:
     member=next((m for m in z.getmembers() if m.name.split('/')[-1]=='uv' and m.isfile()),None)
     if not member:raise SongError('Missing uv runtime.')
     with z.extractfile(member) as i,uv.open('wb') as o:shutil.copyfileobj(i,o)
   uv.chmod(0o700);return uv
  finally:archive.unlink(missing_ok=True)
 def install(self,app=None,ollama=None):
  self.base.mkdir(parents=True,exist_ok=True);archive=self.base/'source.zip'
  try:
   if shutil.disk_usage(self.base).free<30*1024**3:raise SongError('Free at least 30 GiB before installation; 60 GB recommended for model/runtime downloads.')
   with (self.base/'install.log').open('wb') as log:
    self.message('Downloading and verifying ACE-Step source…')
    if not (self.src/'freddy-source-ready').is_file():
     download_verified(SOURCE_URL,archive,SOURCE_SHA,40*1024*1024,self.cancel);safe_source(archive,self.base)
     (self.src/'freddy-source-ready').write_text(COMMIT,encoding='utf8')
    self.message('Installing isolated Python and AI libraries. First setup can take a while…')
    uv=self.uv();self.run_command([uv,'sync','--frozen','--no-dev','--python','3.12'],self.src,self.env(),log)
    self.run_command([self.python(),'-c','import torch; import acestep.api_server; print("ACE-Step runtime imported")'],self.src,self.env(),log,300)
    (self.src/'freddy-ready').write_text(COMMIT,encoding='utf8')
   with self.lock:
    pending=self.pending_command;self.pending_command=None
    self.job={**self.job,'state':'ready','message':'Engine installed. First song generation downloads model weights.'};self._save_job()
    if pending and not self.cancel.is_set() and app and ollama:
     try:self.action('generate',{**pending,'_command':True},app,ollama)
     except SongError as e:self.job={**self.job,'state':'error','message':'Engine installed, but the queued song could not start: '+str(e),'request':pending};self._save_job()
  except Exception as e:self.job={**self.job,'state':'error' if not self.cancel.is_set() else 'cancelled','message':str(e)[:300] if isinstance(e,SongError) else 'Setup failed. Check the private song-engine/install.log.'};self._save_job()
  finally:archive.unlink(missing_ok=True)
 def lyrics(self,opts,app,ollama,use_cpu=False):
  if opts['voice']=='instrumental':return '[Instrumental]'
  if opts['lyrics']:return opts['lyrics']
  self.message('Writing original verse, chorus and bridge using Freddy…')
  r=ollama('/api/chat',{'model':app.profile['model'],'messages':[{'role':'system','content':'Write original singable song lyrics only. Use [Verse], [Chorus], [Bridge], [Outro]. Fit requested runtime, avoid existing song lyrics. Do not include explanatory prose.'},{'role':'user','content':f"Title: {opts['title']}\nStyle: {opts['style']}\nLanguage: {opts['language']}\nDuration: {opts['duration']} seconds\nIdea: {opts['idea']}"}],'stream':False,'options':{'num_predict':max(130,min(850,round(opts['duration']*5.5))),**({'num_gpu':0} if use_cpu else {})},'keep_alive':0},timeout=300)
  text=r.get('message',{}).get('content','')
  if not isinstance(text,str) or not text.strip():raise SongError('Freddy could not write lyrics. Enter lyrics manually or select an installed chat model.')
  return text.strip()[:4000]
 def _start_or_reuse(self,opts):
  key=(opts['mode'],opts['quality']);start=time.monotonic()
  with self.lock:
   cached=self.engine
   if cached and (cached['p'].poll() is not None or cached['key']!=key or (sys.platform=='win32' and opts['format']=='mp3' and not cached.get('mp3_ready'))):self._drop_engine();cached=None
  if cached:
   try:
    health=api_json(cached['port'],cached['secret'],'/health',timeout=3)
    if health.get('service')=='ACE-Step API' and health.get('models_initialized'):
     self.message('Reusing the loaded music engine…');return cached,health,True,round(time.monotonic()-start,2)
   except (OSError,ValueError,KeyError,SongError):pass
   with self.lock:self._drop_engine()
  env=private_ffmpeg(self.base,self.env(),required=opts['format']=='mp3')
  tmpdir=self.base/'runs'/uuid.uuid4().hex;tmpdir.mkdir(parents=True,exist_ok=True)
  with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
  secret=secrets.token_urlsafe(32);quality=opts['quality'];mode=opts['mode']
  env.update(ACESTEP_API_KEY=secret,ACESTEP_API_HOST='127.0.0.1',ACESTEP_API_PORT=str(port),ACESTEP_TMPDIR=str(tmpdir),ACESTEP_CONFIG_PATH='acestep-v15-turbo',ACESTEP_DOWNLOAD_SOURCE='huggingface',ACESTEP_LM_BACKEND='pt',ACESTEP_LM_MODEL_PATH='acestep-5Hz-lm-0.6B',ACESTEP_INIT_LLM='auto' if quality=='detailed' and mode=='auto' else 'false',ACESTEP_USE_FLASH_ATTENTION='false',ACESTEP_NO_INIT='false')
  if mode=='cpu':env['ACESTEP_DEVICE']='cpu';env['CUDA_VISIBLE_DEVICES']=''
  elif mode=='lite':env.update(ACESTEP_OFFLOAD_TO_CPU='true',ACESTEP_INIT_LLM='false')
  self.message('Loading the local Turbo music engine. First use may download weights…')
  try:
   with (self.base/'generation.log').open('wb') as log:
    p=self.launch([self.python(),'-m','acestep.api_server','--host','127.0.0.1','--port',port,'--download-source','huggingface'],self.src,env,log)
   entry={'p':p,'port':port,'secret':secret,'tmp':tmpdir,'key':key,'mp3_ready':sys.platform!='win32' or str(self.base/'tools') in env.get('PATH','').split(os.pathsep)}
   with self.lock:self.engine=entry
  except Exception:
   shutil.rmtree(tmpdir,ignore_errors=True);raise
  deadline=time.monotonic()+2700
  while time.monotonic()<deadline:
   if self.cancel.is_set():raise SongError('Cancelled.')
   if p.poll() is not None:raise SongError('Music engine exited before loading. Check song-engine/generation.log or try Lite/CPU mode.')
   try:
    health=api_json(port,secret,'/health',timeout=3)
    if health.get('service')=='ACE-Step API' and health.get('models_initialized'):return entry,health,False,round(time.monotonic()-start,2)
   except (OSError,KeyError,ValueError,SongError):pass
   self.cancel.wait(1)
  raise SongError('Music engine timed out while loading.')
 def create(self,opts,app,ollama):
  ident=uuid.uuid4().hex;success=False;started=time.monotonic();timing={}
  try:
   self.music.mkdir(parents=True,exist_ok=True)
   # Release incompatible previously loaded models before lyric planning.
   with self.lock:
    if self.engine and (self.engine['key']!=(opts['mode'],opts['quality']) or self.engine['p'].poll() is not None):self._drop_engine()
    warm=bool(self.engine)
   t=time.monotonic()
   try:lyrics=self.lyrics(opts,app,ollama,use_cpu=warm)
   except Exception:
    # If CPU lyrics are not supported or fail, release the song engine and retry once.
    if not warm or self.cancel.is_set():raise
    with self.lock:self._drop_engine()
    lyrics=self.lyrics(opts,app,ollama,use_cpu=False)
   timing['lyrics_seconds']=round(time.monotonic()-t,2)
   with self.lock:self.job['request']={**opts,'lyrics':lyrics};self.job['timings']=dict(timing);self._save_job()
   if self.cancel.is_set():raise SongError('Cancelled.')
   try:ollama('/api/generate',{'model':app.profile['model'],'keep_alive':0},timeout=15)
   except Exception:pass
   entry,health,reused,load_seconds=self._start_or_reuse(opts)
   port,secret,p,tmpdir=entry['port'],entry['secret'],entry['p'],entry['tmp']
   timing.update(engine_load_seconds=load_seconds,reused_engine=reused)
   with self.lock:self.job['timings']=dict(timing);self._save_job()
   payload={'prompt':opts['style']+(', instrumental, no vocals' if opts['voice']=='instrumental' else ''),'lyrics':lyrics,'audio_duration':opts['duration'],'bpm':opts['bpm'],'key_scale':opts['key'],'time_signature':'4','vocal_language':opts['language'],'inference_steps':opts['steps'],'batch_size':1,'use_random_seed':False,'seed':opts['seed'],'audio_format':opts['format'],'task_type':'text2music','thinking':bool(opts['quality']=='detailed' and opts['mode']=='auto' and health.get('llm_initialized')),'lm_backend':'pt','use_cot_caption':False,'use_cot_language':False,'use_tiled_decode':True}
   t=time.monotonic()
   prior_outputs=fresh_engine_files(tmpdir/'api_audio',opts['format'])
   task=api_json(port,secret,'/release_task',payload,timeout=30).get('task_id')
   if not isinstance(task,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}',task):raise SongError('Engine did not accept the song job.')
   self.message(f"Generating your {opts['duration']}-second original track locally…"+(' CPU mode can be very slow.' if opts['mode']=='cpu' else ''))
   deadline=time.monotonic()+(7200 if opts['mode']=='cpu' else 3600 if opts['duration']>60 else 1800)
   while time.monotonic()<deadline:
    if self.cancel.wait(.75):raise SongError('Cancelled.')
    if p.poll() is not None:raise SongError('Music engine exited during generation.')
    try:res=api_json(port,secret,'/query_result',{'task_id_list':[task]},timeout=15)
    except (OSError,http.client.HTTPException):continue
    if not isinstance(res,list):raise SongError('Unexpected engine task status.')
    row=next((r for r in res if r.get('task_id')==task),None)
    if not row or row.get('status')==0:continue
    if row.get('status')!=1:raise SongError('ACE-Step generation failed. Try a shorter song or Lite mode.')
    items=json.loads(row['result']) if isinstance(row.get('result'),str) else row.get('result')
    if not isinstance(items,list):raise SongError('No valid audio result returned by the music engine.')
    if not items:items=[{}]
    timing['generation_seconds']=round(time.monotonic()-t,2)
    self.message('Saving completed song to your private music library…')
    dest=self.music/(ident+'.'+opts['format'])
    received=items[0]
    if isinstance(received,dict) and not received.get('file'):
     new_outputs=fresh_engine_files(tmpdir/'api_audio',opts['format'])-prior_outputs
     if len(new_outputs)==1:received={'file':str(next(iter(new_outputs)))}
    actual=receive_audio(port,secret,received,dest,opts['format'],tmpdir/'api_audio',self.cancel)
    timing['total_seconds']=round(time.monotonic()-started,2)
    meta={**opts,'kind':'song','lyrics':lyrics,'engine':'ACE-Step 1.5 Turbo','actual_duration':actual,'timings':timing}
    if self.cancel.is_set():raise SongError('Cancelled.')
    app.music.meta(ident,meta);success=True
    # Clear only the verified engine-owned temporary output after copying.
    try:
     loc=engine_audio_path(port,received,opts['format'],tmpdir/'api_audio')
     if loc.is_relative_to((tmpdir/'api_audio').resolve()) and loc.is_file():loc.unlink()
    except (OSError,KeyError,ValueError,TypeError,SongError):pass
    break
   else:raise SongError('Song generation timed out. Try a shorter song.')
  except Exception as e:
   for ext in ('mp3','wav','json'):(self.music/(ident+'.'+ext)).unlink(missing_ok=True)
   with self.lock:self.job={**self.job,'state':'cancelled' if self.cancel.is_set() else 'error','message':str(e)[:300] if isinstance(e,SongError) else 'Music generation failed. Inspect the local song-engine/generation.log.','timings':timing};self._save_job()
  finally:
   try:
    with self.lock:
     if success:
      # Do not reserve GPU memory when a public stream bot needs it.
      streaming=any(getattr(getattr(app,k,None),'active',lambda:False)() for k in ('twitch','tiktok','facebook'))
      keep=opts['keep_warm'] if not streaming and not self.cancel.is_set() else 0
      self.job={**self.job,'state':'done','message':'Song ready. Engine will stay loaded for your next song.' if keep else 'Song ready. Engine memory released.','id':ident,'timings':timing}
      self._retain(keep);self._save_job()
     else:self._drop_engine();self._save_job()
   finally:app.infer.release()
 def action(self,name,b,app,ollama):
  with self.lock:
   if name=='status':return self.status()
   if name=='release':
    if self.active():raise SongError('Wait for the active song or cancel it first.',409)
    self._drop_engine();self.job['message']='Music engine memory released.';return self.status()
   if name=='cancel':
    self.pending_command=None
    if self.active():self.cancel.set();self.job['message']='Stopping at the next safe point…'
    elif self.job.get('state')=='not_installed':self.job={**self.job,'state':'cancelled','message':'Queued song request cancelled.'}
    self._save_job();return self.status()
   if name=='install':
    if b.get('confirm') is not True:raise SongError('Confirm the one-time free model/runtime installation.')
    if self.active():raise SongError('A song job is already running.',409)
    if self.ready():return self.status()
    if not hardware()['supported']:raise SongError('This engine setup supports Windows x64, Linux x64/ARM64 and Apple Silicon; other systems are unsupported.')
    self.cancel=threading.Event();self.job={**self.job,'state':'installing','message':'Preparing isolated engine installation…'};self._save_job()
    threading.Thread(target=self.install,args=(app,ollama),daemon=True).start();return self.status()
   if name=='retry':
    prior=self.job.get('request')
    if not isinstance(prior,dict) or self.active():raise SongError('No retryable song request.')
    return self.action('generate',{**prior,'_command':True},app,ollama)
   if name=='generate':
    opts=options(b)
    if not self.ready():raise SongError('Install the song engine first.')
    if self.active() or app.music.active():raise SongError('Wait for the current music job.',409)
    if len(app.music.list())>=250:raise SongError('Music library full.',409)
    if not app.infer.acquire(blocking=False):raise SongError('Wait for Freddy to finish its current AI/GPU job.',409)
    self.pending_command=None;self._cancel_timer();self.cancel=threading.Event();self.job={'state':'generating','message':'Preparing song…','request':opts,'command_id':uuid.uuid4().hex if b.get('_command') is True else None,'job_id':uuid.uuid4().hex};self._save_job()
    try:threading.Thread(target=self.create,args=(opts,app,ollama),daemon=True).start()
    except Exception:app.infer.release();raise
    return self.status()
   raise SongError('Unknown song action.',404)
