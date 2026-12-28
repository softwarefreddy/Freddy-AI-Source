"""Free, dependency-free deterministic original procedural beat synthesis and MIDI export."""
import array, math, random, secrets, struct, wave, json, os, re, uuid, time, threading
from pathlib import Path
SR=32000; TAU=2*math.pi
STYLES={'hiphop':(92,0.06,'minor'),'trap':(140,0.01,'minor'),'house':(124,0.0,'minor'),'lofi':(80,0.10,'minor'),'pop':(112,0.02,'major'),'cinematic':(88,0.02,'minor'),'dnb':(174,0.015,'minor'),'funk':(108,0.06,'major')}
KEYS={'C':0,'C#':1,'D':2,'D#':3,'E':4,'F':5,'F#':6,'G':7,'G#':8,'A':9,'A#':10,'B':11}
class MusicError(Exception):
 def __init__(self,msg,status=400):super().__init__(msg);self.status=status

def settings(b):
 style=b.get('style','hiphop'); key=b.get('key','A');mode=b.get('mode','minor');title=b.get('title','Untitled beat');seed=b.get('seed','')
 if style not in STYLES or key not in KEYS or mode not in ('major','minor'):raise MusicError('Choose a valid style, key and scale.')
 if not isinstance(title,str) or not title.strip() or len(title)>100:raise MusicError('Enter a title of 1–100 characters.')
 try:bpm=int(b.get('bpm',STYLES[style][0]));bars=int(b.get('bars',8));seed=int(seed) if seed not in ('',None) else secrets.randbelow(2**31)
 except (TypeError,ValueError):raise MusicError('Tempo, bars and seed must be whole numbers.')
 if not 60<=bpm<=190 or bars not in (4,8,16,32) or not 0<=seed<2**31:raise MusicError('Tempo 60–190, bars 4/8/16/32, seed 0–2147483647.')
 return dict(style=style,key=key,mode=mode,title=title.strip(),bpm=bpm,bars=bars,seed=seed)

def render(opts,wav_path,mid_path):
 rnd=random.Random(opts['seed']); style=opts['style'];bpm=opts['bpm'];beat=60/bpm;bars=opts['bars'];swing=STYLES[style][1];root=48+KEYS[opts['key']];scale=(0,2,3,5,7,8,10) if opts['mode']=='minor' else (0,2,4,5,7,9,11)
 progress=rnd.choice([(0,5,3,4),(0,3,5,4),(0,6,5,3),(0,4,5,3)]) if opts['mode']=='minor' else rnd.choice([(0,4,5,3),(0,5,3,4),(0,3,4,0),(5,3,0,4)])
 motif=[rnd.choice([0,2,4,6,7,9]) for _ in range(8)]; total=bars*4*beat; n=round(SR*(total+0.55)); left=array.array('f',[0])*n;right=array.array('f',[0])*n;events=[];cache={}
 def note(deg,base):return base+scale[deg%7]+12*(deg//7)
 def voice(kind,pitch,dur):
  k=(kind,pitch,round(dur*SR));
  if k in cache:return cache[k]
  count=max(1,k[2]);f=440*2**((pitch-69)/12);s=array.array('f');phase=0.;noise=random.Random(opts['seed']+pitch*101+count)
  for i in range(count):
   t=i/SR
   if kind=='kick':v=math.sin(TAU*(48*t+45*(1-math.exp(-t*23))/23))*math.exp(-t*11)*min(1,t*350)
   elif kind=='snare':v=(noise.uniform(-1,1)*.76+.22*math.sin(TAU*175*t))*math.exp(-t*16)*min(1,t*500)
   elif kind in ('hat','openhat'):v=(noise.uniform(-1,1)-noise.uniform(-1,1))*.55*math.exp(-t*(48 if kind=='hat' else 15))*min(1,t*700)
   else:
    env=min(1,t/(.024 if kind=='pad' else .007),max(0,(dur-t)/(.13 if kind=='pad' else .045)))
    if kind=='bass':v=(math.sin(TAU*f*t)+.22*math.sin(TAU*2*f*t))*env*.80
    elif kind=='pad':v=(math.sin(TAU*f*t)+.35*math.sin(TAU*(f*2.002)*t)+.12*math.sin(TAU*f*3*t))*env*.65
    else:v=(math.sin(TAU*f*t)+.35*math.sin(TAU*f*2*t)*math.exp(-t*5))*math.exp(-t*2.8)*env*.7
   s.append(v)
  cache[k]=s;return s
 def hit(kind,pitch,at,duration,vol,pan,channel):
  start=round(at*SR);a=voice(kind,pitch,duration);lg=vol*math.sqrt((1-pan)/2);rg=vol*math.sqrt((1+pan)/2)
  for j,v in enumerate(a):
   if start+j>=n:break
   left[start+j]+=v*lg;right[start+j]+=v*rg
  tick=round(at/beat*480);end=tick+max(24,round(duration/beat*480));velocity=max(1,min(127,round(vol*130)))
  events.extend([(tick,1,bytes((0x90|channel,pitch,velocity))),(end,0,bytes((0x80|channel,pitch,0)))])
 for bar in range(bars):
  b=bar*4*beat;deg=progress[bar%4];chord=[note(deg+j,root) for j in (0,2,4)];
  if style in ('house','pop'):kicks=[0,4,8,12]
  elif style=='dnb':kicks=[0,9,10] if bar%2 else [0,10]
  elif style=='trap':kicks=[0,6,10,14] if bar%2 else [0,7,10]
  elif style=='cinematic':kicks=[0,8] if bar%2 else [0,6,12]
  else:kicks=rnd.choice([[0,6,10],[0,3,8,14],[0,7,10,12]])
  snares=[4,12] if style not in ('trap','cinematic') else ([8] if style=='trap' else [8,14])
  for step in kicks:hit('kick',36,b+step*beat/4,.34,.80,0,9)
  for step in snares:hit('snare',38,b+step*beat/4,.22,.44,0,9)
  for step in range(0,16,1 if style in ('trap','dnb') else 2):
   if step%2 and rnd.random()<.38:continue
   hit('hat',42,b+step*beat/4+(swing*beat if step%2 else 0),.075,rnd.uniform(.09,.20),rnd.uniform(-.35,.35),9)
  if bar%4==3:hit('openhat',46,b+3.5*beat,.26,.22,.45,9)
  basssteps=([0,4,8,12] if style in ('house','dnb','pop') else [0,6,10,14])
  for ii,step in enumerate(basssteps):
   pitch=chord[0]-12+(7 if ii==3 and bar%2 else 0);hit('bass',pitch,b+step*beat/4,beat*(.60 if style not in ('trap','cinematic') else .88),.37,0,0)
  for ii,p in enumerate(chord):hit('pad',p,b+.04*ii,beat*3.6,.11,(-.4,0,.4)[ii],1)
  if bar>0 or bars==4:
   for step in (0,3,6,8,11,14):
    if rnd.random()<(.18 if style!='cinematic' else .38):continue
    p=note(motif[(step//2+bar%2)%len(motif)]+deg,root+12);hit('lead',p,b+step*beat/4+swing*beat*(step%2),beat*.48,.16,rnd.uniform(-.4,.4),2)
 # Normalize peak with gentle fade and no clipping. 16-bit PCM stereo.
 peak=max(max(abs(x) for x in left),max(abs(x) for x in right),.01);gain=min(1.4,.91/peak);pcm=array.array('h');fade=round(.14*SR)
 for i in range(n):
  env=min(1,(n-i)/fade,i/128);pcm.extend((int(max(-32767,min(32767,left[i]*gain*env*32767))),int(max(-32767,min(32767,right[i]*gain*env*32767)))))
 import sys
 if sys.byteorder!='little':pcm.byteswap()
 with wave.open(str(wav_path),'wb') as w:w.setnchannels(2);w.setsampwidth(2);w.setframerate(SR);w.writeframes(pcm.tobytes())
 def vlq(x):
  out=[x&127];x>>=7
  while x:out.insert(0,128|(x&127));x>>=7
  return bytes(out)
 tempo=round(60_000_000/bpm);track=bytearray(b'\x00\xff\x51\x03'+tempo.to_bytes(3,'big')+b'\x00\xc0\x26\x00\xc1\x59\x00\xc2\x51');last=0
 for t,_,data in sorted(events,key=lambda x:(x[0],x[1])):track+=vlq(t-last)+data;last=t
 track+=b'\x00\xff\x2f\x00';Path(mid_path).write_bytes(b'MThd'+struct.pack('>IHHH',6,0,1,480)+b'MTrk'+struct.pack('>I',len(track))+track)
 return round(n/SR,2)

class Studio:
 def __init__(self,data):self.dir=Path(data)/'music';self.dir.mkdir(exist_ok=True,parents=True);self.lock=threading.RLock();self.jobs={}
 def active(self):return any(x.get('status')=='running' for x in self.jobs.values())
 def list(self):
  rows=[]
  for p in self.dir.glob('*.json'):
   try:
    if p.is_symlink() or not re.fullmatch(r'[a-f0-9]{32}',p.stem):continue
    m=json.loads(p.read_text(encoding='utf-8'));ext=('wav' if m['kind']=='beat' else m.get('format') if m['kind'] in ('song','source','mashup') else 'txt');
    if ext not in ('wav','mp3','txt'):continue
    f=p.with_suffix('.'+ext)
    if f.is_symlink() or not f.is_file():continue
    rows.append({**m,'id':p.stem,'bytes':f.stat().st_size,'modified':f.stat().st_mtime})
   except (OSError,ValueError,KeyError):pass
  return sorted(rows,key=lambda m:m['modified'],reverse=True)
 def start(self,b):
  opts=settings(b)
  with self.lock:
   if self.active():raise MusicError('A beat is already rendering.',409)
   if len(self.list())>=250:raise MusicError('Music library full. Delete a saved track.',409)
   ident=uuid.uuid4().hex;self.jobs[ident]={'status':'running','id':ident}
  def run():
   try:
    w=self.dir/(ident+'.wav');m=self.dir/(ident+'.mid');duration=render(opts,w,m);meta={**opts,'kind':'beat','duration':duration,'title':opts['title']};self.meta(ident,meta);self.jobs[ident]={'status':'done','id':ident}
   except Exception as e:
    for ext in ('.wav','.mid','.json'):(self.dir/(ident+ext)).unlink(missing_ok=True)
    self.jobs[ident]={'status':'error','id':ident,'error':str(e)[:300]}
  threading.Thread(target=run,daemon=True).start();return {'id':ident,'status':'running'}
 def meta(self,ident,m):
  p=self.dir/(ident+'.json');t=p.with_suffix('.tmp');t.write_text(json.dumps(m,ensure_ascii=False),encoding='utf-8');os.replace(t,p)
 def lyrics(self,b,app,ollama,local_models):
  title=b.get('title','Untitled song');topic=b.get('topic','');style=b.get('style','hiphop')
  if not isinstance(topic,str) or not topic.strip() or len(topic)>800 or not isinstance(title,str) or not title.strip() or len(title)>100 or style not in STYLES:raise MusicError('Enter a title, style and song idea (up to 800 characters).')
  if not app.infer.acquire(blocking=False):raise MusicError('Wait for the current AI request first.',409)
  try:
   model=app.profile['model'];
   if model not in local_models():raise MusicError('No local chat model is available.',409)
   result=ollama('/api/chat',{'model':model,'messages':[{'role':'system','content':'Write entirely original song lyrics and an optional simple chord progression. Do not reproduce existing lyrics or imitate a particular artist. Use clear verse, chorus and bridge labels; do not add an explanation.'},{'role':'user','content':f'Title: {title}\nStyle: {style}\nIdea: {topic}'}],'stream':False,'options':{'num_predict':1200}},timeout=600)
   text=result.get('message',{}).get('content','');
   if not isinstance(text,str) or not text.strip():raise MusicError('Local model returned no lyrics.',502)
   ident=uuid.uuid4().hex;(self.dir/(ident+'.txt')).write_text(text[:16000],encoding='utf-8');self.meta(ident,{'kind':'lyrics','title':title.strip(),'style':style});return {'id':ident,'text':text[:16000]}
  finally:app.infer.release()
 def action(self,name,b,app,ollama,local_models):
  if name=='library':return {'tracks':self.list()}
  if name=='start':return self.start(b)
  if name=='lyrics':return self.lyrics(b,app,ollama,local_models)
  i=b.get('id','');
  if not isinstance(i,str) or not re.fullmatch(r'[a-f0-9]{32}',i):raise MusicError('Invalid track.')
  if name=='status':return self.jobs.get(i,{'status':'done' if (self.dir/(i+'.json')).exists() else 'error','id':i})
  if name=='delete':
   if b.get('confirm') is not True or self.jobs.get(i,{}).get('status')=='running':raise MusicError('Confirm deletion after the track completes.')
   for ext in ('.wav','.mp3','.mid','.txt','.json'):(self.dir/(i+ext)).unlink(missing_ok=True)
   self.jobs.pop(i,None);return {'deleted':True}
  raise MusicError('Unknown music command.',404)

class NasLibrary:
    """Persistent, read-only music catalogue. Files stay on the authorized NAS."""
    EXT={'.mp3','.wav','.m4a','.flac','.ogg'}
    # More than five times the user's 180k collection; explicit status if exceeded.
    MAX_TRACKS=1_000_000
    def __init__(self,data):
        import sqlite3
        self.config=Path(data)/'nas-music.json';self.db=Path(data)/'nas-music-index.sqlite3';self.lock=threading.RLock();self.root=None;self.state='Not connected';self.generation=0;self.scanning=False;self.scanned=0;self.errors=0;self.truncated=False
        self.db.parent.mkdir(parents=True,exist_ok=True)
        if self.db.is_symlink():raise MusicError('Invalid NAS index location.')
        with self.connect_db() as db:
            db.execute('PRAGMA journal_mode=WAL');db.execute('CREATE TABLE IF NOT EXISTS tracks (root TEXT NOT NULL,id TEXT PRIMARY KEY,rel TEXT NOT NULL,title TEXT NOT NULL,artist TEXT NOT NULL,album TEXT NOT NULL,format TEXT NOT NULL,bytes INT NOT NULL,fingerprint TEXT NOT NULL,artist_key TEXT NOT NULL,title_key TEXT NOT NULL,search_key TEXT NOT NULL,seen TEXT NOT NULL)')
            db.execute('CREATE INDEX IF NOT EXISTS nas_artist ON tracks(root,artist_key,title_key)');db.execute('CREATE INDEX IF NOT EXISTS nas_title ON tracks(root,title_key)');db.execute('CREATE INDEX IF NOT EXISTS nas_seen ON tracks(root,seen)')
        try:os.chmod(self.db,0o600)
        except OSError:pass
        try:
            if not self.config.is_symlink():
                d=json.loads(self.config.read_text(encoding='utf-8'))
                if isinstance(d,dict) and isinstance(d.get('folder'),str):self.root=Path(d['folder']);self.state='Saved catalogue — refresh to check NAS'
        except (OSError,ValueError):pass
    def connect_db(self):
        import sqlite3
        if self.db.is_symlink():raise MusicError('Invalid NAS index location.')
        db=sqlite3.connect(str(self.db),timeout=5);db.row_factory=sqlite3.Row;return db
    @staticmethod
    def linked(p):return p.is_symlink() or bool(getattr(p,'is_junction',lambda:False)())
    @classmethod
    def safe_root(cls,folder):
        if not isinstance(folder,str) or not 1<=len(folder)<=1024 or any(ord(c)<32 for c in folder) or '://' in folder:raise MusicError('Enter the mounted music folder path, not a URL or password.')
        p=Path(folder)
        if not p.is_absolute() or cls.linked(p):raise MusicError('Use an absolute, non-symlink path to the mounted music share.')
        try:p=p.resolve(strict=True)
        except OSError:raise MusicError('Music share unavailable. Mount it first on the Freddy host.') from None
        if not p.is_dir() or p==Path.home().resolve() or (p==Path(p.anchor) and not (os.name=='nt' and str(p).startswith('\\\\'))):raise MusicError('Choose a dedicated music folder, not a drive or home directory.')
        try:
            with os.scandir(p) as entries:next(entries,None)
        except OSError:raise MusicError('Music folder cannot be read by Freddy. Check the mount permissions.') from None
        return p
    @staticmethod
    def fingerprint(st):return json.dumps([st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns],separators=(',',':'))
    @staticmethod
    def norm(s):
        import unicodedata
        text=unicodedata.normalize('NFKD',s.casefold());return ' '.join(re.findall(r'[^\W_]+',''.join(c for c in text if not unicodedata.combining(c))))
    @classmethod
    def artist_key(cls,s):return cls.norm(s).removeprefix('the ')
    def root_key(self):return str(self.root) if self.root else ''
    def count(self):
        if not self.root:return 0
        with self.connect_db() as db:return db.execute('SELECT count(*) FROM tracks WHERE root=?',(self.root_key(),)).fetchone()[0]
    def page(self,query='',offset=0,limit=50,resolve=False):
        if not isinstance(query,str) or len(query)>180 or any(ord(c)<32 for c in query):raise MusicError('Enter a title or artist, up to 180 characters.')
        if type(offset) is not int or not 0<=offset<=self.MAX_TRACKS or type(limit) is not int or not 1<=limit<=100:raise MusicError('Invalid catalogue page.')
        if not self.root:return {'tracks':[],'total':0,'mode':'none','offset':offset}
        q=self.norm(query);artist=self.artist_key(re.sub(r'(?i)^some\s+|\s+music$','',query.strip()));mode='browse';root=self.root_key();args=[root];where='root=?';order='artist_key,title_key,id'
        with self.connect_db() as db:
            if q:
                if db.execute('SELECT 1 FROM tracks WHERE root=? AND artist_key=? LIMIT 1',(root,artist)).fetchone():
                    where+=' AND artist_key=?';args.append(artist);mode='artist'
                    if resolve:order='RANDOM()'
                else:
                    parts=re.split(r'\s+by\s+',q,maxsplit=1)
                    if len(parts)==2:
                        title,by=parts;where+=' AND artist_key=?';args.append(self.artist_key(by));terms=title.split()[:10]
                        if db.execute('SELECT 1 FROM tracks WHERE root=? AND artist_key=? AND title_key=? LIMIT 1',(root,self.artist_key(by),title)).fetchone():where+=' AND title_key=?';args.append(title);mode='exact'
                        else:
                            for term in terms:where+=' AND instr(title_key,?)>0';args.append(term)
                            mode='match'
                    elif db.execute('SELECT 1 FROM tracks WHERE root=? AND title_key=? LIMIT 1',(root,q)).fetchone():where+=' AND title_key=?';args.append(q);mode='exact'
                    else:
                        for term in [x for x in q.split()[:10] if x!='by']:where+=' AND instr(search_key,?)>0';args.append(term)
                        mode='match'
            total=db.execute('SELECT count(*) FROM tracks WHERE '+where,args).fetchone()[0]
            rows=db.execute('SELECT id,title,artist,album,format,bytes FROM tracks WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[limit,offset]).fetchall()
        return {'tracks':[dict(row,kind='nas') for row in rows],'total':total,'mode':mode,'offset':offset}
    def status(self,query='',offset=0,limit=50):
        page=self.page(query,offset,limit)
        return {'configured':self.root is not None,'folder':self.root_key(),'state':self.state,'truncated':self.truncated,'scanning':self.scanning,'scanned':self.scanned,'errors':self.errors,'count':self.count(),**page}
    def start_scan(self):
        if self.root is None or self.scanning:return self.status()
        try:root=self.safe_root(str(self.root))
        except MusicError:self.state='Music share unavailable; reconnect or refresh';return self.status()
        self.root=root;self.generation+=1;generation=self.generation;self.scanning=True;self.scanned=0;self.errors=0;self.truncated=False;self.state='Indexing NAS music in background'
        import uuid
        token=uuid.uuid4().hex;threading.Thread(target=self.scan_worker,args=(root,generation,token),daemon=True).start();return self.status()
    def scan_worker(self,root,generation,token):
        import hashlib,stat
        count=0;errors=0;batch=[];truncated=False;rootkey=str(root)
        def flush():
            with self.lock:
                if generation!=self.generation:return False
                if batch:
                    with self.connect_db() as db:db.executemany('INSERT OR REPLACE INTO tracks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',batch)
                    batch.clear()
                self.scanned=count;self.errors=errors;return True
        def onerror(_):
            nonlocal errors;errors+=1
        try:
            for base,dirs,files in os.walk(root,followlinks=False,onerror=onerror):
                if generation!=self.generation:return
                base=Path(base);dirs[:]=[x for x in sorted(dirs) if not x.startswith(('.','#')) and not self.linked(base/x)]
                if len(base.relative_to(root).parts)>=24:dirs[:]=[]
                for file in sorted(files):
                    if generation!=self.generation:return
                    p=base/file
                    if file.startswith('.') or p.suffix.lower() not in self.EXT or self.linked(p):continue
                    try:
                        resolved=p.resolve(strict=True)
                        if not resolved.is_relative_to(root):continue
                        st=p.stat()
                        if not stat.S_ISREG(st.st_mode) or not 0<st.st_size<=2_000_000_000:continue
                    except OSError:errors+=1;continue
                    rel=p.relative_to(root);ident=hashlib.sha256((rootkey+'\0'+rel.as_posix()).encode('utf-8',errors='surrogatepass')).hexdigest()[:32]
                    # Folder names are artist/album hints, not verified ID3 metadata.
                    artist=rel.parts[0][:150] if len(rel.parts)>1 else '';album=rel.parts[-2][:160] if len(rel.parts)>2 else ''
                    title=re.sub(r'^\s*\d{1,4}\s*(?:[-._–]\s*|\s+)', '',p.stem).strip()[:160] or p.stem[:160]
                    at=self.artist_key(artist);tt=self.norm(title);key=self.norm(artist+' '+album+' '+title)
                    batch.append((rootkey,ident,rel.as_posix(),title,artist,album,p.suffix.lower()[1:],st.st_size,self.fingerprint(st),at,tt,key,token));count+=1
                    if len(batch)>=500 and not flush():return
                    if count>=self.MAX_TRACKS:truncated=True;break
                if truncated:break
            if not flush():return
            with self.lock:
                if generation!=self.generation:return
                if count and not errors and not truncated:
                    with self.connect_db() as db:db.execute('DELETE FROM tracks WHERE root=? AND seen<>?',(rootkey,token))
                self.state='Indexed — read only' if count else 'No visible audio files — check mount';self.truncated=truncated;self.scanned=count;self.errors=errors
                if errors:self.state+=' • some folders unavailable'
        except Exception:
            with self.lock:
                if generation==self.generation:self.state='Index interrupted — refresh to retry'
        finally:
            with self.lock:
                if generation==self.generation:self.scanning=False
    def action(self,name,b):
        with self.lock:
            if name=='status':return self.status(b.get('query',''),b.get('offset',0),b.get('limit',50))
            if name=='search':return self.status(b.get('query',''),b.get('offset',0),b.get('limit',50))
            if name=='resolve':return self.page(b.get('query',''),0,50,True)
            if name=='configure':
                if b.get('confirm') is not True:raise MusicError('Confirm access to the authorized music folder.')
                root=self.safe_root(b.get('folder'))
                if self.root!=root:
                    self.generation+=1;self.scanning=False;self.root=root
                    with self.connect_db() as db:db.execute('DELETE FROM tracks WHERE root<>?',(str(root),))
                import tempfile
                with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=self.config.parent,delete=False) as f:json.dump({'folder':str(root)},f);tmp=f.name
                os.chmod(tmp,0o600);os.replace(tmp,self.config);return self.start_scan()
            if name=='refresh':return self.start_scan()
            if name=='disconnect':
                if b.get('confirm') is not True:raise MusicError('Confirm disconnecting the NAS library.')
                self.generation+=1;self.scanning=False;self.config.unlink(missing_ok=True);self.root=None;self.state='Not connected';self.scanned=0;self.errors=0;self.truncated=False
                with self.connect_db() as db:db.execute('DELETE FROM tracks')
                return self.status()
            raise MusicError('Unknown NAS music action.',404)
    def open_track(self,ident,ext):
        with self.lock:
            root=self.root
            if not root:raise MusicError('NAS disconnected.',404)
            with self.connect_db() as db:entry=db.execute('SELECT rel,fingerprint FROM tracks WHERE root=? AND id=? AND format=?',(str(root),ident,ext)).fetchone()
            if not entry:raise MusicError('NAS track unavailable; refresh the library.',404)
            path=root/entry['rel']
            try:
                if self.linked(path) or not path.resolve(strict=True).is_relative_to(root):raise OSError()
                fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_BINARY',0));f=os.fdopen(fd,'rb')
                if self.fingerprint(os.fstat(f.fileno()))!=entry['fingerprint']:f.close();raise OSError()
                return f
            except OSError:raise MusicError('NAS track unavailable or changed; refresh the library.',404) from None
