"""Owner-managed local notes, memories, task board and searchable text extracts."""
import base64,datetime,io,json,os,re,tempfile,threading,uuid
from pathlib import Path

class WorkspaceError(Exception):
    def __init__(self,status,message):super().__init__(message);self.status=status
KINDS=("memory","note","task","document")
STOP=set("the a an of to for in on is are and or what how can you my i me it this that from with do does".split())
def terms(s):
    return {x for x in re.findall(r"[a-z0-9][a-z0-9_-]+",s.lower()) if x not in STOP}
def stamp():return datetime.datetime.now(datetime.timezone.utc).isoformat()

class Workspace:
    def __init__(self,path):
        self.path=Path(path);self.lock=threading.RLock()
        try:self.items=json.loads(self.path.read_text(encoding="utf8"))
        except FileNotFoundError:self.items={}
        if not isinstance(self.items,dict):raise ValueError("Invalid workspace storage.")
    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=self.path.parent,delete=False) as f:
            json.dump(self.items,f,ensure_ascii=False);tmp=Path(f.name)
        os.chmod(tmp,0o600);os.replace(tmp,self.path)
    def read(self,ident):
        if not isinstance(ident,str) or ident not in self.items:raise WorkspaceError(404,"Workspace item not found.")
        return self.items[ident]
    def view(self,query=""):
        q=query.strip().lower()
        with self.lock:
            rows=[]
            for ident,i in reversed(list(self.items.items())):
                if q and q not in (i["title"]+" "+i["text"]).lower():continue
                rows.append({**{k:v for k,v in i.items() if k!="text"},"id":ident,"preview":i["text"][:300],"characters":len(i["text"])})
            return {"items":rows,"counts":{k:sum(x["kind"]==k for x in self.items.values()) for k in KINDS}}
    def import_pdf(self,encoded):
        try:data=base64.b64decode(encoded,validate=True)
        except (ValueError,TypeError):raise WorkspaceError(400,"Invalid PDF upload.")
        if len(data)>5_000_000 or not data.startswith(b"%PDF"):raise WorkspaceError(400,"Use a PDF under 5 MB.")
        try:
            from pypdf import PdfReader
        except ImportError:raise WorkspaceError(503,"Run bash setup-documents.sh on Linux to enable PDF extraction.")
        try:
            reader=PdfReader(io.BytesIO(data))
            if reader.is_encrypted:raise WorkspaceError(400,"Password-protected PDFs are unsupported.")
            if len(reader.pages)>50:raise WorkspaceError(400,"Use a PDF with at most 50 pages.")
            parts=[];n=0
            for i,p in enumerate(reader.pages):
                part=p.extract_text() or "";parts.append(f"Page {i+1}:\n{part}");n+=len(part)
                if n>200_000:break
            if not n:raise WorkspaceError(400,"No selectable text found. Scanned PDFs need OCR first.")
            return "\n\n".join(parts)[:200_000]
        except WorkspaceError:raise
        except Exception:raise WorkspaceError(422,"Could not extract text from the PDF.") from None
    def action(self,path,b):
        with self.lock:
            if path=="list":
                q=b.get("query","")
                if not isinstance(q,str):raise WorkspaceError(400,"Invalid query.")
                return self.view(q[:200])
            if path=="get":return dict(self.read(b.get("id")))
            if path=="delete":
                if b.get("confirm") is not True:raise WorkspaceError(400,"Confirm deletion.")
                self.read(b.get("id"));previous=dict(self.items);del self.items[b["id"]]
                try:self.save()
                except Exception:self.items=previous;raise
                return self.view()
            if path=="toggle":
                item=self.read(b.get("id"))
                if item["kind"]!="task" or not isinstance(b.get("done"),bool):raise WorkspaceError(400,"Expected a task and completion status.")
                item["done"]=b["done"];item["updated"]=stamp();self.save();return self.view()
            if path=="save":
                ident=b.get("id");kind=b.get("kind");title=b.get("title");value=b.get("text","");due=b.get("due","")
                if kind not in KINDS or not isinstance(title,str) or not 1<=len(title.strip())<=140:raise WorkspaceError(400,"Enter a title and type.")
                if kind=="document" and "pdf" in b:value=self.import_pdf(b["pdf"])
                if not isinstance(value,str) or len(value)>(200000 if kind=="document" else 12000):raise WorkspaceError(400,"Text too long.")
                if kind=="document" and not value.strip():raise WorkspaceError(400,"Document is empty.")
                if not isinstance(due,str) or (due and not re.fullmatch(r"\d{4}-\d{2}-\d{2}",due)):raise WorkspaceError(400,"Use a valid date.")
                if due:
                    try:datetime.date.fromisoformat(due)
                    except ValueError:raise WorkspaceError(400,"Invalid due date.")
                if ident is not None:
                    old=self.read(ident)
                    if old["kind"]!=kind:raise WorkspaceError(400,"Cannot change the item's type.")
                else:
                    if len(self.items)>=200:raise WorkspaceError(409,"Workspace item limit reached.")
                    ident=uuid.uuid4().hex;old={}
                total=sum(len(x["text"]) for key,x in self.items.items() if key!=ident)+len(value)
                if total>2_500_000:raise WorkspaceError(409,"Workspace text storage limit reached. Delete unused documents.")
                self.items[ident]={"kind":kind,"title":title.strip(),"text":value.strip(),"due":due if kind=="task" else "","done":old.get("done",False),"updated":stamp()}
                self.save();return {"id":ident,**self.view()}
        raise WorkspaceError(404,"Unknown workspace action.")
    def context(self,question,use_memory,use_docs):
        chunks=[];sources=[]
        with self.lock:
            if use_memory:
                mem=[f"{x['title']}: {x['text']}" for x in self.items.values() if x["kind"]=="memory"]
                if mem:chunks.append("Owner-saved memory (may be outdated):\n"+"\n".join(mem)[:5000]);sources.append("Owner memory")
            if use_docs:
                query=terms(question);ranked=[]
                for i in self.items.values():
                    if i["kind"] not in ("document","note"):continue
                    text=i["text"];title=i["title"]
                    for start in range(0,len(text),700):
                        part=text[start:start+1000];score=len(query & terms(part))*2+len(query & terms(title))*3
                        if score:ranked.append((score,title,part))
                ordered=sorted(ranked,key=lambda x:-x[0])
                for _,title,part in ordered[:4]:
                    chunks.append("Source: "+title+"\n"+part)
                    if title not in sources:sources.append(title)
        return "\n\n".join(chunks)[:9500],sources
