"""Bounded private companion chat; no viewer/browser/workspace/tool context."""
import hashlib,threading,time,uuid,re
from studio_companion import BridgeError,reject,uuid_key,parse_owner_voice
MAX_TEXT=2000
MAX_REPLY=6000
MAX_JOBS=48
MAX_TURNS=8
CONTEXT_CHARS=12000
TIMEOUT=120
TERMINAL={'done','failed','cancelled'}
def bounded_text(value,limit):
    if not isinstance(value,str):return ''
    return ''.join(c for c in value if c.isprintable() or c in '\n\t')[:limit].strip()
class PrivateStudioChat:
    def __init__(self,bridge,generate):
        self.bridge=bridge;self.generate=generate
        self.jobs={};self.history={};self.active=set();self.last={}
    def public(self,j):
        result={'job_id':j['job_id'],'state':j['state']}
        if j['state']=='done':result['reply']=j['reply']
        if j['state'] in ('failed','cancelled'):result['error']=j.get('error','Request cancelled.')
        return result
    def clear_device(self,device):
        # Caller holds the shared bridge RLock. Running model work is allowed
        # to wind down but its result and dialog history are not retained.
        self.history.pop(device,None);self.last.pop(device,None)
        if getattr(self.bridge,"linked_voice",None):self.bridge.linked_voice.clear_device(device)
        for key in [k for k,j in self.jobs.items() if j['device']==device]:self.jobs.pop(key,None)
    def prune(self):
        now=time.time()
        for j in self.jobs.values():
            if j['state'] not in TERMINAL and now-j['created']>TIMEOUT:
                j['state']='failed';j['error']='Private chat timed out. The local model may still be winding down.';j['finished']=now
        for key,j in list(self.jobs.items()):
            if j['state'] in TERMINAL and now-j.get('finished',now)>600:self.jobs.pop(key,None)
        while len(self.jobs)>=MAX_JOBS:
            key=next((k for k,j in self.jobs.items() if j['state'] in TERMINAL),None)
            if key is None:break
            self.jobs.pop(key,None)
    def permitted(self,device,auth):
        ident=self.bridge.authenticate(device,auth)
        if not self.bridge.devices[ident].get('chat_allowed',False):reject(403,'Private assistant chat is disabled for this Studio. Enable it in the Freddy AI owner Companion panel.')
        return ident
    def action(self,op,b,auth):
        if not isinstance(b,dict):reject(400,'Expected private chat object.')
        expected={'send':{'device','text','request_id'},'status':{'device','job_id'},'cancel':{'device','job_id'},'clear':{'device'}}
        if op not in expected or set(b)!=expected[op]:reject(400,'Invalid private companion chat request.')
        with self.bridge.lock:
            ident=self.permitted(b.get('device'),auth);self.prune()
            if op=='clear':
                if ident in self.active:reject(409,'Wait for the active local request to finish before clearing private chat.')
                self.clear_device(ident);return {'cleared':True}
            if op in ('status','cancel'):
                key=b.get('job_id')
                if not isinstance(key,str) or not re.fullmatch(r'[a-f0-9]{32}',key):reject(400,'Invalid private-chat job identifier.')
                j=self.jobs.get(key)
                if not j or j['device']!=ident:reject(404,'Private chat job not found or expired.')
                if op=='cancel' and j['state'] not in TERMINAL:
                    j['state']='cancelled';j['error']='Cancelled. If the local model is still running, its reply will be discarded.';j['finished']=time.time()
                return self.public(j)
            raw=b.get('text')
            if not isinstance(raw,str) or not 1<=len(raw)<=MAX_TEXT:reject(400,'Enter 1–2,000 characters of private text.')
            text=bounded_text(raw,MAX_TEXT)
            if not text:reject(400,'Enter a nonempty private message.')
            rid=uuid_key(b.get('request_id'));digest=hashlib.sha256(text.encode('utf-8')).hexdigest()
            old=next((j for j in self.jobs.values() if j['device']==ident and j['request_id']==rid),None)
            if old:
                if old['digest']!=digest:reject(409,'Private chat request identifier already used with different text.')
                return self.public(old)
            if ident in self.active:reject(409,'One private chat request at a time. The previous local model request may still be winding down.')
            if len(self.jobs)>=MAX_JOBS:reject(429,'Private chat limit reached. Wait and retry.')
            now=time.time()
            if now-self.last.get(ident,0)<2:reject(429,'Please wait two seconds before another private chat request.')
            key=uuid.uuid4().hex;j={'job_id':key,'device':ident,'request_id':rid,'digest':digest,'state':'queued','created':now}
            self.jobs[key]=j;self.active.add(ident);self.last[ident]=now
            # Only this device's ephemeral private context enters the model.
            history=[dict(m) for m in self.history.get(ident,[])]
            threading.Thread(target=self.run,args=(ident,key,text,history),daemon=True).start()
            return self.public(j)
    def run(self,ident,key,text,history):
        try:
            with self.bridge.lock:
                j=self.jobs.get(key)
                if not j or j['state'] in TERMINAL or not self.bridge.devices.get(ident,{}).get('chat_allowed'):return
                j['state']='running'
            command=parse_owner_voice(text)
            if command:
                # The existing independent owner control grant and target still
                # govern deterministic commands. Never use LLM-generated actions.
                with self.bridge.lock:
                    j=self.jobs.get(key)
                    if not j or j['state'] in TERMINAL or not self.bridge.devices.get(ident,{}).get('chat_allowed'):return
                    if command['action']=='help':
                        reply='Begin with Stream Studio: play pad 1, play an exact sound name, stop all sounds, RGB effect [exact name], stop RGB, or status.'
                    elif not self.bridge.voice_enabled or self.bridge.selected!=ident:
                        reply='Private assistant chat is separate from Studio control. Enable owner chat/voice commands in Freddy AI and select this same Studio before using explicit sound/RGB commands.'
                    else:
                        try:
                            self.bridge.enqueue(ident,command['action'],command['args'])
                            reply='Requested '+command['action'].replace('_',' ')+' on this Studio. Waiting for its acknowledgement.'
                        except BridgeError as e:reply='Studio command was not queued: '+str(e)
            else:
                reply=self.generate([*history,{'role':'user','content':text}])
            reply=bounded_text(reply,MAX_REPLY)
            if not reply:raise BridgeError(502,'The local model returned an empty reply.')
            with self.bridge.lock:
                j=self.jobs.get(key)
                if not j or j['state'] in TERMINAL or not self.bridge.devices.get(ident,{}).get('chat_allowed'):return
                if time.time()-j['created']>TIMEOUT:
                    j['state']='failed';j['error']='Private chat timed out.';j['finished']=time.time();return
                j['state']='done';j['reply']=reply;j['finished']=time.time()
                messages=[*history,{'role':'user','content':text},{'role':'assistant','content':reply}][-MAX_TURNS*2:]
                while messages and sum(len(m['content']) for m in messages)>CONTEXT_CHARS:messages=messages[2:]
                self.history[ident]=messages
        except Exception as exc:
            with self.bridge.lock:
                j=self.jobs.get(key)
                if j and j['state'] not in TERMINAL and self.bridge.devices.get(ident,{}).get('chat_allowed'):
                    j['state']='failed';j['error']=bounded_text(str(exc),240) if isinstance(exc,BridgeError) else 'The local model could not respond. Check Freddy AI and the selected installed model.';j['finished']=time.time()
        finally:
            with self.bridge.lock:self.active.discard(ident)
