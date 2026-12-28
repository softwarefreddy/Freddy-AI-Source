"""Ephemeral speech for a paired Studio's own completed private reply only."""
import base64,io,math,re,threading,time,uuid,wave
from studio_companion import BridgeError,reject,uuid_key,clean
MAX_TEXT=1800
MAX_WAV=5*1024*1024
MAX_AUDIO_JOBS=8
TTL=180
TIMEOUT=90
TERMINAL={'done','failed','cancelled'}
def checked_wav(raw):
    if not isinstance(raw,(bytes,bytearray)) or not 44<=len(raw)<=MAX_WAV:reject(502,'Voice audio exceeded the allowed 5 MiB limit or was invalid.')
    raw=bytes(raw)
    if raw[:4]!=b'RIFF' or raw[8:12]!=b'WAVE' or int.from_bytes(raw[4:8],'little')+8!=len(raw):reject(502,'The voice engine returned an invalid WAV container.')
    try:
        with wave.open(io.BytesIO(raw),'rb') as w:
            channels=w.getnchannels();width=w.getsampwidth();rate=w.getframerate();frames=w.getnframes()
            if w.getcomptype()!='NONE' or channels not in (1,2) or width!=2 or not 8000<=rate<=48000 or not 0<frames<=rate*180:
                reject(502,'Voice engine must return mono/stereo 16-bit PCM WAV at 8–48 kHz.')
            payload=w.readframes(frames)
            if len(payload)!=frames*channels*width:reject(502,'Voice WAV data is incomplete.')
    except (wave.Error,EOFError,ValueError,OverflowError):reject(502,'The voice engine returned malformed PCM WAV.')
    return raw
class LinkedStudioVoice:
    def __init__(self,bridge,installed,synth):
        self.bridge=bridge;self.installed=installed;self.synth=synth
        self.jobs={};self.active=set();self.last={}
    def clear_device(self,device):
        self.last.pop(device,None)
        for key in [k for k,j in self.jobs.items() if j['device']==device]:self.jobs.pop(key,None)
    def prune(self):
        now=time.time()
        for j in self.jobs.values():
            if j['state'] not in TERMINAL and now-j['created']>TIMEOUT:
                j['state']='failed';j['error']='Linked voice timed out; the local engine may still be winding down.';j['finished']=now
        for key,j in list(self.jobs.items()):
            if j['state'] in TERMINAL and now-j.get('finished',now)>TTL:self.jobs.pop(key,None)
        while len(self.jobs)>=MAX_AUDIO_JOBS:
            k=next((k for k,j in self.jobs.items() if j['state'] in TERMINAL),None)
            if k is None:break
            self.jobs.pop(k,None)
    def permitted(self,device,auth):
        ident=self.bridge.authenticate(device,auth);entry=self.bridge.devices[ident]
        if not entry.get('chat_allowed') or not entry.get('voice_allowed'):
            reject(403,'Linked server voices are disabled. Enable private chat and linked voice playback for this Studio in Freddy AI.')
        return ident
    def voice_list(self):
        raw=self.installed()
        if not isinstance(raw,dict):reject(502,'Could not list installed Freddy voices.')
        voices=[];seen=set()
        for v in raw.get('voices',[]):
            if not isinstance(v,dict):continue
            ident=v.get('id');label=clean(v.get('label'),120)
            if not isinstance(ident,str) or len(ident)>100 or not re.fullmatch(r'[A-Za-z0-9_.:-]+',ident) or not label or ident in seen:continue
            seen.add(ident);voices.append({'id':ident,'label':label})
            if len(voices)>=64:break
        default=raw.get('default_voice')
        return {'voices':voices,'default_voice':default if default in seen else None}
    def public(self,j):
        r={'audio_job_id':j['audio_job_id'],'state':j['state'],'voice_id':j['voice_id']}
        if j['state'] in ('failed','cancelled'):r['error']=j.get('error','Linked voice cancelled.')
        return r
    def action(self,op,b,auth):
        schemas={'list':{'device'},'start':{'device','job_id','voice_id','request_id'},'status':{'device','audio_job_id'},'cancel':{'device','audio_job_id'},'audio':{'device','audio_job_id'}}
        if not isinstance(b,dict) or op not in schemas or set(b)!=schemas[op]:reject(400,'Invalid linked voice request.')
        with self.bridge.lock:
            ident=self.permitted(b.get('device'),auth);self.prune()
            if op=='list':return self.voice_list()
            if op in ('status','cancel','audio'):
                key=b.get('audio_job_id')
                if not isinstance(key,str) or not re.fullmatch(r'[a-f0-9]{32}',key):reject(400,'Invalid linked voice job identifier.')
                j=self.jobs.get(key)
                if not j or j['device']!=ident:reject(404,'Linked voice job not found or expired.')
                if op=='cancel' and j['state'] not in ('failed','cancelled'):
                    j.pop('audio',None);j['state']='cancelled';j['error']='Cancelled; any running engine reply will be discarded.';j['finished']=time.time()
                if op=='audio':
                    if j['state']!='done' or not isinstance(j.get('audio'),bytes):reject(409,'Voice audio is not ready, expired or was cancelled.')
                    raw=j['audio']
                    return {'audio_job_id':key,'voice_id':j['voice_id'],'mime':'audio/wav','bytes':len(raw),'audio_b64':base64.b64encode(raw).decode('ascii')}
                return self.public(j)
            chat_id=b.get('job_id')
            if not isinstance(chat_id,str) or not re.fullmatch(r'[a-f0-9]{32}',chat_id):reject(400,'Invalid completed private reply identifier.')
            private=self.bridge.private_chat
            if not private:reject(409,'Private assistant chat is unavailable.')
            private.prune();source=private.jobs.get(chat_id)
            if not source or source.get('device')!=ident or source.get('state')!='done':reject(404,'A completed private reply from this Studio is required.')
            text=source.get('reply')
            if not isinstance(text,str) or not text.strip():reject(409,'The completed reply is empty.')
            if len(text)>MAX_TEXT:reject(413,'This reply is too long for linked voice playback. Ask Freddy for a shorter answer (up to 1,800 characters).')
            requested=b.get('voice_id')
            if not isinstance(requested,str) or len(requested)>100:reject(400,'Choose an installed Freddy voice.')
            info=self.voice_list();voice_id=info['default_voice'] if requested=='default' else requested
            if not voice_id:reject(409,'The configured default Freddy voice is not installed. Choose an available voice or install it in Freddy AI.')
            if voice_id not in {v['id'] for v in info['voices']}:reject(400,'That voice is not installed on Freddy AI.')
            rid=uuid_key(b.get('request_id'))
            old=next((j for j in self.jobs.values() if j['device']==ident and j['request_id']==rid),None)
            if old:
                if old['chat_id']!=chat_id or old['voice_id']!=voice_id:reject(409,'Linked voice request identifier already used with a different reply or voice.')
                return self.public(old)
            if self.active:reject(409,'The local voice engine is busy. Wait for its current request to finish.')
            if len(self.jobs)>=MAX_AUDIO_JOBS:reject(429,'Linked voice queue is full. Wait and retry.')
            now=time.time()
            if now-self.last.get(ident,0)<2:reject(429,'Please wait two seconds before another linked voice request.')
            # Keep at most two transient audio replies per Studio.
            oldkeys=[k for k,j in self.jobs.items() if j['device']==ident and j['state'] in TERMINAL]
            for k in oldkeys[:-1]:self.jobs.pop(k,None)
            key=uuid.uuid4().hex;j={'audio_job_id':key,'device':ident,'chat_id':chat_id,'request_id':rid,'voice_id':voice_id,'state':'queued','created':now}
            self.jobs[key]=j;self.active.add(ident);self.last[ident]=now
            threading.Thread(target=self.run,args=(ident,key,text,voice_id),daemon=True).start()
            return self.public(j)
    def granted(self,ident,key):
        entry=self.bridge.devices.get(ident,{})
        j=self.jobs.get(key)
        return bool(entry.get('chat_allowed') and entry.get('voice_allowed') and j and j['state'] not in TERMINAL)
    def run(self,ident,key,text,voice_id):
        try:
            with self.bridge.lock:
                if not self.granted(ident,key):return
                self.jobs[key]['state']='running'
            raw=checked_wav(self.synth(text,voice_id))
            with self.bridge.lock:
                if not self.granted(ident,key):return
                j=self.jobs[key]
                if time.time()-j['created']>TIMEOUT:
                    j['state']='failed';j['error']='Linked voice timed out.';j['finished']=time.time();return
                # Refuse a late speech result when its source reply was cleared.
                source=self.bridge.private_chat.jobs.get(j['chat_id'])
                if not source or source['device']!=ident or source['state']!='done':
                    j['state']='cancelled';j['error']='Private reply expired or was cleared.';j['finished']=time.time();return
                j['state']='done';j['audio']=raw;j['finished']=time.time()
        except Exception as exc:
            with self.bridge.lock:
                if self.granted(ident,key):
                    j=self.jobs[key];j['state']='failed';j['error']=clean(str(exc),240) if isinstance(exc,BridgeError) else 'The installed local voice engine could not synthesize this reply.';j['finished']=time.time()
        finally:
            with self.bridge.lock:self.active.discard(ident)
