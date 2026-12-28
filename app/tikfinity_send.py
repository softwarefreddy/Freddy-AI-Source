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
 def __init__(self,port,password,lookup_action=True):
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
   if not lookup_action:return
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
