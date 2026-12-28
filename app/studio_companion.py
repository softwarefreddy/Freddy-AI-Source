"""Private optional Freddy Stream Studio control bridge. No LLM tool execution."""
import hashlib,hmac,json,os,re,secrets,tempfile,threading,time,uuid
from pathlib import Path
from urllib.parse import urlsplit
import ipaddress
ACTIONS={'play_sound','stop_sounds','rgb_effect','rgb_stop','status'}
TTL=20
ONLINE=10
MAX_DEVICES=8
MAX_QUEUE=16
MAX_HISTORY=64
class BridgeError(Exception):
    def __init__(self,status,message):super().__init__(message);self.status=status
def reject(status,message):raise BridgeError(status,message)
def clean(value,limit=100):
    if not isinstance(value,str):return ''
    return ''.join(ch for ch in value.strip() if ch.isprintable())[:limit]
def uuid_key(value):
    if not isinstance(value,str) or not re.fullmatch(r'(?:[a-fA-F0-9]{32}|[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12})',value):
        reject(400,'Invalid Studio device identifier.')
    return str(uuid.UUID(value))
def digest(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()
def atomic_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,tmp=tempfile.mkstemp(prefix='.studio-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(value,f,ensure_ascii=False)
        os.chmod(tmp,0o600);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def safe_release_url(value):
    if not isinstance(value,str) or len(value)>1000 or any(c.isspace() or ord(c)<32 for c in value) or '\\' in value:return False
    try:
        p=urlsplit(value)
        if p.scheme!='https' or not p.hostname or p.username or p.password or p.query or p.fragment or p.port not in (None,443):return False
        try:
            if not ipaddress.ip_address(p.hostname).is_global:return False
        except ValueError:
            if '.' not in p.hostname or p.hostname.endswith(('.local','.localhost')):return False
        return True
    except ValueError:return False
def capabilities(raw):
    if not isinstance(raw,dict):reject(400,'Invalid Studio capabilities.')
    pads=raw.get('pads',[]);effects=raw.get('effects',[])
    if not isinstance(pads,list) or len(pads)>80 or not isinstance(effects,list) or len(effects)>240:reject(400,'Invalid Studio capability limits.')
    result=[];seen=set()
    for p in pads:
        if not isinstance(p,dict) or type(p.get('pad')) is not int or not 1<=p['pad']<=80 or p['pad'] in seen:reject(400,'Invalid or duplicate Studio pad.')
        label=clean(p.get('label'),100)
        if not label:reject(400,'Missing Studio pad label.')
        result.append({'pad':p['pad'],'label':label});seen.add(p['pad'])
    output=[]
    for e in effects:
        label=clean(e,100)
        if not label:reject(400,'Invalid Studio effect label.')
        if label not in output:output.append(label)
    return {'pads':sorted(result,key=lambda x:x['pad']),'effects':output}
def sanitise_status(raw):
    if not isinstance(raw,dict):reject(400,'Invalid Studio status.')
    result={}
    for k in ('running','connected','midi_connected','voice_listening','rgb_active'):
        if type(raw.get(k)) is bool:result[k]=raw[k]
    for k in ('version','build','midi','voice','rgb','mode'):
        if isinstance(raw.get(k),str):result[k]=clean(raw[k],120)
    if type(raw.get('active_sounds')) is int:result['active_sounds']=max(0,min(80,raw['active_sounds']))
    return result
def parse_owner_voice(text):
    """Only explicit Stream Studio-prefixed owner requests; never parse LLM output."""
    if not isinstance(text,str) or len(text)>300:return None
    phrase=re.sub(r'\s+',' ',text.strip()).rstrip('.!?').strip()
    m=re.fullmatch(r'(?:(?:hey\s+)?freddy[,\s]+)?(?:freddy\s+)?stream\s+studio[,\s]+(.+)',phrase,re.I)
    if not m:m=re.fullmatch(r'(?:(?:hey\s+)?freddy[,\s]+)?(.+)\s+(?:on|in)\s+(?:freddy\s+)?stream\s+studio',phrase,re.I)
    if not m:return None
    cmd=m.group(1).strip()
    if re.fullmatch(r'stop\s+(?:all\s+)?(?:sounds|soundboard)',cmd,re.I):return {'action':'stop_sounds','args':{}}
    if re.fullmatch(r'(?:stop|disable)\s+(?:rgb|lighting)',cmd,re.I):return {'action':'rgb_stop','args':{}}
    if re.fullmatch(r'(?:status|connection status|are you connected)',cmd,re.I):return {'action':'status','args':{}}
    m=re.fullmatch(r'play\s+(?:sound\s+)?pad\s+(\d{1,2})',cmd,re.I)
    if m:return {'action':'play_sound','args':{'pad':int(m.group(1))}}
    m=re.fullmatch(r'play\s+(?:sound\s+)?(.{1,100})',cmd,re.I)
    if m:return {'action':'play_sound','args':{'label':m.group(1).strip()}}
    m=re.fullmatch(r'(?:(?:select|set)\s+)?rgb(?:\s+effect)?\s+(.{1,100})',cmd,re.I)
    if m:return {'action':'rgb_effect','args':{'effect':m.group(1).strip()}}
    return {'action':'help','args':{}}
class StudioBridge:
    def __init__(self,data,root):
        self.path=Path(data)/'studio-companion.json';self.root=Path(root)
        self.lock=threading.RLock()
        self.devices={};self.live={};self.queue={};self.pairing=None;self.failed_pairs=[]
        self.voice_enabled=False;self.selected=None;self.release_url='';self.release_sha256=''
        self.install_lock=threading.Lock();self.install_cache=None;self.private_chat=None;self.linked_voice=None
        try:
            raw=json.loads(self.path.read_text(encoding='utf-8'))
            devices=raw.get('devices',{})
            if isinstance(devices,dict):
                for key,d in list(devices.items())[:MAX_DEVICES]:
                    try:
                        ident=uuid_key(key)
                        if isinstance(d,dict) and isinstance(d.get('token_hash'),str) and re.fullmatch(r'[a-f0-9]{64}',d['token_hash']):
                            self.devices[ident]={'name':clean(d.get('name')) or 'Stream Studio','token_hash':d['token_hash'],'paired_at':int(d.get('paired_at',0)),'chat_allowed':d.get('chat_allowed') is True,'voice_allowed':d.get('chat_allowed') is True and d.get('voice_allowed') is True}
                    except (BridgeError,ValueError,TypeError):pass
            self.selected=raw.get('selected') if raw.get('selected') in self.devices else None
            self.voice_enabled=raw.get('voice_enabled') is True
            if safe_release_url(raw.get('release_url')) and re.fullmatch(r'[a-f0-9]{64}',str(raw.get('release_sha256',''))):
                self.release_url=raw['release_url'];self.release_sha256=raw['release_sha256']
        except (FileNotFoundError,ValueError,TypeError,AttributeError,OSError):pass
    def save(self):
        atomic_json(self.path,{'devices':self.devices,'selected':self.selected,'voice_enabled':self.voice_enabled,'release_url':self.release_url,'release_sha256':self.release_sha256})
    def create_code(self):
        with self.lock:
            if len(self.devices)>=MAX_DEVICES:reject(409,'Remove a paired Studio first (maximum eight).')
            code=secrets.token_hex(5).upper();self.pairing={'hash':digest(code),'expires_at':int(time.time())+180}
            self.failed_pairs=[]
            return {'code':code,'expires_at':self.pairing['expires_at']}
    def pair(self,b):
        if not isinstance(b,dict) or set(b)!={'device','name','code'}:reject(400,'Expected device, name and pairing code.')
        ident=uuid_key(b.get('device'));name=clean(b.get('name'),80)
        code=b.get('code')
        if not name or not isinstance(code,str) or not re.fullmatch(r'[A-Fa-f0-9]{10}',code):reject(400,'Enter the ten-character owner pairing code.')
        with self.lock:
            now=time.time();self.failed_pairs=[x for x in self.failed_pairs if now-x<60]
            if len(self.failed_pairs)>=8:reject(429,'Too many pairing attempts. Wait one minute or generate a new owner code.')
            if not self.pairing or now>=self.pairing['expires_at'] or not hmac.compare_digest(digest(code.upper()),self.pairing['hash']):
                self.failed_pairs.append(now);reject(403,'Pairing code is invalid, expired or already used.')
            if ident not in self.devices and len(self.devices)>=MAX_DEVICES:reject(409,'Paired Studio limit reached.')
            token=secrets.token_urlsafe(32);previous=dict(self.devices);old_selected=self.selected
            self.devices[ident]={'name':name,'token_hash':digest(token),'paired_at':int(now),'chat_allowed':False,'voice_allowed':False}
            self.selected=ident if not self.selected else self.selected
            try:self.save()
            except OSError:self.devices=previous;self.selected=old_selected;reject(500,'Could not save local pairing.')
            self.pairing=None;self.failed_pairs=[];self.live.pop(ident,None)
            if self.private_chat:self.private_chat.clear_device(ident)
            for q in self.queue.values():
                if q['device']==ident and q['state'] in ('queued','sent'):q['state']='revoked';q['message']='Device paired again.'
            return {'device':str(b['device']).lower(),'token':token}
    def authenticate(self,device,authorization):
        ident=uuid_key(device);header=authorization or ''
        if not isinstance(header,str) or not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43}',header):reject(401,'Studio pairing token required.')
        entry=self.devices.get(ident)
        if not entry or not hmac.compare_digest(digest(header[7:]),entry['token_hash']):reject(401,'Studio pairing token invalid or revoked.')
        return ident
    def prune(self):
        now=time.time()
        for q in self.queue.values():
            if q['state'] in ('queued','sent') and now>=q['expires_at']:
                q['state']='expired';q['message']='Expired before a Studio acknowledgement.'
        while len(self.queue)>MAX_HISTORY:
            old=next((key for key,value in self.queue.items() if value['state'] not in ('queued','sent')),None)
            if old is None:break
            del self.queue[old]
    def poll(self,b,authorization):
        if not isinstance(b,dict) or set(b)-{'device','status','capabilities','results'}:reject(400,'Unexpected Studio poll fields.')
        with self.lock:
            ident=self.authenticate(b.get('device'),authorization);self.prune()
            cap=capabilities(b.get('capabilities',{}));status=sanitise_status(b.get('status',{}))
            results=b.get('results',[])
            if not isinstance(results,list) or len(results)>32:reject(400,'Too many Studio acknowledgements.')
            acks=[]
            for r in results:
                if not isinstance(r,dict) or set(r)-{'id','ok','message'} or not isinstance(r.get('id'),str) or not re.fullmatch(r'[a-f0-9]{32}',r['id']) or type(r.get('ok')) is not bool:reject(400,'Invalid Studio acknowledgement.')
                acks.append((r['id'],r['ok'],clean(r.get('message'),240)))
            self.live[ident]={'seen':time.time(),'capabilities':cap,'status':status}
            for key,ok,message in acks:
                q=self.queue.get(key)
                if q and q['device']==ident and q['state']=='sent':
                    q['state']='done' if ok else 'failed';q['message']=message or ('Studio acknowledged completion.' if ok else 'Studio reported failure.')
            self.prune()
            commands=[]
            for q in self.queue.values():
                if q['device']==ident and q['state'] in ('queued','sent'):
                    q['state']='sent';commands.append({k:q[k] for k in ('id','action','args','expires_at')})
                    if len(commands)>=8:break
            return {'commands':commands,'server_version':'V1-r58','chat_allowed':self.devices[ident].get('chat_allowed') is True,'voice_allowed':self.devices[ident].get('chat_allowed') is True and self.devices[ident].get('voice_allowed') is True}
    def connected(self,ident):
        live=self.live.get(ident)
        return bool(live and time.time()-live['seen']<=ONLINE)
    def enqueue(self,device,action,args,request_id=None):
        if not isinstance(action,str) or action not in ACTIONS or not isinstance(args,dict):reject(400,'Unsupported Studio command.')
        with self.lock:
            self.prune();ident=uuid_key(device)
            if ident not in self.devices:reject(404,'Studio is not paired.')
            if not self.connected(ident):reject(409,'Studio is disconnected. Open Studio and connect first.')
            cap=self.live[ident]['capabilities'];validated={}
            if action=='play_sound':
                if set(args)=={'label'}:
                    name=clean(args.get('label'))
                    hits=[p['pad'] for p in cap['pads'] if p['label'].casefold()==name.casefold()]
                    if len(hits)!=1:reject(400,'Use an exact unique sound name or pad number from the connected Studio.')
                    pad=hits[0]
                elif set(args)=={'pad'} and type(args['pad']) is int:pad=args['pad']
                else:reject(400,'Choose one Studio sound pad.')
                if pad not in {p['pad'] for p in cap['pads']}:reject(400,'That pad is not an assigned Studio sound.')
                validated={'pad':pad}
            elif action=='rgb_effect':
                if set(args)!={'effect'} or not isinstance(args.get('effect'),str):reject(400,'Choose one Studio RGB effect.')
                hits=[e for e in cap['effects'] if e.casefold()==args['effect'].strip().casefold()]
                if len(hits)!=1:reject(400,'Choose an exact RGB effect advertised by the connected Studio.')
                validated={'effect':hits[0]}
            elif args:reject(400,'This Studio command accepts no arguments.')
            if request_id is not None:
                if not isinstance(request_id,str) or not re.fullmatch(r'[a-fA-F0-9-]{32,36}',request_id):reject(400,'Invalid request identifier.')
                request_id=uuid_key(request_id)
                match=next((q for q in self.queue.values() if q.get('request_id')==request_id and q['device']==ident),None)
                if match:
                    if match['action']!=action or match['args']!=validated:reject(409,'Request identifier already used.')
                    return self.public_command(match)
            if sum(q['device']==ident and q['state'] in ('queued','sent') for q in self.queue.values())>=MAX_QUEUE:reject(429,'Studio queue is full; wait for acknowledgements.')
            if len(self.queue)>=MAX_HISTORY:
                stale=next((key for key,q in self.queue.items() if q['state'] not in ('queued','sent')),None)
                if stale is None:reject(429,'Studio command history is full.')
                del self.queue[stale]
            key=uuid.uuid4().hex;now=int(time.time())
            q={'id':key,'device':ident,'action':action,'args':validated,'expires_at':now+TTL,'created_at':now,'state':'queued','message':'Waiting for Studio acknowledgement.','request_id':request_id}
            self.queue[key]=q;return self.public_command(q)
    def public_command(self,q):return {k:q[k] for k in ('id','device','action','args','state','message','created_at','expires_at')}
    def state(self):
        with self.lock:
            self.prune();devices=[]
            for key,d in self.devices.items():
                live=self.live.get(key,{})
                devices.append({'device':key,'name':d['name'],'paired_at':d['paired_at'],'chat_allowed':d.get('chat_allowed') is True,'voice_allowed':d.get('chat_allowed') is True and d.get('voice_allowed') is True,'online':self.connected(key),'last_seen':int(live.get('seen',0)),'capabilities':live.get('capabilities',{'pads':[],'effects':[]}),'status':live.get('status',{})})
            return {'devices':devices,'selected':self.selected,'voice_enabled':self.voice_enabled,'pair_expires_at':self.pairing['expires_at'] if self.pairing and time.time()<self.pairing['expires_at'] else 0,'commands':[self.public_command(q) for q in list(self.queue.values())[-24:][::-1]],'release_url':self.release_url,'release_sha256':self.release_sha256,**self.install_state()}
    def revoke(self,b):
        ident=uuid_key(b.get('device'))
        with self.lock:
            if ident not in self.devices:reject(404,'Studio is not paired.')
            old=self.devices.pop(ident);selected=self.selected
            if self.selected==ident:self.selected=next(iter(self.devices),None)
            try:self.save()
            except OSError:self.devices[ident]=old;self.selected=selected;reject(500,'Could not revoke pairing.')
            self.live.pop(ident,None)
            if self.private_chat:self.private_chat.clear_device(ident)
            for q in self.queue.values():
                if q['device']==ident and q['state'] in ('sent','queued'):q['state']='revoked';q['message']='Device revoked.'
            return self.state()
    def owner_voice(self,command):
        with self.lock:
            if command['action']=='help':return 'Stream Studio commands: play pad 1, play applause, stop all sounds, RGB effect [exact name], stop RGB, or status. Begin with Stream Studio.'
            if not self.voice_enabled:return 'Stream Studio voice control is off. Open Streaming → Stream Studio Companion and explicitly enable owner chat and voice commands.'
            if not self.selected:return 'No Studio selected. Pair Stream Studio first.'
            try:result=self.enqueue(self.selected,command['action'],command['args'])
            except BridgeError as e:return 'Stream Studio: '+str(e)
            return 'Requested '+command['action'].replace('_',' ')+' on Stream Studio. Waiting for acknowledgement; check Streaming → Stream Studio Companion for the result.'
    def owner_action(self,op,b):
        if op=='state':return self.state()
        if op=='pair-code':return self.create_code()
        if op=='cancel-pair':
            with self.lock:self.pairing=None;return {'cancelled':True}
        if op=='command':return self.enqueue(b.get('device'),b.get('action'),b.get('args'),b.get('request_id'))
        if op=='revoke':return self.revoke(b)
        if op=='chat-permission':
            if set(b)!={'device','allowed'} or type(b.get('allowed')) is not bool:reject(400,'Choose a Studio and explicit private chat permission.')
            ident=uuid_key(b['device'])
            with self.lock:
                if ident not in self.devices:reject(404,'Studio is not paired.')
                old=(self.devices[ident].get('chat_allowed',False),self.devices[ident].get('voice_allowed',False))
                self.devices[ident]['chat_allowed']=b['allowed']
                if not b['allowed']:self.devices[ident]['voice_allowed']=False
                try:self.save()
                except OSError:self.devices[ident]['chat_allowed'],self.devices[ident]['voice_allowed']=old;reject(500,'Could not save private chat permission.')
                if not b['allowed'] and self.private_chat:self.private_chat.clear_device(ident)
                return self.state()
        if op=='voice-permission':
            if set(b)!={'device','allowed'} or type(b.get('allowed')) is not bool:reject(400,'Choose a Studio and explicit linked voice permission.')
            ident=uuid_key(b['device'])
            with self.lock:
                if ident not in self.devices:reject(404,'Studio is not paired.')
                if b['allowed'] and not self.devices[ident].get('chat_allowed'):reject(409,'Enable private assistant chat for this Studio first.')
                old=self.devices[ident].get('voice_allowed',False);self.devices[ident]['voice_allowed']=b['allowed']
                try:self.save()
                except OSError:self.devices[ident]['voice_allowed']=old;reject(500,'Could not save linked voice permission.')
                if not b['allowed'] and self.linked_voice:self.linked_voice.clear_device(ident)
                return self.state()
        if op=='settings':
            with self.lock:
                if set(b)-{'selected','voice_enabled','release_url','release_sha256'}:reject(400,'Unexpected companion settings.')
                before=(self.selected,self.voice_enabled,self.release_url,self.release_sha256)
                selected,voice_enabled,url,sha=before
                if 'selected' in b:
                    if b['selected'] is None:selected=None
                    else:
                        selected=uuid_key(b['selected'])
                        if selected not in self.devices:reject(404,'Studio not paired.')
                if 'voice_enabled' in b:
                    if type(b['voice_enabled']) is not bool:reject(400,'Invalid voice setting.')
                    voice_enabled=b['voice_enabled']
                if 'release_url' in b or 'release_sha256' in b:
                    url=b.get('release_url',url);sha=b.get('release_sha256',sha)
                    if url=='' and sha=='':pass
                    elif not safe_release_url(url) or not isinstance(sha,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',sha):reject(400,'Enter a public HTTPS release URL without credentials/query and exact 64-character SHA-256, or clear both.')
                    else:sha=sha.lower()
                self.selected,self.voice_enabled,self.release_url,self.release_sha256=selected,voice_enabled,url,sha
                try:self.save()
                except OSError:self.selected,self.voice_enabled,self.release_url,self.release_sha256=before;reject(500,'Could not save companion settings.')
                return self.state()
        if op=='install-bundled':return self.install_bundled(b)
        reject(404,'Unknown Studio companion action.')
    def windows_native(self):
        return os.name=='nt' and os.environ.get('FREDDY_NATIVE_DESKTOP')=='1'
    def installed_studio(self):
        if os.name!='nt':return False
        import winreg
        candidates=[]
        for key,value in ((r'Software\FreddyStreamStudio','InstallDir'),(r'Software\Microsoft\Windows\CurrentVersion\Uninstall\FreddyStreamStudio','InstallLocation')):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key) as k:
                    raw,kind=winreg.QueryValueEx(k,value)
                    if kind in (winreg.REG_SZ,winreg.REG_EXPAND_SZ) and isinstance(raw,str):candidates.append(Path(os.path.expandvars(raw)))
            except OSError:pass
        if os.environ.get('LOCALAPPDATA'):candidates.append(Path(os.environ['LOCALAPPDATA'])/'Programs'/'Freddy Stream Studio')
        for root in candidates:
            try:
                if not root.is_absolute() or not root.is_dir():continue
                root=root.resolve()
                manifest=root/'app'/'version.json';launcher=root/'app'/'launch.pyw';exe=root/'runtime'/'pythonw.exe'
                if not all(f.is_file() and f.resolve().is_relative_to(root) for f in (manifest,launcher,exe)):continue
                if manifest.stat().st_size>65536:continue
                v=json.loads(manifest.read_text(encoding='utf-8'))
                if v.get('product')=='Freddy Stream Studio' and v.get('version')=='V1':return True
            except (OSError,ValueError,AttributeError):pass
        return False
    def bundled(self):
        # Public source review does not execute optional bundled installers.
        return None
        if not self.windows_native():return None
        folder=self.root/'companion';exe=folder/'Freddy-Stream-Studio-Setup.exe';manifest=folder/'studio-release.json'
        try:
            if not folder.is_dir() or not exe.is_file() or not manifest.is_file() or folder.is_symlink() or exe.is_symlink() or manifest.is_symlink():return None
            if exe.resolve().parent!=folder.resolve() or manifest.resolve().parent!=folder.resolve() or folder.resolve().parent!=self.root.resolve():return None
            if manifest.stat().st_size>4096 or not 1_000_000<=exe.stat().st_size<=512_000_000:return None
            meta=json.loads(manifest.read_text(encoding='utf-8'));sha=meta.get('sha256')
            if not isinstance(sha,str) or not re.fullmatch(r'[a-fA-F0-9]{64}',sha):return None
            return exe,sha.lower()
        except (OSError,ValueError,AttributeError):return None
    def install_state(self):
        now=time.monotonic()
        if self.install_cache and now-self.install_cache[0]<5:return dict(self.install_cache[1])
        result={'installed':self.installed_studio(),'bundled_available':self.bundled() is not None,'native_windows':self.windows_native()}
        self.install_cache=(now,result);return dict(result)
    def install_bundled(self,b):
        if not self.windows_native() or b!={'confirm':True}:reject(403,'Bundled installation requires an explicit local Windows confirmation.')
        if not self.install_lock.acquire(blocking=False):reject(409,'Another Studio installer request is being checked.')
        try:
            item=self.bundled()
            if not item:reject(404,'Bundled Studio installer is not included. Use the verified release download or install Studio manually.')
            path,expected=item;h=hashlib.sha256()
            with path.open('rb') as f:
                if f.read(2)!=b'MZ':reject(400,'Bundled file is not a Windows executable.')
                f.seek(0)
                for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
            if not hmac.compare_digest(h.hexdigest(),expected):reject(400,'Bundled Studio installer SHA-256 mismatch. Installation refused.')
            import subprocess
            if getattr(self,'installer_process',None) is not None and self.installer_process.poll() is None:reject(409,'Studio installer is already open.')
            self.installer_process=subprocess.Popen([str(path)],cwd=str(path.parent),shell=False)
            return {'started':True,'message':'Opened the verified optional Stream Studio installer. Follow its setup wizard; installation has not yet been confirmed.'}
        except OSError:reject(500,'Windows could not start the verified Studio installer.')
        finally:self.install_lock.release()
