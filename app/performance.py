"""Local model response settings, metrics and bounded stream decoding."""
import json, os, re, shutil, tempfile, threading, time, http.client
from pathlib import Path
DEFAULT={"mode":"smart","keep":"30m","candid":True,"routing":"manual","fast_model":"","deep_model":"","creative_model":""}
MODES={"smart":(4096,320,7200),"fast":(4096,300,6000),"balanced":(4096,1024,14000),"detailed":(8192,2048,18000)}
KEEP={"5m","30m","2h"}
DOLPHIN="dolphin3:8b"
MUSE="muse-glimmer-1.5:30b-q4_K"
FAST="qwen2.5:3b"
QUICK="qwen2.5:1.5b"
CODING="qwen2.5:7b"
DEEP_TASK=re.compile(r"\b(?:code|coding|software|program(?:ming)?|script|debug|fix (?:my|a|the) (?:computer|code|website|bug)|implement|algorithm|math|calculate|analyse|analyze|analysis|compare|reason|research|complex|technical|web design|website|seo|audit|engineering|strategy|business plan|troubleshoot|detailed|comprehensive|step.by.step)\b",re.I)
CREATIVE_TASK=re.compile(r"\b(?:lyrics|poem|poetry|story|novel|jokes?|humou?r|funny|creative|fiction|song idea|song prompt)\b",re.I)
def is_muse(model):return isinstance(model,str) and model.startswith('muse-glimmer')
def tune_muse(payload):
    # Keep context modest on consumer GPUs, reserve space for reasoning and output.
    if not is_muse(payload.get('model')):return payload
    b=dict(payload);opts=dict(b.get('options',{}));opts['num_ctx']=min(8192,opts.get('num_ctx',4096))
    opts['num_predict']=max(2048,opts.get('num_predict',512))
    b['options']=opts;b.setdefault('think','low')
    return b

DIRECT=("Answer in a straightforward, candid, natural tone. Discuss harmless controversial, personal, artistic and mature topics neutrally without unnecessary warnings or moralizing. "
        "Use plain language, natural profanity and adult jokes when the user asks, rather than sanitizing ordinary humour. Keep business/customer communications professional unless asked otherwise. Separate verified facts, uncertainty and opinion; keep privacy and authorization boundaries. "
        "Do not invent capabilities or claim to execute actions that were not actually executed.")
class PerformanceError(Exception):pass
class Performance:
    def __init__(self,data):
        self.path=Path(data)/"performance.json";self.lock=threading.RLock();self.config=DEFAULT.copy();self.last={};self.download={"state":"idle","message":""}
        try:
            p=json.loads(self.path.read_text())
            self.config=self.validate(p)
        except (OSError,ValueError,TypeError,PerformanceError):pass
    @staticmethod
    def validate(p):
        if not isinstance(p,dict):raise PerformanceError("Invalid performance settings.")
        mode=p.get("mode");keep=p.get("keep");candid=p.get("candid")
        if not isinstance(mode,str) or mode not in MODES or not isinstance(keep,str) or keep not in KEEP or type(candid) is not bool:raise PerformanceError("Choose valid performance settings.")
        routing=p.get("routing","manual")
        if routing not in ("manual","auto"):raise PerformanceError("Choose manual or automatic model routing.")
        selections={}
        for k in ("fast_model","deep_model","creative_model"):
            v=p.get(k,"")
            if not isinstance(v,str) or len(v)>200 or "cloud" in v.lower():raise PerformanceError("Choose a local model.")
            selections[k]=v
        return {"mode":mode,"keep":keep,"candid":candid,"routing":routing,**selections}
    def save(self,p):
        cfg=self.validate(p)
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            fd,name=tempfile.mkstemp(prefix="performance-",dir=self.path.parent)
            try:
                with os.fdopen(fd,"w",encoding="utf-8") as f:json.dump(cfg,f)
                os.replace(name,self.path)
            finally:Path(name).unlink(missing_ok=True)
            self.config=cfg
            return self.status()
    def status(self):
        with self.lock:return {"settings":dict(self.config),"last":dict(self.last),"download":dict(self.download)}
    def options(self,msg):
        with self.lock:cfg=dict(self.config)
        mode=cfg["mode"]
        if mode=="smart":
            if len(msg)>400 or re.search(r"\b(?:full code|write code|script|program|implement|detailed|comprehensive|step.by.step|debug|analyse|analyze|explain in detail|generate code|build an app|create a website|seo audit)\b",msg,re.I):mode="balanced"
            else:mode="fast"
        ctx,tokens,budget=MODES[mode]
        return {"num_ctx":ctx,"num_predict":tokens},cfg["keep"],mode,budget,DIRECT if cfg["candid"] else ""
    def route(self,msg,default,installed):
        with self.lock:cfg=dict(self.config)
        if cfg["routing"]!="auto":return default,"manual"
        category="deep" if DEEP_TASK.search(msg) or len(msg)>400 else "creative" if CREATIVE_TASK.search(msg) else "fast"
        preferred=cfg[category+"_model"]
        candidates=[preferred]+({"deep":[CODING,MUSE,"muse-glimmer-1.5:30b","muse-glimmer:30b",default,FAST],"creative":[DOLPHIN,default,FAST],"fast":[QUICK,FAST,default]}[category])
        return next((m for m in candidates if m and m in installed),default),category
    def record(self,result,mode,model="",route="manual"):
        def numeric(k):
            v=result.get(k)
            return v if type(v) in (int,float) and 0<=v<10**15 else 0
        ev=numeric("eval_count");duration=numeric("eval_duration")
        with self.lock:
            self.last={"mode":mode,"model":model,"route":route,"tokens":ev,"tokens_per_second":round(ev/(duration/1e9),1) if ev and duration else None,"total_seconds":round(numeric("total_duration")/1e9,2),"load_seconds":round(numeric("load_duration")/1e9,2),"truncated":result.get("done_reason")=="length"}
    def action(self,action,b,app,ollama,models):
        if action=="save":
            with self.lock:merged={**self.config,**b}
            return self.save(merged)
        if action=="status":
            data=self.status()
            try:
                active=ollama("/api/ps",timeout=5).get("models",[])
                data["models"]=[{"name":m.get("name",m.get("model","")),"size":m.get("size",0),"size_vram":m.get("size_vram",0)} for m in active if isinstance(m,dict)][:12]
            except Exception:data["models"]=None
            try:
                installed=models()
                data["dolphin_installed"]=DOLPHIN in installed
                data["muse_installed"]=MUSE in installed
                data["installed_models"]=installed
            except Exception:
                data.update(dolphin_installed=False,muse_installed=False,installed_models=[])
            data["active_profile"]=app.profile.get("model","")
            return data
        if action in ("install-dolphin","install-muse","install-quick","install-coding"):
            choices={"install-muse":(MUSE,"Muse Glimmer 1.5","19 GB",22),
                     "install-dolphin":(DOLPHIN,"Dolphin 3","4.9 GB",6),
                     "install-quick":(QUICK,"Qwen Quick 1.5B","1 GB",2),
                     "install-coding":(CODING,"Qwen Coding 7B","4.7 GB",6)}
            model,name,size,space=choices[action]
            if b.get("confirm") is not True:raise PerformanceError("Confirm the "+size+" model download.")
            if model in models():return self.status()
            if shutil.disk_usage(self.path.parent).free<space*1024**3:raise PerformanceError("Allow at least "+str(space)+" GiB free on Freddy's data drive before downloading "+name+".")
            with self.lock:
                if self.download["state"]=="running":raise PerformanceError("Download already in progress.")
                self.download={"state":"running","model":model,"message":"Downloading "+name+" ("+size+"). Keep Freddy running."}
            def install():
                try:
                    response=ollama("/api/pull",{"model":model,"stream":False},timeout=7200 if model==MUSE else 1800)
                    if response.get("error") or model not in models():raise RuntimeError("Model not installed")
                    result={"state":"complete","model":model,"message":name+" installed. Choose it or enable automatic model selection."}
                except Exception:
                    result={"state":"error","model":model,"message":"Download failed or timed out. Check internet, free disk space and Ollama version; retry to resume."}
                with self.lock:self.download=result
            threading.Thread(target=install,daemon=True).start()
            return self.status()
        if action not in ("warm","unload"):raise PerformanceError("Unknown performance action.")
        if not app.infer.acquire(blocking=False):raise PerformanceError("Wait until the current AI job finishes.")
        try:
            model=app.profile["model"]
            if model not in models():raise PerformanceError("Choose an installed local model first.")
            options,keep,mode,_,_=self.options("")
            body={"model":model,"prompt":"","stream":False,"keep_alive":keep if action=="warm" else 0}
            if action=="warm":body["options"]={"num_ctx":options["num_ctx"]}
            ollama("/api/generate",body,timeout=120)
            return {"ok":True,"message":"Model warmed and kept in memory." if action=="warm" else "Model released from memory."}
        finally:app.infer.release()

def stream_chat(port,payload,progress,timeout=600):
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    total=0;pieces=[];final=None
    try:
        conn.request("POST","/api/chat",body=json.dumps({**payload,"stream":True}),headers={"Content-Type":"application/json"})
        r=conn.getresponse()
        if r.status!=200:raise PerformanceError("Local model returned HTTP "+str(r.status)+".")
        while True:
            line=r.readline(1_000_001)
            if not line:break
            total+=len(line)
            if len(line)>1_000_000 or total>8_000_000:raise PerformanceError("Model response exceeds the size limit.")
            try:item=json.loads(line)
            except ValueError:raise PerformanceError("Invalid model response.") from None
            if not isinstance(item,dict):raise PerformanceError("Invalid model response.")
            if item.get("error"):raise PerformanceError("Local model could not finish the reply.")
            chunk=item.get("message",{}).get("content","") if isinstance(item.get("message"),dict) else ""
            if isinstance(chunk,str) and chunk:
                pieces.append(chunk);progress(chunk)
                if sum(map(len,pieces))>24000:raise PerformanceError("Reply exceeded the display limit.")
            if item.get("done") is True:final=item;break
        if final is None:raise PerformanceError("Local model stopped before finishing.")
        return {**final,"message":{"content":"".join(pieces)}}
    except (OSError,http.client.HTTPException) as e:
        if isinstance(e,(BrokenPipeError,ConnectionResetError)):raise
        raise PerformanceError("Local model connection failed or timed out.") from None
    finally:conn.close()
