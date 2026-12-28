import base64,json,os,queue,re,threading,time
from pathlib import Path
import audio_devices as ad
DATA=Path(os.environ["LOCALAI_DATA"]);CONFIG=DATA/"desktop";CONFIG.mkdir(parents=True,exist_ok=True);MODEL=DATA/"vosk-model-small-en-us-0.15"
class Native:
    def __init__(self,prefs,password):
        self.password=password;self.prefs=prefs;self.listen=threading.Event();self.stop=threading.Event();self.busy=threading.Event();self.window=None;self.ready=threading.Event();self.audio_changed=threading.Event();self.speaking=threading.Event();self.play_lock=threading.Lock();self.speech_lock=threading.Lock();self.speech=None
        if prefs.get("listen"):self.listen.set()
    def set_listening(self,value):
        if value:self.listen.set()
        else:self.listen.clear()
        self.prefs["listen"]=bool(value)
        (CONFIG/"preferences.json").write_text(json.dumps(self.prefs),encoding="utf-8")
        return self.listen.is_set()
    def set_busy(self,value):
        if value:self.busy.set()
        else:self.busy.clear()
        return True
    def audio_list(self):
        import sounddevice as sd
        return {'input':ad.devices(sd,'input'),'output':ad.devices(sd,'output'),'selected_input':self.prefs.get('audio_input'),'selected_output':self.prefs.get('audio_output')}
    def audio_save(self,input_id,output_id):
        import sounddevice as sd
        for direction,device_id in [('input',input_id),('output',output_id)]:
            if device_id is None:self.prefs.pop('audio_'+direction,None);continue
            match=next((d for d in ad.devices(sd,direction) if d['id']==device_id),None)
            if match is None:raise ValueError('Device not found; refresh the list.')
            self.prefs['audio_'+direction]={'name':match['name'],'api':match['api']}
        (CONFIG/'preferences.json').write_text(json.dumps(self.prefs),encoding='utf-8');self.audio_changed.set();return True
    def output_test(self):
        return self._play(ad.tone())
    def speech_begin(self,ident):
        if type(ident) is not int or ident<1:raise ValueError('Invalid speech ID')
        with self.speech_lock:
            if self.speech:self.speech[2].set()
            self.speech=(ident,threading.Event(),threading.Event())
        return True
    def speech_control(self,ident,action):
        with self.speech_lock:
            if not self.speech or self.speech[0]!=ident:return False
            _,pause,stop=self.speech
            if action=='pause':pause.set()
            elif action=='resume':pause.clear()
            elif action=='stop':stop.set();pause.clear()
            else:raise ValueError('Unknown speech control')
        return True
    def _play(self,b,control=None):
        import sounddevice as sd
        with self.play_lock:
            self.speaking.set()
            try:return ad.play(sd,b,self.prefs.get('audio_output'),*(control[1:] if control else (None,None)))
            finally:self.speaking.clear()
    def play_wav(self,encoded,ident=None):
        if not isinstance(encoded,str) or len(encoded)>32_000_000:raise ValueError("Invalid audio size")
        b=base64.b64decode(encoded,validate=True)
        if not b.startswith(b"RIFF") or b[8:12]!=b"WAVE":raise ValueError("Expected WAV audio.")
        control=None
        if ident is not None:
            with self.speech_lock:
                control=self.speech if self.speech and self.speech[0]==ident else None
            if control is None or control[2].is_set():return False
        try:
            self._play(b,control);return not (control and control[2].is_set())
        finally:
            if control:
                with self.speech_lock:
                    if self.speech is control:self.speech=None
    def save_video(self,url,name):
        import webview,shutil,tempfile
        if not isinstance(url,str) or not re.fullmatch(r"(?:/video/[a-f0-9]{32}\.mp4|/photo/[a-f0-9]{32}\.(?:png|jpg|webp)|/music/[a-f0-9]{32}\.(?:wav|mid|txt|mp3))",url):raise ValueError("Invalid media link.")
        folder="videos" if url.startswith("/video/") else "music" if url.startswith("/music/") else "photos"
        source=DATA/folder/url.rsplit("/",1)[1]
        if source.is_symlink() or not source.is_file() or source.stat().st_size<=0:raise ValueError("Media not found or not completed.")
        if folder=="music" and (source.with_suffix(".json").is_symlink() or not source.with_suffix(".json").is_file()):raise ValueError("Saved music entry is unavailable.")
        ext=source.suffix.lower();filename=re.sub(r"[^A-Za-z0-9 ._-]","",str(name))[:90] or "Freddy"+ext
        if not filename.endswith(ext):filename+=ext
        dialog_type=getattr(getattr(webview,"FileDialog",None),"SAVE",None)
        if dialog_type is None:dialog_type=webview.SAVE_DIALOG
        result=self.window.create_file_dialog(dialog_type,save_filename=filename,file_types=("Media (*"+ext+")",))
        if not result:return False
        destination=Path(result[0] if isinstance(result,(list,tuple)) else result)
        if destination.suffix.lower()!=ext:destination=destination.with_suffix(ext)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=destination.parent,delete=False) as f:
                temp=Path(f.name)
                with source.open("rb") as src:shutil.copyfileobj(src,f)
            os.replace(temp,destination);temp=None;return True
        finally:
            if temp:temp.unlink(missing_ok=True)
    def js(self,fn,*args):
        if self.ready.is_set():
            payload=",".join(json.dumps(x,ensure_ascii=True) for x in args)
            try:self.window.run_js(f"if(window.{fn})window.{fn}({payload});")
            except Exception:pass
    def loaded(self):
        self.ready.set();self.js("freddyDesktopMode",self.listen.is_set())
    def closed(self):
        self.stop.set();self.listen.clear()
        with self.speech_lock:
            if self.speech:self.speech[2].set();self.speech[1].clear()
    def worker(self):
        try:
            import sounddevice as sd
            from vosk import Model,KaldiRecognizer,SetLogLevel
            SetLogLevel(-1)
            if not MODEL.is_dir():self.js("freddyDesktopNotice","Run Freddy Windows Setup to install the local speech model.");return
            model=Model(str(MODEL))
        except Exception as e:
            self.js("freddyDesktopNotice","Native wake setup failed: "+type(e).__name__);return
        while not self.stop.is_set():
            if not self.listen.wait(.25):continue
            if not self.ready.wait(.25):continue
            q=queue.Queue(maxsize=24);wake_until=0;last_wake=0;paused=False
            def callback(indata,frames,t,status):
                if not self.busy.is_set() and not self.speaking.is_set() and self.listen.is_set():
                    try:q.put_nowait(bytes(indata))
                    except queue.Full:pass
            try:
                self.audio_changed.clear();dev=ad.resolve(sd,self.prefs.get('audio_input'),'input');rate,channels,name=ad.pick_format(sd,dev,'input');resample=None;last_meter=0
                rec=KaldiRecognizer(model,16000)
                self.js('freddyAudioDevice',name,rate,channels)
                with sd.RawInputStream(device=dev,samplerate=rate,blocksize=max(800,rate//10),dtype="int16",channels=channels,callback=callback):
                    while self.listen.is_set() and not self.stop.is_set() and not self.audio_changed.is_set():
                        if self.busy.is_set() or self.speaking.is_set():
                            if not paused:rec.Reset();resample=None;wake_until=0;paused=True;self.js("freddyAudioLevel",0)
                            while not q.empty():
                                try:q.get_nowait()
                                except queue.Empty:break
                            self.stop.wait(.1);continue
                        if paused:rec.Reset();paused=False
                        try:block=q.get(timeout=.3)
                        except queue.Empty:continue
                        block,resample=ad.mono_16k(block,channels,rate,resample)
                        if time.monotonic()-last_meter>.18:
                            last_meter=time.monotonic();self.js('freddyAudioLevel',ad.meter(block))
                        if not rec.AcceptWaveform(block):continue
                        text=json.loads(rec.Result()).get("text","").strip()
                        now=time.monotonic()
                        if not text:continue
                        match=re.search(r"\b(?:hey\s+)?fred(?:dy|die)\b",text,re.I)
                        if match and now-last_wake>2:
                            last_wake=now;wake_until=now+15
                            try:self.window.show();self.window.restore()
                            except Exception:pass
                            self.js("freddyDesktopWake")
                            remaining=text[match.end():].strip(" ,.!?")
                            if remaining:
                                self.js("freddyDesktopQuestion",remaining);wake_until=0
                            else:
                                try:self._play(ad.tone())
                                except Exception:pass
                        elif wake_until and now<wake_until:
                            self.js("freddyDesktopQuestion",text);wake_until=0
                        elif wake_until and now>=wake_until:
                            wake_until=0;self.js("freddyDesktopMode",True)
            except Exception as e:
                self.listen.clear();self.js("freddyDesktopNotice","Microphone error: "+str(e)[:150]);self.js("freddyDesktopMode",False)

class DesktopBridge:
    def open_web_search(self,provider,query):
        from web_search import open_web_search
        return open_web_search(provider,query)
    def __init__(self,native):self._native=native
    def set_listening(self,value):return self._native.set_listening(bool(value))
    def set_busy(self,value):return self._native.set_busy(bool(value))
    def audio_list(self):return self._native.audio_list()
    def audio_save(self,input_id,output_id):return self._native.audio_save(input_id,output_id)
    def output_test(self):return self._native.output_test()
    def speech_begin(self,ident):return self._native.speech_begin(ident)
    def speech_control(self,ident,action):return self._native.speech_control(ident,action)
    def play_wav(self,encoded,ident=None):return self._native.play_wav(encoded,ident)
    def save_video(self,url,name):return self._native.save_video(url,name)
