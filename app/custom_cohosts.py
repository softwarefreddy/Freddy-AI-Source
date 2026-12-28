"""Private owner-created fictional co-hosts, validated PNGs and local JSON."""
import base64,binascii,hashlib,json,os,re,struct,tempfile,uuid,zlib
from pathlib import Path
LIMIT=8
IDENT=re.compile(r'custom_[0-9a-f]{32}\Z')
PREFIX='data:image/png;base64,'
MAX_PNG=600000
class CustomHostError(Exception):pass
def png(value):
    if not isinstance(value,str) or not value.startswith(PREFIX) or len(value)>800030:raise CustomHostError('Choose a PNG avatar through the image picker.')
    try:data=base64.b64decode(value[len(PREFIX):],validate=True)
    except (ValueError,binascii.Error):raise CustomHostError('Invalid avatar image.') from None
    if len(data)>MAX_PNG or not data.startswith(b'\x89PNG\r\n\x1a\n'):raise CustomHostError('Invalid avatar image.')
    pos=8;chunks=[];ihdr=None;compressed=bytearray();ended=False
    while pos<len(data):
        if pos+12>len(data):raise CustomHostError('Truncated PNG avatar.')
        n=struct.unpack('>I',data[pos:pos+4])[0];kind=data[pos+4:pos+8];body=data[pos+8:pos+8+n]
        if n>MAX_PNG or pos+12+n>len(data) or zlib.crc32(kind+body)!=struct.unpack('>I',data[pos+8+n:pos+12+n])[0]:raise CustomHostError('Invalid PNG chunk.')
        pos+=12+n
        if kind==b'IHDR':
            if ihdr is not None or chunks or n!=13:raise CustomHostError('Invalid PNG header.')
            w,h,depth,colour,comp,fil,inter=struct.unpack('>IIBBBBB',body)
            if not 1<=w<=512 or not 1<=h<=512 or depth!=8 or colour not in (2,6) or any((comp,fil,inter)):raise CustomHostError('Use a normal 512 × 512 or smaller RGB/RGBA PNG.')
            ihdr=(w,h,colour);chunks.append((kind,body))
        elif kind==b'IDAT':
            if not ihdr or ended:raise CustomHostError('Invalid PNG image.')
            compressed.extend(body)
        elif kind==b'IEND':
            if n or pos!=len(data):raise CustomHostError('Invalid PNG ending.')
            ended=True;break
        elif kind[0]&32==0:raise CustomHostError('Unsupported critical PNG chunk.')
        # Ancillary metadata omitted.
    if not ihdr or not compressed or not ended:raise CustomHostError('Incomplete PNG image.')
    w,h,colour=ihdr;stride=w*(4 if colour==6 else 3)+1;size=stride*h
    try:
        d=zlib.decompressobj();raw=d.decompress(bytes(compressed),size+1)
        if len(raw)!=size or not d.eof or d.unused_data or d.unconsumed_tail or any(raw[i]>4 for i in range(0,size,stride)):raise ValueError()
    except (ValueError,zlib.error):raise CustomHostError('Invalid PNG raster.') from None
    chunks.extend(((b'IDAT',zlib.compress(raw)),(b'IEND',b'')))
    clean=b'\x89PNG\r\n\x1a\n'+b''.join(struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v)) for k,v in chunks)
    if len(clean)>MAX_PNG:raise CustomHostError('Avatar is too large.')
    return PREFIX+base64.b64encode(clean).decode('ascii')
def field(value,limit,label,required=True):
    if not isinstance(value,str) or len(value)>limit or any(ord(c)<32 and c not in '\n\t' for c in value):raise CustomHostError('Invalid '+label+'.')
    result=value.strip()
    if required and not result:raise CustomHostError(label+' cannot be empty.')
    return result
class Store:
    def __init__(self,path):
        self.path=Path(path) if path else None;self.items={}
        if self.path:
            try:
                if self.path.is_symlink() or self.path.stat().st_size>6500000:return
                rows=json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(rows,list) or len(rows)>LIMIT:return
                for row in rows:
                    if not isinstance(row,dict) or not IDENT.fullmatch(str(row.get('id',''))):continue
                    r=self.validate(row,row['id'],None,None)
                    if r['id'] not in self.items:self.items[r['id']]=r
            except (OSError,ValueError,CustomHostError):pass
    def validate(self,b,ident,old,voices):
        name=field(b.get('name'),48,'Name');personality=field(b.get('personality'),1200,'Personality')
        voice=field(b.get('voice_id',''),120,'Voice',False)
        if voices is not None and voice and voice not in voices:raise CustomHostError('Choose a currently installed voice.')
        avatar=b.get('avatar');image=old['avatar'] if old and avatar is None else png(avatar)
        return {'id':ident,'name':name,'personality':personality,'voice_id':voice,'avatar':image}
    def persist(self,new):
        if self.path:
            self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if self.path.is_symlink():raise CustomHostError('Unsafe custom co-host file location.')
            try:
                fd,tmp=tempfile.mkstemp(prefix='.cohost-',dir=self.path.parent)
                try:
                    with os.fdopen(fd,'w',encoding='utf-8') as f:json.dump(list(new.values()),f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
                    os.chmod(tmp,0o600);os.replace(tmp,self.path)
                finally:
                    if os.path.exists(tmp):os.unlink(tmp)
            except OSError:raise CustomHostError('Unable to save co-hosts locally.') from None
        self.items=new
    def public(self,ids=None,overlay=False):
        return [{'id':i,'name':r['name'],'avatar':('avatar/' if overlay else '/cohost-avatar/')+i+'/'+hashlib.sha256(r['avatar'].encode()).hexdigest()[:16]+'.png'} for i,r in self.items.items() if ids is None or i in ids]
    def owner(self):
        return [{**self.items[p['id']],'avatar':p['avatar']} for p in self.public()]
    def image(self,ident,stamp):
        row=self.items.get(ident)
        if not row or hashlib.sha256(row['avatar'].encode()).hexdigest()[:16]!=stamp:return None
        return base64.b64decode(row['avatar'][len(PREFIX):])
    def edit(self,b,voices):
        action=b.get('action','list')
        if action=='list':return {'hosts':self.owner()}
        if action not in ('save','delete','reset') or b.get('confirm') is not True:raise CustomHostError('Confirm a custom co-host change.')
        new=dict(self.items);ident=b.get('id','')
        if action=='save':
            if ident:
                if not isinstance(ident,str) or ident not in new:raise CustomHostError('Unknown custom host.')
            else:
                if len(new)>=LIMIT:raise CustomHostError('Maximum eight custom co-hosts.')
                ident='custom_'+uuid.uuid4().hex
            row=self.validate(b,ident,new.get(ident),voices)
            if any(x['id']!=ident and x['name'].casefold()==row['name'].casefold() for x in new.values()):raise CustomHostError('Choose a unique custom co-host name.')
            new[ident]=row
        elif action=='delete':
            if not isinstance(ident,str) or ident not in new:raise CustomHostError('Unknown custom host.')
            del new[ident]
        else:new={}
        self.persist(new);return {'hosts':self.owner(),'id':ident}
