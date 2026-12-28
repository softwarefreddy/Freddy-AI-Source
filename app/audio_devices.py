"""Freddy native audio routing; PortAudio shared-device PCM, no new dependencies."""
import io,wave,audioop,math,array,sys,time

def devices(sd,direction):
 field='max_'+direction+'_channels';apis=sd.query_hostapis();out=[]
 for i,d in enumerate(sd.query_devices()):
  if d[field]>0:out.append({'id':i,'name':d['name'],'api':apis[d['hostapi']]['name'],'channels':int(d[field]),'rate':int(d['default_samplerate'])})
 return out

def resolve(sd,selected,direction):
 if not selected:return None
 for d in devices(sd,direction):
  if d['name']==selected.get('name') and d['api']==selected.get('api'):return d['id']
 raise ValueError('Selected '+direction+' device is unavailable. Choose another in Audio Routing.')

def pick_format(sd,device,direction):
 d=sd.query_devices(device,direction);limit=int(d['max_'+direction+'_channels']);default=int(d['default_samplerate']);check=sd.check_input_settings if direction=='input' else sd.check_output_settings
 # Most virtual sound devices prefer stereo at 48 kHz. Avoid exclusive mode.
 channels=[2,1] if limit>=2 else [1]
 for rate in dict.fromkeys([default,48000,44100,16000,22050]):
  for ch in channels:
   try:check(device=device,channels=ch,dtype='int16',samplerate=rate);return rate,ch,d['name']
   except Exception:pass
 raise ValueError('No supported shared PCM format for '+d['name'])

def mono_16k(data,channels,rate,state=None):
 if channels==2:data=audioop.tomono(data,2,.5,.5)
 if rate!=16000:data,state=audioop.ratecv(data,2,1,rate,16000,state)
 return data,state

def meter(data):
 rms=audioop.rms(data,2) if data else 0
 if not rms:return 0
 return max(0,min(100,round((20*math.log10(rms/32768)+65)*100/60)))

def play(sd,wav,selected,pause=None,stop=None):
 with wave.open(io.BytesIO(wav),'rb') as w:
  width=w.getsampwidth();ch=w.getnchannels();source_rate=w.getframerate();raw=w.readframes(w.getnframes())
 if width not in (1,2,3,4) or ch not in (1,2):raise ValueError('Unsupported WAV format.')
 if width==1:raw=audioop.bias(raw,1,-128)
 if width!=2:raw=audioop.lin2lin(raw,width,2)
 device=resolve(sd,selected,'output');rate,channels,name=pick_format(sd,device,'output')
 if ch==2 and channels==1:raw=audioop.tomono(raw,2,.5,.5);ch=1
 if ch==1 and channels==2:raw=audioop.tostereo(raw,2,1,1);ch=2
 if rate!=source_rate:raw,_=audioop.ratecv(raw,2,ch,source_rate,rate,None)
 with sd.RawOutputStream(device=device,samplerate=rate,channels=channels,dtype='int16') as stream:
  step=1024*ch*2
  for i in range(0,len(raw),step):
   if stop is not None and stop.is_set():
    stream.abort();break
   if pause is not None and pause.is_set():
    # Drain the small already-queued PCM buffer, then resume from exactly the next frame.
    stream.stop()
    while pause.is_set() and not (stop is not None and stop.is_set()):time.sleep(.04)
    if stop is not None and stop.is_set():break
    stream.start()
   if stop is not None and stop.is_set():stream.abort();break
   stream.write(raw[i:i+step])
 return name

def tone():
 rate=16000;count=int(rate*.22);raw=array.array('h',(int(6000*math.sin(2*math.pi*740*i/rate)*min(1,i/160,(count-i)/160)) for i in range(count)))
 if sys.byteorder!='little':raw.byteswap()
 b=io.BytesIO()
 with wave.open(b,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(rate);w.writeframes(raw.tobytes())
 return b.getvalue()
