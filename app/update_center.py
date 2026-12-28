"""Offline signed Freddy update verification. No remote updater or arbitrary command execution."""
import base64,hashlib,io,json,os,re,shutil,tempfile,zipfile,threading,time,subprocess,sys
from pathlib import Path
MODULUS=int('A3BCFCAB8AF9508376037B688381186329B7A08EDFB0FDF41CE51D01FB871F79A29F5F3381B4057ED9D50F9089166BC0ADD6D0CD1AAD9402A9A43C7FC75AD9FC1A4F1839841FAD434234D949102EFE5F4823B922A522042A20169163F29FB57ABDC74DC9AEB1111FEEEE9D27FF0B93AB052C91550C0BED149D72408EC2517B89800B97009C35253EFD6B0CEB5CE1EBEC0B9263206869EE8BDA9E0E5866EB61565FE99661353B8E9BB8240C573060471A86956F39A7CE439FED7CF249578C8801B55A1F4D29B538978E96EA94AAD59E239BB7FC2E0426509BB64D8FB638605650F448F011B6E9AE462C313FEA95C94A3A13B2F2988BE5EDE5896435618D36E3CEC39167B2E368C00AC42CF0A07906D9C1B9ACE38DD54491C4FF98A397C4C7AE77071ED5E81A17C6D529BC82870C84732F370432514054592DA8679D879D20A4A4E7CC00313710923566CC45DDFAA6051E5590F28460BA2519807716C471E239BD2A68ED97C38B5255491D51E9AEA05223C427EC5C051F0CC0C596738E3390D1AF',16)
EXPONENT=65537
DIGEST_INFO=bytes.fromhex('3031300d060960864801650304020105000420')
MAX_ZIP=8_000_000
ALLOWED_EXT={'.py','.js','.html','.css','.png','.ico','.json'}
class UpdateError(Exception):pass

def validate(raw,platform,revision):
 if len(raw)>MAX_ZIP:raise UpdateError('Update archive is too large (8 MB maximum).')
 try:
  with zipfile.ZipFile(io.BytesIO(raw)) as z:
   entries=z.infolist();names=[x.filename for x in entries]
   if len(names)!=len(set(names)) or len(names)>50 or any(x.file_size>3_000_000 for x in entries) or sum(x.file_size for x in entries)>16_000_000:raise UpdateError('Unexpected update archive structure.')
   manifest=z.read('manifest.json');sig=z.read('manifest.sig');m=json.loads(manifest)
   width=(MODULUS.bit_length()+7)//8
   if len(sig)!=width or int.from_bytes(sig,'big')>=MODULUS:raise UpdateError('Invalid update signature.')
   digest=DIGEST_INFO+hashlib.sha256(manifest).digest();expected=b'\x00\x01'+b'\xff'*(width-len(digest)-3)+b'\x00'+digest
   if pow(int.from_bytes(sig,'big'),EXPONENT,MODULUS).to_bytes(width,'big')!=expected:raise UpdateError('Update is not signed by Freddy’s trusted release key.')
   if m.get('platform')!=platform or type(m.get('revision')) is not int or m['revision']<=revision:raise UpdateError('Wrong platform or update is not newer than the installed release.')
   if not isinstance(m.get('files'),dict) or not m['files']:raise UpdateError('Empty manifest.')
   files={}
   for name,sha in m['files'].items():
    if not re.fullmatch(r'[A-Za-z0-9_-]+\.[a-z0-9]+',name) or Path(name).suffix not in ALLOWED_EXT or name in ('update_release.json',):raise UpdateError('Invalid update filename.')
    data=z.read('files/'+name)
    if hashlib.sha256(data).hexdigest()!=sha:raise UpdateError('Update file checksum mismatch.')
    files[name]=data
   if set(names)!={'manifest.json','manifest.sig',*('files/'+name for name in files)}:raise UpdateError('Unknown files in update.')
   return m,files
 except (zipfile.BadZipFile,KeyError,ValueError,TypeError,RuntimeError) as e:raise UpdateError('Invalid or damaged update archive.') from e

class UpdateCentre:
 def __init__(self,root,data,platform):self.root=Path(root);self.data=Path(data);self.platform=platform;self.lock=threading.Lock();self.pending=False
 def status(self):
  try:m=json.loads((self.root/'update_release.json').read_text(encoding='utf-8'));revision=int(m['revision'])
  except (OSError,ValueError,KeyError):revision=1
  return {'revision':revision,'installer_version':'1','platform':self.platform,'restart_required':self.pending}
 def apply(self,b):
  raise UpdateError("This source candidate accepts updates through rebuilt installers only.")
  if b.get('confirm') is not True:raise UpdateError('Confirm the update before installing.')
  if self.pending:raise UpdateError('Restart Freddy before another update.')
  raw=b.get('archive','')
  if not isinstance(raw,str) or len(raw)>12_000_000:raise UpdateError('Update archive is too large.')
  try:raw=base64.b64decode(raw,validate=True)
  except (ValueError,TypeError):raise UpdateError('Invalid update data.')
  with self.lock:
   m,files=validate(raw,self.platform,self.status()['revision'])
   for name,content in files.items():
    if name.endswith('.py'):
     try:compile(content,name,'exec')
     except SyntaxError as e:raise UpdateError('Update Python syntax check failed: '+name) from e
   backup=self.data/'update-backups'/str(int(time.time_ns()));backup.mkdir(parents=True,exist_ok=False)
   files['update_release.json']=json.dumps({'revision':m['revision']}).encode();changed=[]
   try:
    for name,data in files.items():
     p=self.root/name
     if p.is_symlink():raise UpdateError('Refusing to replace a symbolic link.')
     existed=p.is_file()
     if existed:shutil.copy2(p,backup/name)
     fd,tmp=tempfile.mkstemp(prefix='.freddy-update-',dir=self.root)
     try:
      with os.fdopen(fd,'wb') as f:f.write(data)
      os.replace(tmp,p);changed.append((name,existed))
     finally:Path(tmp).unlink(missing_ok=True)
    # Probe imports and initialize a disposable local app, without touching the user's data or models.
    if (self.root/'server.py').is_file():
     py=Path(sys.executable)
     if sys.platform=='win32' and py.name.lower()=='pythonw.exe':py=py.with_name('python.exe')
     with tempfile.TemporaryDirectory(prefix='freddy-update-check-') as test_data:
      env={**os.environ,'LOCALAI_DATA':test_data,'PYTHONPATH':str(self.root),'HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1'}
      flags={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)} if sys.platform=='win32' else {}
      r=subprocess.run([str(py),'-B','-c','import server; a=server.App(); print("Freddy startup preflight OK")'],cwd=self.root,env=env,capture_output=True,timeout=40,**flags)
      if r.returncode!=0 or b'Freddy startup preflight OK' not in r.stdout:raise UpdateError('Startup preflight failed; original app files will be restored.')
   except Exception as e:
    for name,existed in reversed(changed):
     p=self.root/name
     if existed:os.replace(backup/name,p)
     else:p.unlink(missing_ok=True)
    raise UpdateError('Update failed and was rolled back: '+str(e)[:200]) from e
   self.pending=True
   return {'revision':m['revision'],'restart_required':True}
