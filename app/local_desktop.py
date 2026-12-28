"""Freddy standalone: private Windows desktop and hidden local model subprocess."""
import argparse,ctypes,http.client,json,msvcrt,os,socket,subprocess,sys,threading,time,traceback
from pathlib import Path
APP=Path(__file__).resolve().parent;ROOT=APP.parent
DATA=ROOT/"data";DATA.mkdir(parents=True,exist_ok=True)
if sys.stdout is None or sys.stderr is None:
 log=(DATA/"desktop-runtime.log").open("a",encoding="utf-8",buffering=1)
 if sys.stdout is None:sys.stdout=log
 if sys.stderr is None:sys.stderr=log
os.environ["LOCALAI_DATA"]=str(DATA)
os.environ["FREDDY_NATIVE_DESKTOP"]="1"
os.environ["FREDDY_MEDIA_PYTHON"]=str(Path(sys.executable).with_name("python.exe"))
os.environ["HF_HUB_OFFLINE"]="1";os.environ["TRANSFORMERS_OFFLINE"]="1"
if sys.platform=="win32":
 import imageio_ffmpeg
 os.environ["FREDDY_FFMPEG"]=imageio_ffmpeg.get_ffmpeg_exe()
def msg(text,title="Freddy AI",flags=0x40):return ctypes.windll.user32.MessageBoxW(0,text,title,flags)
WINDOW_TITLE="Freddy AI"
def restore_existing():
 try:
  from ctypes import wintypes
  u=ctypes.windll.user32;u.FindWindowW.argtypes=(wintypes.LPCWSTR,wintypes.LPCWSTR);u.FindWindowW.restype=wintypes.HWND
  hwnd=u.FindWindowW(None,WINDOW_TITLE)
  if not hwnd:return False
  u.ShowWindowAsync.argtypes=(wintypes.HWND,ctypes.c_int);u.SetForegroundWindow.argtypes=(wintypes.HWND,);u.IsWindowVisible.argtypes=(wintypes.HWND,)
  u.ShowWindowAsync(hwnd,9);u.SetForegroundWindow(hwnd)
  return True
 except Exception:return False
def free_port():
 with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def is_ready(port):
 try:
  c=http.client.HTTPConnection("127.0.0.1",port,timeout=1);c.request("GET","/api/tags");r=c.getresponse();r.read();c.close();return r.status==200
 except OSError:return False
def run():
 import webview
 ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Freddy.PrivateAI.Desktop")
 from native_wake import Native,DesktopBridge
 args=argparse.ArgumentParser();args.add_argument("--startup",action="store_true");args=args.parse_args()
 lock=open(ROOT/"run.lock","a+b")
 lock.seek(0)
 try:msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
 except OSError:
  lock.close()
  if not args.startup and not restore_existing():msg("Freddy is still starting or closing. Wait 25 seconds and retry. If no window appears, close its Freddy process in Task Manager or restart Windows.")
  return
 process=None;s=None;endpoint_marker=None;server_started=False;close_requested=threading.Event();engine_lock=threading.Lock()
 def stop_engine():
  with engine_lock:
   if process and process.poll() is None:
    try:subprocess.run(["taskkill.exe","/PID",str(process.pid),"/T","/F"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception:
     try:process.terminate()
     except Exception:pass
    try:process.wait(timeout=4)
    except subprocess.TimeoutExpired:process.kill()
 def exit_process():
  try:
   sys.stdout.flush();sys.stderr.flush()
  except Exception:pass
  os._exit(0)
 def stop_streams():
  if s:
   for name in ('alexa','tikfinity','twitch','facebook','song'):
    obj=getattr(s.app,name,None)
    if obj:
     try:
      if name=='song':obj.shutdown()
      elif name=='facebook':obj.stop(True)
      else:obj.stop()
     except Exception:pass
 def watchdog():
  # Called exclusively after the native window has closed; bounded fallback if WebView hangs.
  try:stop_streams();stop_engine()
  finally:exit_process()
 def on_closed():
  if close_requested.is_set():return
  close_requested.set();native.closed()
  threading.Thread(target=stop_streams,daemon=True).start()
  timer=threading.Timer(25,watchdog);timer.daemon=True;timer.start()
 try:
  engine=Path((ROOT/"ollama-path.txt").read_text(encoding="utf-8").strip())
  if not engine.is_file():raise RuntimeError("Ollama engine missing. Run setup again.")
  port=free_port();os.environ["FREDDY_OLLAMA_PORT"]=str(port)
  env={**os.environ,"OLLAMA_HOST":f"127.0.0.1:{port}","OLLAMA_MODELS":str(DATA/"models"),"OLLAMA_NO_CLOUD":"1"}
  with (DATA/"ollama.log").open("ab",buffering=0) as log:
   process=subprocess.Popen([str(engine),"serve"],stdout=log,stderr=subprocess.STDOUT,env=env,creationflags=subprocess.CREATE_NO_WINDOW)
  for i in range(100):
   if process.poll() is not None:raise RuntimeError("Ollama failed to start. Check ollama.log.")
   if is_ready(port):break
   time.sleep(.3)
  else:raise RuntimeError("Ollama did not start in time.")
  import server
  try:s=server.Server(("127.0.0.1",8787),server.Handler)
  except OSError:s=server.Server(("127.0.0.1",0),server.Handler)
  s.app=server.App();s.ctx=None;s.password=""
  s.host_header=f"127.0.0.1:{s.server_address[1]}";s.origin="http://"+s.host_header
  try:
   from studio_companion import atomic_json
   endpoint_marker=Path(os.environ.get("LOCALAPPDATA",str(DATA)))/"FreddyAI"/"companion-endpoint.json"
   atomic_json(endpoint_marker,{"url":s.origin,"pid":os.getpid()})
  except Exception:endpoint_marker=None

  threading.Thread(target=s.serve_forever,daemon=True).start();server_started=True
  pref=DATA/"desktop"/"preferences.json";pref.parent.mkdir(exist_ok=True)
  try:prefs=json.loads(pref.read_text())
  except (OSError,ValueError):prefs={}
  if "listen" not in prefs:
   prefs["listen"]=msg("Enable automatic private wake-word listening whenever Freddy is running? Say Freddy or Hey Freddy to restore the minimized application. You can pause it at any time. No audio is sent to outside services.","Freddy microphone",0x24)==6
   pref.write_text(json.dumps(prefs))
  native=Native(prefs,"")
  win=webview.create_window(WINDOW_TITLE,s.origin,js_api=DesktopBridge(native),width=1480,height=900,min_size=(840,580))
  native.window=win;win.events.loaded+=native.loaded;win.events.closed+=on_closed
  def brand_window():
   try:
    from ctypes import wintypes
    u=ctypes.windll.user32;u.FindWindowW.restype=wintypes.HWND;u.LoadImageW.restype=wintypes.HANDLE
    hwnd=u.FindWindowW(None,WINDOW_TITLE)
    if hwnd:
     u.SendMessageW.argtypes=(wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM)
     for which,size in ((0,32),(1,64)):
      icon=u.LoadImageW(None,str(APP/"Freddy.ico"),1,size,size,0x10)
      if icon:u.SendMessageW(hwnd,0x80,which,icon)
   except Exception:pass
  win.events.loaded+=brand_window
  if not args.startup:
   def reveal():
    try:win.show();win.restore();restore_existing()
    except Exception:pass
   win.events.loaded+=reveal
  def start():
   threading.Thread(target=native.worker,daemon=True).start()
   if args.startup:
    native.ready.wait(10)
    try:win.minimize()
    except Exception:pass
  try:webview.start(start,gui="edgechromium",private_mode=True)
  finally:native.closed()
 finally:
  try:
   if s:
    stop_streams()
    if server_started:s.shutdown()
    s.server_close()
   try:
    if endpoint_marker and json.loads(endpoint_marker.read_text(encoding="utf-8")).get("pid")==os.getpid():endpoint_marker.unlink(missing_ok=True)
   except (OSError,ValueError,AttributeError):pass
  finally:
   try:stop_engine()
   finally:lock.close()
 if close_requested.is_set():exit_process()
if __name__=="__main__":
 try:run()
 except Exception as e:
  (DATA/"desktop-error.log").write_text(traceback.format_exc())
  msg(str(e)+"\n\nCheck desktop-error.log in "+str(DATA),"Freddy startup error",0x10)
