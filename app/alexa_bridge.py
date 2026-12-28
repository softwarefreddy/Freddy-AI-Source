"""Private owner-controlled Alexa skill gateway. Never exposes Freddy's main HTTP server."""
import base64, collections, hashlib, hmac, http.client, json, os, re, secrets, subprocess, sys, tempfile, threading, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
PORT=8790
NO_WINDOW={"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}
SKILL=re.compile(r'amzn1\.ask\.skill\.[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\Z',re.I)
MODEL=re.compile(r'[A-Za-z0-9_.:/-]{1,150}\Z')
class AlexaError(Exception):pass
def read(path):
    try:
        with path.open() as f:return json.load(f)
    except (OSError,ValueError):return {}
def write(path,data):
    path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,delete=False) as f:
        json.dump(data,f,ensure_ascii=False);name=f.name
    os.chmod(name,0o600);os.replace(name,path)
def unlink(p):
    try:p.unlink()
    except FileNotFoundError:pass
def prefix():
    # Installed package 1.3.0 has a documented regex bug on OpenSSL 3.0.10+.
    # Apply only upstream version-parser fix in this isolated environment.
    import sysconfig
    root=Path(sysconfig.get_paths()['purelib'])/'oscrypto'/'_openssl'
    for name in ('_libcrypto_cffi.py','_libcrypto_ctypes.py'):
        p=root/name
        if p.is_file():
            s=p.read_text()
            old=r'\\d\\.\\d\\.\\d';new=r'\\d+\\.\\d+\\.\\d+'
            if old in s:p.write_text(s.replace(old,new))
    from ask_sdk_webservice_support.verifier import RequestVerifier,TimestampVerifier
    from ask_sdk_core.serialize import DefaultSerializer
    from ask_sdk_model import RequestEnvelope
    assert RequestVerifier() and TimestampVerifier() and DefaultSerializer() and RequestEnvelope
class Manager:
    def __init__(self,data,root):
        self.dir=Path(data)/'alexa';self.root=Path(root);self.lock=threading.RLock();self.proc=None;self.installing=False;self.progress='Not installed'
        self.python=self.dir/'venv'/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
    def running(self):
        return self.proc is not None and self.proc.poll() is None
    def status(self):
        with self.lock:
            c=read(self.dir/'config.json');p=read(self.dir/'pending.json');paired=read(self.dir/'paired.json');armed=read(self.dir/'armed.json')
            ready=read(self.dir/'ready.json')
            running=self.running();installed=(self.dir/'sdk-ready.json').is_file() and self.python.is_file()
            if self.proc is not None and not running:self.progress='Connector stopped. Check port 8790 or reinstall the SDK if needed.';self.proc=None
            return {'installed':installed,'installing':self.installing,'status':('Listening on 127.0.0.1:8790' if running and ready.get('pid')==self.proc.pid else 'Starting connector…' if running else self.progress),'running':running,'ready':bool(running and ready.get('pid')==self.proc.pid),'skill_id':c.get('skill_id',''),'model':c.get('model',''),'paired':bool(paired.get('user_hash')),'armed':armed.get('expires',0)>time.time(),'pending_code':p.get('code','') if p.get('expires',0)>time.time() else ''}
    def install(self):
        with self.lock:
            if self.installing or self.running():raise AlexaError('Stop the connector before installing.')
            self.installing=True;self.progress='Installing Amazon request-verification SDK…';self.dir.mkdir(mode=0o700,parents=True,exist_ok=True);unlink(self.dir/'sdk-ready.json')
        def work():
            try:
                with (self.dir/'install.log').open('w') as log:
                    env={**os.environ,'PIP_DISABLE_PIP_VERSION_CHECK':'1','PIP_CONFIG_FILE':os.devnull,'PIP_INDEX_URL':'https://pypi.org/simple','UV_NO_CONFIG':'1','UV_INDEX_URL':'https://pypi.org/simple'}
                    env.pop('PIP_EXTRA_INDEX_URL',None);env.pop('UV_EXTRA_INDEX_URL',None)
                    packages=['ask-sdk-core==1.19.0','ask-sdk-webservice-support==1.3.3','oscrypto==1.3.0']
                    if sys.platform=='win32':
                        uv=next((self.root.parent/'runtime'/'uv').rglob('uv.exe'),None)
                        if uv is None:raise AlexaError('Repair Freddy’s private Python runtime.')
                        if not self.python.is_file():subprocess.run([str(uv),'venv','--python',str(Path(sys.executable).with_name('python.exe')),str(self.dir/'venv')],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180,env=env,**NO_WINDOW)
                        subprocess.run([str(uv),'pip','install','--python',str(self.python),'--index-url','https://pypi.org/simple',*packages],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=420,env=env,**NO_WINDOW)
                    else:
                        subprocess.run([sys.executable,'-m','venv',str(self.dir/'venv')],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180,env=env)
                        subprocess.run([str(self.python),'-m','pip','install','--no-input',*packages],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=420,env=env)
                    subprocess.run([str(self.python),str(self.root/'alexa_bridge.py'),'--check'],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=30,**NO_WINDOW)
                write(self.dir/'sdk-ready.json',{'ready':True});self.progress='SDK installed. Enter skill ID and start connector.'
            except Exception:self.progress='SDK setup failed. Check alexa/install.log in Freddy’s data folder, or repair Freddy’s private Python runtime and retry.'
            finally:self.installing=False
        threading.Thread(target=work,daemon=True).start();return self.status()
    def stop(self):
        with self.lock:
            p=self.proc;self.proc=None
            if p and p.poll() is None:
                p.terminate()
                try:p.wait(timeout=3)
                except subprocess.TimeoutExpired:p.kill();p.wait(timeout=3)
            unlink(self.dir/'ready.json');unlink(self.dir/'armed.json');unlink(self.dir/'pending.json');self.progress='Connector stopped.'
        return self.status()
    def action(self,name,b,models):
        if name=='status':return self.status()
        if b.get('confirm') is not True:raise AlexaError('Confirm this Alexa connector operation.')
        if name=='install':return self.install()
        if name=='stop':return self.stop()
        with self.lock:
            if name=='start':
                if self.running():raise AlexaError('Stop the connector first.')
                if self.installing or not self.status()['installed']:raise AlexaError('Install the Amazon verification SDK first.')
                skill=b.get('skill_id','');model=b.get('model','')
                if not isinstance(skill,str) or not SKILL.fullmatch(skill):raise AlexaError('Enter the full Alexa Skill ID.')
                if not isinstance(model,str) or (model and (not MODEL.fullmatch(model) or model not in models())):raise AlexaError('Select an installed local model.')
                old=read(self.dir/'config.json')
                if old.get('skill_id')!=skill:unlink(self.dir/'paired.json')
                write(self.dir/'config.json',{'skill_id':skill,'model':model});unlink(self.dir/'ready.json');unlink(self.dir/'armed.json');unlink(self.dir/'pending.json')
                with (self.dir/'bridge.log').open('w') as log:
                    self.proc=subprocess.Popen([str(self.python),'-u',str(self.root/'alexa_bridge.py'),'--worker',str(self.dir),str(os.getpid())],stdout=log,stderr=subprocess.STDOUT,**NO_WINDOW)
                self.progress='Starting connector…';return self.status()
            if name=='forget':
                unlink(self.dir/'paired.json');unlink(self.dir/'pending.json');unlink(self.dir/'armed.json');return self.status()
            if not self.running():raise AlexaError('Start the connector first.')
            if name=='arm':
                if read(self.dir/'paired.json').get('user_hash'):raise AlexaError('Already paired. Forget the existing account to pair a different one.')
                unlink(self.dir/'pending.json');write(self.dir/'armed.json',{'expires':time.time()+300});return self.status()
            if name=='approve':
                p=read(self.dir/'pending.json');code=b.get('code')
                if not isinstance(code,str) or not re.fullmatch(r'\d{6}',code) or not hmac.compare_digest(code,str(p.get('code',''))) or p.get('expires',0)<=time.time() or not re.fullmatch(r'[a-f0-9]{64}',str(p.get('user_hash',''))):raise AlexaError('Pairing code expired or does not match.')
                write(self.dir/'paired.json',{'user_hash':p['user_hash']});unlink(self.dir/'pending.json');unlink(self.dir/'armed.json');return self.status()
            raise AlexaError('Unknown Alexa action.')

def response(speech='',end=True):
    r={'shouldEndSession':end}
    if speech:r['outputSpeech']={'type':'PlainText','text':speech[:1500]}
    if speech and not end:r['reprompt']={'outputSpeech':{'type':'PlainText','text':'Say ask, followed by a question.'}}
    return {'version':'1.0','response':r}
def local_request(path,body=None,timeout=.8):
    c=http.client.HTTPConnection('127.0.0.1',int(os.environ.get('FREDDY_OLLAMA_PORT','11435')),timeout=timeout)
    try:
        c.request('POST' if body is not None else 'GET',path,body=json.dumps(body) if body is not None else None,headers={'Content-Type':'application/json'})
        r=c.getresponse();raw=r.read(1_000_001)
        if r.status!=200 or len(raw)>1_000_000:raise ValueError()
        return json.loads(raw)
    finally:c.close()
def answer(question,model):
    if not question.strip():return 'Please say ask, followed by your question.'
    try:
        names=[m['name'] for m in local_request('/api/tags').get('models',[]) if isinstance(m,dict) and isinstance(m.get('name'),str) and 'cloud' not in m['name'].lower() and not m.get('remote_host') and not m.get('remote_model') and not re.search(r'(?i)(?:embed|nomic|rerank)',m['name'])]
        selected=next((m for m in (model,'qwen2.5:1.5b','qwen2.5:3b','qwen2.5:0.5b','llama3.2:1b','llama3.2:3b') if m in names),None)
        if not selected:return 'Select an installed fast local model in Freddy’s Alexa Connector first.'
        r=local_request('/api/chat',{'model':selected,'stream':False,'keep_alive':'15m','options':{'num_ctx':1024,'num_predict':64,'temperature':.3},'messages':[{'role':'system','content':'You are Freddy, a friendly Canadian private AI question answering assistant for an Echo device. Answer directly in one or two short spoken sentences. Do not use markdown, links, SSML, claim to perform actions, or reveal private data. You have no connected tools or owner history. If uncertain say so.'},{'role':'user','content':question[:400]}]},timeout=4.3)
        text=r.get('message',{}).get('content','')
        if not isinstance(text,str):raise ValueError()
        text=re.sub(r'[\x00-\x1f<>#*_`]+',' ',text)
        text=' '.join(text.split()).strip()[:400]
        return text or 'I could not prepare a short reply. Try asking again.'
    except Exception:return 'My local AI is busy or still waking up. Please try again shortly.'

class Processor:
    def __init__(self,d):
        self.d=d;self.lock=threading.Lock();self.seen=collections.OrderedDict()
    def handle(self,e):
        # Called only AFTER SDK signature and timestamp verification.
        cfg=read(self.d/'config.json');req=e.get('request',{});context=e.get('context',{}).get('System',{});sess=e.get('session') or {}
        sid=context.get('application',{}).get('applicationId')
        if not isinstance(sid,str) or not hmac.compare_digest(sid,str(cfg.get('skill_id',''))):raise AlexaError('Wrong skill.')
        if sess.get('application') and sess['application'].get('applicationId')!=sid:raise AlexaError('Wrong session skill.')
        uid=context.get('user',{}).get('userId')
        if not isinstance(uid,str) or not uid or len(uid)>250 or (sess.get('user') and sess['user'].get('userId')!=uid):raise AlexaError('Invalid account.')
        rid=req.get('requestId')
        if not isinstance(rid,str) or not rid or len(rid)>250:raise AlexaError('Invalid request ID.')
        if not self.lock.acquire(blocking=False):return response('Freddy is busy. Please try again.')
        try:
            if rid in self.seen:return self.seen[rid]
            out=self.dispatch(cfg,req,hashlib.sha256(uid.encode()).hexdigest())
            self.seen[rid]=out
            while len(self.seen)>256:self.seen.popitem(last=False)
            return out
        finally:self.lock.release()
    def dispatch(self,cfg,req,user_hash):
        typ=req.get('type');intent=req.get('intent') or {};name=intent.get('name','')
        if typ=='SessionEndedRequest':return response()
        if name in ('AMAZON.StopIntent','AMAZON.CancelIntent'):return response('Goodbye.')
        paired=read(self.d/'paired.json').get('user_hash','')
        if not paired:
            if read(self.d/'armed.json').get('expires',0)<=time.time():return response('Open Freddy’s Alexa Connector and enable pairing first.')
            if typ!='LaunchRequest':return response('Say Alexa, open Freddy Assistant to pair your account.')
            pending=read(self.d/'pending.json')
            if pending.get('expires',0)>time.time() and pending.get('user_hash')!=user_hash:return response('A pairing request is already waiting. Try again after it expires.')
            code=pending['code'] if pending.get('expires',0)>time.time() and pending.get('user_hash')==user_hash else f'{secrets.randbelow(1000000):06d}'
            write(self.d/'pending.json',{'code':code,'user_hash':user_hash,'expires':time.time()+120})
            return response('Your pairing code is '+', '.join(code)+'. Enter it in your private Freddy Alexa Connector and approve pairing.')
        if not hmac.compare_digest(paired,user_hash):return response('This account is not paired with Freddy.')
        if typ=='LaunchRequest':return response('Freddy online. Say ask, followed by your question.',False)
        if typ=='IntentRequest' and name=='AskFreddyIntent':
            q=(intent.get('slots') or {}).get('question',{}).get('value','')
            if not isinstance(q,str):q=''
            return response(answer(q,cfg.get('model','')))
        return response('Try saying ask, followed by a question.',False)

def run_worker(d,parent):
    from ask_sdk_webservice_support.verifier import RequestVerifier,TimestampVerifier
    from ask_sdk_core.serialize import DefaultSerializer
    from ask_sdk_model import RequestEnvelope
    class BoundedCertVerifier(RequestVerifier):
        # Amazon SDK checks the signature, chain, certificate usage, SAN and expiry.
        # Restrict network lookup to exact Amazon certificate host, reject redirects,
        # bound response size/time and cache only a few chains.
        def __init__(self):
            super().__init__();self.cache=collections.OrderedDict();self.guard=threading.Lock()
        def _load_cert_chain(self,url):
            u=urlsplit(url)
            if u.scheme!='https' or u.hostname!='s3.amazonaws.com' or u.port not in (None,443) or u.username or u.password or u.query or u.fragment or not re.fullmatch(r'/echo\.api/[A-Za-z0-9._/-]+\.pem',u.path) or '..' in u.path:raise ValueError('Invalid Alexa certificate URL.')
            with self.guard:
                old=self.cache.get(url)
                if old and time.monotonic()-old[0]<300:return old[1]
            c=http.client.HTTPSConnection('s3.amazonaws.com',443,timeout=2)
            try:
                c.request('GET',u.path);r=c.getresponse();raw=r.read(131073)
                if r.status!=200 or len(raw)>131072:raise ValueError('Invalid Alexa certificate.')
            finally:c.close()
            with self.guard:
                self.cache[url]=(time.monotonic(),raw)
                while len(self.cache)>8:self.cache.popitem(last=False)
            return raw
    verifier=BoundedCertVerifier();stamp=TimestampVerifier();serializer=DefaultSerializer();proc=Processor(d)
    gate=threading.BoundedSemaphore(4)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_json(self,status,result):
            raw=json.dumps(result).encode();self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
        def do_GET(self):
            self.send_json(404,{'error':'Not found.'})
        def do_POST(self):
            if self.path!='/alexa':self.send_json(404,{'error':'Not found.'});return
            if not gate.acquire(blocking=False):self.send_json(429,{'error':'Busy.'});return
            try:
                self.connection.settimeout(3)
                fields=self.headers.get_all('Content-Length') or []
                cert=self.headers.get_all('SignatureCertChainUrl') or []
                sig=self.headers.get_all('Signature-256') or []
                if len(fields)!=1 or len(cert)!=1 or len(sig)!=1 or self.headers.get('Transfer-Encoding') or len(cert[0])>1024 or len(sig[0])>1024:raise ValueError()
                n=int(fields[0])
                if not 1<=n<=32768:raise ValueError()
                raw=self.rfile.read(n)
                if len(raw)!=n:raise ValueError()
                text=raw.decode('utf-8');e=json.loads(text)
                envelope=serializer.deserialize(payload=text,obj_type=RequestEnvelope)
                # Both verifications are mandatory before dispatching anything.
                stamp.verify(headers=dict(self.headers),serialized_request_env=text,deserialized_request_env=envelope)
                verifier.verify(headers=dict(self.headers),serialized_request_env=text,deserialized_request_env=envelope)
                result=proc.handle(e);self.send_json(200,result)
            except (BrokenPipeError,ConnectionResetError):pass
            except Exception:
                try:self.send_json(400,{'error':'Invalid Alexa request.'})
                except OSError:pass
            finally:gate.release()
    class Server(ThreadingHTTPServer):
        daemon_threads=True
    server=Server(('127.0.0.1',PORT),Handler);write(d/'ready.json',{'pid':os.getpid()})
    def watchdog():
        if sys.platform=='win32':
            import ctypes
            from ctypes import wintypes
            kernel=ctypes.windll.kernel32
            kernel.OpenProcess.argtypes=(wintypes.DWORD,wintypes.BOOL,wintypes.DWORD);kernel.OpenProcess.restype=wintypes.HANDLE
            kernel.WaitForSingleObject.argtypes=(wintypes.HANDLE,wintypes.DWORD);kernel.WaitForSingleObject.restype=wintypes.DWORD
            kernel.CloseHandle.argtypes=(wintypes.HANDLE,)
            handle=kernel.OpenProcess(0x00100000,False,parent)
            if handle:
                try:kernel.WaitForSingleObject(handle,0xffffffff)
                finally:kernel.CloseHandle(handle)
            os._exit(0)
        while True:
            if os.getppid()!=parent:os._exit(0)
            time.sleep(2)
    threading.Thread(target=watchdog,daemon=True).start()
    print('Alexa gateway listening on loopback',flush=True)
    try:server.serve_forever()
    finally:unlink(d/'ready.json');server.server_close()
if __name__=='__main__':
    if sys.argv[1:]==['--check']:prefix()
    elif len(sys.argv)==4 and sys.argv[1]=='--worker':run_worker(Path(sys.argv[2]),int(sys.argv[3]))
    else:raise SystemExit('Freddy Alexa Connector is managed by the owner interface.')
