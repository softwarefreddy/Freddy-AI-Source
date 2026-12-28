"""Optional local TikFinity/Streamer.bot bridge. No TikTok credentials or direct service scraping."""
import base64, collections, hashlib, json, os, re, secrets, select, socket, struct, sys, threading, time, uuid
from twitch_live import Sidekick, TwitchError, risky, clean_reply, reply
class BridgeError(TwitchError):pass
ACTION='Freddy TikTok Reply'
PREFIX='[Freddy AI] '
HANDLE=re.compile(r'[A-Za-z0-9_.]{1,40}\Z')
MAX_FRAME=256*1024

class WS:
 """Bounded RFC6455 client connecting only to local desktop integrations."""
 def __init__(self,port):
  self.raw=socket.create_connection(('127.0.0.1',port),timeout=5);self.raw.settimeout(5);self.buf=b'';self.fragments=bytearray();self.fragmenting=False
  key=base64.b64encode(os.urandom(16)).decode()
  try:
   self.raw.sendall(f'GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n'.encode())
   while b'\r\n\r\n' not in self.buf:
    if len(self.buf)>16384:raise BridgeError('Unexpected local WebSocket response.')
    b=self.raw.recv(4096)
    if not b:raise BridgeError('Local WebSocket closed.')
    self.buf+=b
   header,self.buf=self.buf.split(b'\r\n\r\n',1);lines=header.decode('iso-8859-1').split('\r\n')
   heads={a.strip().lower():b.strip() for a,b in (x.split(':',1) for x in lines[1:] if ':' in x)}
   expected=base64.b64encode(hashlib.sha1((key+'258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()
   if not lines[0].startswith('HTTP/1.1 101 ') or heads.get('sec-websocket-accept')!=expected or heads.get('upgrade','').lower()!='websocket' or heads.get('sec-websocket-extensions'):raise BridgeError('Local WebSocket handshake failed.')
  except Exception:self.close();raise
 def read(self,n):
  while len(self.buf)<n:
   b=self.raw.recv(min(65536,n-len(self.buf)))
   if not b:raise BridgeError('Local WebSocket closed.')
   self.buf+=b
  out,self.buf=self.buf[:n],self.buf[n:];return out
 def frame(self,opcode,data):
  if len(data)>MAX_FRAME:raise BridgeError('Local WebSocket message too large.')
  key=os.urandom(4);n=len(data);header=bytes([0x80|opcode,0x80|n]) if n<126 else bytes([0x80|opcode,0xfe])+struct.pack('>H',n) if n<65536 else bytes([0x80|opcode,0xff])+struct.pack('>Q',n)
  self.raw.sendall(header+key+bytes(x^key[i%4] for i,x in enumerate(data)))
 def send(self,obj):self.frame(1,json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode())
 def recv(self,wait=1):
  deadline=time.monotonic()+wait
  while time.monotonic()<deadline:
   if not self.buf and not select.select([self.raw],[],[],max(0,deadline-time.monotonic()))[0]:return None
   h,h2=self.read(2);fin=bool(h&0x80);op=h&15;n=h2&127
   if h&0x70 or h2&0x80:raise BridgeError('Unexpected WebSocket frame.')
   if n==126:n=struct.unpack('>H',self.read(2))[0]
   elif n==127:n=struct.unpack('>Q',self.read(8))[0]
   if n>MAX_FRAME or (op>=8 and (not fin or n>125)):raise BridgeError('Local message exceeds limits.')
   data=self.read(n)
   if op==8:raise BridgeError('Local WebSocket disconnected.')
   if op==9:self.frame(10,data);continue
   if op==10:continue
   if op==1 and not self.fragmenting:
    self.fragments=bytearray(data);self.fragmenting=not fin
   elif op==0 and self.fragmenting:
    self.fragments.extend(data);self.fragmenting=not fin
   else:raise BridgeError('Unsupported WebSocket message.')
   if len(self.fragments)>MAX_FRAME:raise BridgeError('Local message exceeds limits.')
   if fin:
    raw=bytes(self.fragments);self.fragments.clear();self.fragmenting=False
    try:return json.loads(raw)
    except (ValueError,UnicodeError):continue
  return None
 def shutdown(self,how=socket.SHUT_RDWR):
  try:self.raw.shutdown(how)
  except OSError:pass
 def close(self):
  try:self.raw.close()
  except OSError:pass

class Sender:
 def __init__(self,port,password):
  self.ws=WS(port);self.action_id=None
  try:
   hello=self.ws.recv(8)
   if not isinstance(hello,dict) or hello.get('request')!='Hello' or hello.get('info',{}).get('source') not in (None,'websocketServer'):raise BridgeError('Streamer.bot did not return Hello.')
   auth=hello.get('authentication')
   if not isinstance(auth,dict) or not password:raise BridgeError('Enable Streamer.bot WebSocket authentication and Enforce, then enter its local password.')
   salt=auth.get('salt');challenge=auth.get('challenge')
   if not isinstance(salt,str) or not isinstance(challenge,str) or len(salt)>1000 or len(challenge)>1000:raise BridgeError('Invalid Streamer.bot authentication.')
   first=base64.b64encode(hashlib.sha256((password+salt).encode()).digest()).decode()
   proof=base64.b64encode(hashlib.sha256((first+challenge).encode()).digest()).decode()
   self.req('Authenticate',authentication=proof)
   data=self.req('GetActions')
   matches=[a for a in data.get('actions',[]) if isinstance(a,dict) and a.get('name')==ACTION]
   if len(matches)!=1:raise BridgeError('Create exactly one Streamer.bot action named Freddy TikTok Reply.')
   self.action_id=str(uuid.UUID(matches[0]['id']))
  except Exception:self.close();raise
 def req(self,kind,**kwargs):
  ident=uuid.uuid4().hex;self.ws.send({'request':kind,'id':ident,**kwargs});deadline=time.monotonic()+6
  while time.monotonic()<deadline:
   r=self.ws.recv(max(.05,deadline-time.monotonic()))
   if isinstance(r,dict) and r.get('id')==ident:
    if r.get('status')!='ok':raise BridgeError('Streamer.bot rejected '+kind+'.')
    return r
  raise BridgeError('Streamer.bot did not acknowledge '+kind+'.')
 def post(self,text):
  if not clean_reply(text):raise BridgeError('Reply blocked by public-chat safety filter.')
  self.req('DoAction',action={'id':self.action_id},args={'message':PREFIX+text})
 def close(self):self.ws.close()

def event_comment(evt,owner):
 if not isinstance(evt,dict) or evt.get('event')!='chat' or not isinstance(evt.get('data'),dict):return None
 d=evt['data'];nested=d.get('user') if isinstance(d.get('user'),dict) else {};common=d.get('common') if isinstance(d.get('common'),dict) else {};user=d.get('uniqueId') or nested.get('uniqueId');text=d.get('comment');ident=d.get('msgId') or d.get('messageId') or d.get('msg_id') or common.get('msgId')
 if not isinstance(user,str) or not HANDLE.fullmatch(user) or user.lower()==owner.lower() or user.lower().endswith('bot') or not isinstance(text,str) or not text.strip() or len(text)>250 or text.startswith(('!','/',PREFIX)) or risky(text) or d.get('isBot'):return None
 # Dedup by documented connector message ID; no ID means no automated reply.
 if not isinstance(ident,(str,int)) or isinstance(ident,bool) or not str(ident) or len(str(ident))>100:return None
 return str(ident),user.lower(),text.strip()
class TikTokBridge(Sidekick):
 def __init__(self,app,ollama):
  super().__init__(app,ollama);self.sender=None;self.forwarded=0
 def status(self):
  data=super().status();data.update(supported=sys.platform=='win32',forwarded=self.forwarded,outbound=self.sender is not None);return data
 def start(self,b):
  if sys.platform!='win32':raise BridgeError('TikFinity desktop integration runs on the same Windows streaming PC as Freddy.')
  owner=b.get('channel','');mode=b.get('mode','preview');ai=b.get('ai') is True;note=b.get('note','');password=b.get('password','');out=b.get('outbound') is True
  ports=(b.get('event_port',21213),b.get('bot_port',8080))
  if not isinstance(owner,str) or not HANDLE.fullmatch(owner) or mode not in ('preview','auto') or b.get('confirm') is not True:raise BridgeError('Confirm TikFinity is connected to your own LIVE.')
  if any(type(p) is not int or not 1024<=p<=65535 for p in ports) or ports[0]==ports[1]:raise BridgeError('Choose two different local ports.')
  if ai and b.get('ai_confirm') is not True:raise BridgeError('Confirm local AI public-context replies.')
  if not isinstance(note,str) or len(note)>200 or risky(note):raise BridgeError('Use only short non-sensitive public stream context.')
  if mode=='auto' and not out:raise BridgeError('Connect the dedicated Streamer.bot action first.')
  if out and (not isinstance(password,str) or not 8<=len(password)<=256 or b.get('action_confirm') is not True):raise BridgeError('Confirm the dedicated action and enter the local WebSocket password (8+ characters).')
  with self.lock:
   if self.active():raise BridgeError('Stop the previous bridge first.')
   self.owner=owner.lower();self.mode=mode;self.ai=ai;self.note=note if ai else '';self.logs.clear();self.seen.clear();self.pending.clear();self.last_view.clear();self.last_send=0.;self.forwarded=0;self.stop_event=threading.Event();self.state='Connecting to local desktop tools…'
   self.worker=threading.Thread(target=self._bridge,args=(ports,password if out else '',out),daemon=True);self.worker.start()
  return self.status()
 def stop(self):
  data=super().stop()
  with self.lock:
   if self.sender:self.sender.close();self.sender=None
  return data
 def _post(self,user,message):
  if self.stop_event.is_set() or not self.sender:raise BridgeError('Outbound connector not connected. Preview only.')
  now=time.monotonic()
  if self.forwarded>=100 or now-self.last_send<20 or now-self.last_view.get(user,-1000)<90:raise BridgeError('Reply cooldown or session limit.')
  self.sender.post(message);self.last_send=now;self.last_view[user]=now;self.forwarded+=1
 def _finish(self,session,ident,user,text,message):
  with self.lock:
   if session is not self.stop_event or session.is_set():return
   record={'id':ident,'user':user,'text':text,'reply':message,'status':'Preview'}
   if self.mode=='auto':
    try:self._post(user,message);record['status']='Forwarded (unverified)'
    except (TwitchError,OSError):record['status']='Skipped (cooldown or connector)'
   else:
    self.pending[ident]=(user,message)
    while len(self.pending)>30:self.pending.pop(next(iter(self.pending)))
   self.logs.appendleft(record)
 def approve(self,b):
  with self.lock:
   ident=b.get('id')
   if b.get('confirm') is not True or self.mode!='preview' or not self.sender or self.stop_event.is_set() or ident not in self.pending:raise BridgeError('No outbound connection or pending approved reply.')
   user,msg=self.pending[ident];self._post(user,msg);del self.pending[ident]
   for x in self.logs:
    if x['id']==ident:x['status']='Forwarded (unverified)';break
  return self.status()
 def _event(self,evt):
  r=event_comment(evt,self.owner)
  if not r:return
  ident,user,text=r
  with self.lock:
   if ident in self.seen or self.stop_event.is_set():return
   self.seen[ident]=1
   if len(self.seen)>1000:self.seen.popitem(last=False)
   session=self.stop_event
   if self.ai and self.ollama and self.app and not self.generating:
    if self.mode=='auto' and (time.monotonic()-self.last_send<20 or time.monotonic()-self.last_view.get(user,-1000)<90):return
    self.generating=True;threading.Thread(target=self._contextual,args=(session,ident,user,text,self.note),daemon=True).start()
   else:self._finish(session,ident,user,text,reply(text))
 def _bridge(self,ports,password,out):
  event=None;sender=None
  try:
   event=WS(ports[0])
   if out:sender=Sender(ports[1],password)
   with self.lock:
    if self.stop_event.is_set():return
    self.sock=event;self.sender=sender;self.state='Connected'+(' · outbound action ready' if out else ' · receive only')
   deadline=time.monotonic()+4*3600
   while not self.stop_event.is_set() and time.monotonic()<deadline and self.forwarded<100:
    evt=event.recv(1)
    if isinstance(evt,dict) and evt.get('event') in ('streamEnd','disconnected','stream_end'):break
    if evt:self._event(evt)
   if not self.stop_event.is_set():self.state='Session ended or limit reached. Reconnect explicitly.'
  except (TwitchError,OSError,ValueError):
   if not self.stop_event.is_set():self.state='Connection stopped. Check TikFinity Event API, local ports, Streamer.bot authentication and dedicated action.'
  finally:
   if event:event.close()
   if sender:sender.close()
   with self.lock:self.sock=None;self.sender=None;self.pending.clear();self.stop_event.set()
