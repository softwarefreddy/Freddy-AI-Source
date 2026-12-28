"""Optional isolated, local Kokoro v1.0 voice pack installer and synthesizer."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,threading,urllib.request,wave
from pathlib import Path
ROOT=Path(__file__).resolve().parent
# All 28 English voices in the existing checksum-verified voices-v1.0.bin.
ENGLISH_VOICES={
 'am':'adam echo eric fenrir liam michael onyx puck santa',
 'af':'alloy aoede bella heart jessica kore nicole nova river sarah sky',
 'bm':'daniel fable george lewis',
 'bf':'alice emma isabella lily'}
ACCENTS={'am':'American male','af':'American female','bm':'British male','bf':'British female'}
VOICES={'kokoro:'+prefix+'_'+name:'Kokoro • '+name.title()+' ('+ACCENTS[prefix]+')' for prefix,names in ENGLISH_VOICES.items() for name in names.split()}
# Fictional character presets, using only the existing bundled voice embeddings.
# These are general performance styles, not identities or clones of public figures.
BLENDS={
 'blend_orator':('am_fenrir','am_onyx',.60,.94,'en-us','Bold orator'),
 'blend_elder':('bm_george','bm_lewis',.55,.85,'en-gb','Measured elder storyteller'),
 'blend_commentator':('am_michael','am_echo',.70,.96,'en-us','Composed North American commentator'),
 'blend_radio':('am_onyx','am_michael',.45,1.03,'en-us','Radio announcer'),
 'blend_comic':('am_puck','am_fenrir',.70,1.12,'en-us','Animated comic sidekick'),
 'blend_warm':('af_heart','af_bella',.65,.98,'en-us','Warm presenter'),
 'blend_bright':('af_bella','af_nova',.65,1.08,'en-us','Bright conversational host'),
 'blend_documentary':('bf_emma','bf_isabella',.70,.90,'en-gb','Calm documentary narrator')}
VOICES.update({'kokoro:'+key:'Character • '+value[5]+' (original blend)' for key,value in BLENDS.items()})
ASSETS={'kokoro-v1.0.onnx':'beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a','voices-v1.0.bin':'bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d'}
BASE='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/'
NO_WINDOW={'creationflags':subprocess.CREATE_NO_WINDOW} if sys.platform=='win32' else {}
class PackError(Exception):pass

def python_path(directory):return directory/'venv'/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
def ready(data):
 d=Path(data)/'kokoro';return (d/'ready.json').is_file() and python_path(d).is_file() and all((d/name).is_file() for name in ASSETS)

def digest(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for c in iter(lambda:f.read(2*1024*1024),b''):h.update(c)
 return h.hexdigest()

class VoicePack:
 def __init__(self,data):self.data=Path(data);self.dir=self.data/'kokoro';self.lock=threading.Lock();self.progress='Not installed';self.running=False;self.err=''
 def status(self):return {'installed':ready(self.data),'running':self.running,'progress':self.progress,'error':self.err,'voices':VOICES}
 def install(self,b):
  if b.get('confirm') is not True:raise PackError('Confirm the one-time free voice pack download first.')
  with self.lock:
   if self.running:return self.status()
   if ready(self.data):return self.status()
   self.running=True;self.progress='Preparing isolated voice runtime…';self.err=''
  threading.Thread(target=self._install,daemon=True).start();return self.status()
 def _run(self,args,timeout=600):
  with (self.dir/'install.log').open('ab') as f:
   env={**os.environ,'PIP_DISABLE_PIP_VERSION_CHECK':'1','PIP_INDEX_URL':'https://pypi.org/simple','PIP_CONFIG_FILE':os.devnull,'UV_NO_CONFIG':'1','UV_INDEX_URL':'https://pypi.org/simple'}
   env.pop('PIP_EXTRA_INDEX_URL',None);env.pop('UV_EXTRA_INDEX_URL',None)
   subprocess.run([str(a) for a in args],stdout=f,stderr=subprocess.STDOUT,env=env,check=True,timeout=timeout,**NO_WINDOW)
 def _download(self,name,sha):
  dest=self.dir/name
  if dest.is_file() and digest(dest)==sha:return
  part=dest.with_suffix(dest.suffix+'.partial');h=hashlib.sha256();received=0
  req=urllib.request.Request(BASE+name,headers={'User-Agent':'Freddy/1.0 (Kokoro voice pack)'})
  with urllib.request.urlopen(req,timeout=60) as r,part.open('wb') as f:
   if not r.geturl().startswith('https://'):raise PackError('Model download must use HTTPS.')
   total=int(r.headers.get('Content-Length') or 0)
   for chunk in iter(lambda:r.read(1024*1024),b''):
    received+=len(chunk)
    if received>450_000_000:raise PackError('Unexpected model size.')
    h.update(chunk);f.write(chunk);self.progress=f'Downloading {name}: {received//1048576} MB'+(f' / {total//1048576} MB' if total else '')
  if h.hexdigest()!=sha:part.unlink(missing_ok=True);raise PackError('Model checksum verification failed; download not used.')
  os.replace(part,dest)
 def _install(self):
  try:
   self.dir.mkdir(parents=True,exist_ok=True)
   if shutil.disk_usage(self.dir).free<1_500_000_000:raise PackError('Keep at least 1.5 GB of free disk space for this pack.')
   py=python_path(self.dir)
   if sys.platform=='win32':
    private=ROOT.parent/'runtime'/'uv';uv=next(private.rglob('uv.exe'),None)
    if uv is None:raise PackError('Freddy private Python installer is missing. Repair Freddy first.')
    base=Path(sys.executable).with_name('python.exe')
    if not py.is_file():self._run([uv,'venv','--python',base,str(self.dir/'venv')])
    self.progress='Installing isolated Kokoro CPU packages…';self._run([uv,'pip','install','--python',py,'--index-url','https://pypi.org/simple','kokoro-onnx==0.6.1'])
   else:
    if not py.is_file():self._run([sys.executable,'-m','venv',self.dir/'venv'])
    self.progress='Installing isolated Kokoro CPU packages…';self._run([py,'-m','pip','install','--index-url','https://pypi.org/simple','kokoro-onnx==0.6.1'])
   for name,sha in ASSETS.items():self._download(name,sha)
   self.progress='Testing actual local neural voice synthesis…';audio=self._synthesize('Hello. Freddy is ready to help.','kokoro:am_michael',1.0,False)
   if not audio.startswith(b'RIFF'):raise PackError('Voice sample failed.')
   (self.dir/'ready.json').write_text(json.dumps({'engine':'kokoro-onnx','version':'0.6.1','model':'v1.0-fp32'}),encoding='utf-8');self.progress='Installed, local voice generation ready.'
  except Exception as e:self.err=(str(e) if isinstance(e,PackError) else 'Voice pack setup failed. See data/kokoro/install.log.');self.progress='Installation not completed; you can retry.'
  finally:self.running=False
 def _synthesize(self,text,voice,speed,check=True,timeout=240):
  if check and not ready(self.data):raise PackError('Install the Kokoro voice pack first.')
  if voice not in VOICES:raise PackError('Choose an installed Kokoro voice.')
  if not isinstance(speed,(int,float)) or isinstance(speed,bool) or not .75<=speed<=1.30:raise PackError('Speed must be 0.75–1.30.')
  py=python_path(self.dir)
  with tempfile.TemporaryDirectory(prefix='voice-',dir=self.dir) as t:
   d=Path(t);request=d/'request.json';output=d/'speech.wav';request.write_text(json.dumps({'text':text,'voice':voice.split(':',1)[1],'speed':speed},ensure_ascii=False),encoding='utf-8')
   try:
    # Isolated engine has no network during inference. The model and voices are downloaded once.
    self._run([py,ROOT/'kokoro_worker.py',self.dir,request,output],timeout=timeout)
    if output.stat().st_size>24_000_000:raise PackError('Audio is too long; shorten the answer.')
    with wave.open(str(output),'rb') as w:
     if w.getnframes()<100:raise PackError('No speech returned.')
    return output.read_bytes()
   except PackError:raise
   except Exception:raise PackError('Local Kokoro speech could not be generated. See data/kokoro/install.log.') from None
 def speak(self,text,voice,speed,timeout=240):return self._synthesize(text,voice,speed,timeout=timeout)
