"""Windows-only PC help. Fixed read-only diagnostics and an explicit allowlist of approved operations.
No model-generated PowerShell, arbitrary paths, privilege escalation, or remote control.
"""
import json,os,platform,shutil,subprocess,sys,threading,time
from pathlib import Path
class PCError(Exception):
 def __init__(self,msg,status=400):super().__init__(msg);self.status=status
ACTIONS={
 'sound':('Open Sound settings','Opens Windows audio input/output settings. No settings are changed.','ms-settings:sound'),
 'mixer':('Open Volume mixer','Opens per-app volume and audio routing.','ms-settings:apps-volume'),
 'microphone':('Open Microphone privacy','Opens privacy controls for microphone access.','ms-settings:privacy-microphone'),
 'network':('Open Network settings','Opens connection settings; you can inspect Wi-Fi/Ethernet.','ms-settings:network-status'),
 'troubleshoot':('Open Troubleshoot settings','Opens the Windows built-in troubleshooters; Windows may ask you before repairs.','ms-settings:troubleshoot'),
 'windows_update':('Open Windows Update','Opens Windows Update; Freddy will not install anything or restart your PC.','ms-settings:windowsupdate'),
 'display':('Open Display settings','Opens monitor and scaling settings.','ms-settings:display'),
 'printers':('Open Printers and scanners','Opens the Windows printer settings.','ms-settings:printers'),
 'storage':('Open Storage settings','Opens storage usage; Freddy does not delete files.','ms-settings:storagesense'),
 'apps':('Open Installed apps','Opens installed apps; Freddy does not uninstall anything.','ms-settings:appsfeatures'),
 'startup':('Open Startup apps','Opens Windows startup settings.','ms-settings:startupapps'),
 'task_manager':('Open Task Manager','Shows running apps and resource usage; no processes are killed.','taskmgr'),
 'flush_dns':('Clear Windows DNS cache','Clears cached DNS lookups only. It does not change network settings; the next lookup may be slower.','ipconfig'),
 'network_probe':('Test DNS resolution','Performs a DNS lookup for example.com through your existing network; no settings change.','dns_test')
}
NO_WINDOW={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)} if sys.platform=='win32' else {}
DIAG=r'''$ErrorActionPreference='SilentlyContinue';$os=Get-CimInstance Win32_OperatingSystem;$cs=Get-CimInstance Win32_ComputerSystem;$cpu=Get-CimInstance Win32_Processor | Select-Object -First 1;$gpu=@(Get-CimInstance Win32_VideoController|Select-Object Name,DriverVersion,Status);$net=@(Get-NetAdapter -Physical|Select-Object Name,Status,LinkSpeed);$audio=@(Get-CimInstance Win32_SoundDevice|Select-Object Name,Status);$svc=@(Get-Service -Name Audiosrv,AudioEndpointBuilder,Spooler,wuauserv,BITS,Dnscache|Select-Object Name,@{Name='Status';Expression={$_.Status.ToString()}});[ordered]@{windows=$os.Caption;build=$os.BuildNumber;cpu=$cpu.Name;ram_gib=[math]::Round($cs.TotalPhysicalMemory/1GB,1);free_ram_gib=[math]::Round($os.FreePhysicalMemory/1MB,1);gpu=$gpu;network_adapters=$net;audio_devices=$audio;services=$svc}|ConvertTo-Json -Depth 4 -Compress'''
class HelpCentre:
 def __init__(self,app,ollama):self.app=app;self.ollama=ollama;self.lock=threading.Lock();self.snapshot=None;self.recent=[]
 @staticmethod
 def windows():
  if sys.platform!='win32':raise PCError('PC Help Centre repairs are available only in the standalone Windows app.',403)
 def list(self):return {'actions':[{'key':k,'title':v[0],'description':v[1]} for k,v in ACTIONS.items()],'recent':self.recent[-12:]}
 def collect(self):
  self.windows();report={'os':platform.platform(),'cpu_threads':os.cpu_count(),'system_disk_free_gib':round(shutil.disk_usage(Path(os.environ.get('SystemDrive','C:')+'\\')).free/2**30,1)}
  try:
   pr=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',DIAG],capture_output=True,timeout=30,**NO_WINDOW)
   if pr.returncode==0:
    text=pr.stdout.decode('utf-8',errors='replace').strip();data=json.loads(text)
    if isinstance(data,dict):report.update(data)
   else:report['diagnostic_note']='Some Windows checks failed. Basic results are shown.'
  except Exception:report['diagnostic_note']='Some Windows checks did not respond. Basic results are shown.'
  self.snapshot=report;return report
 def advice(self,b):
  self.windows();problem=b.get('problem','')
  if not isinstance(problem,str) or not problem.strip() or len(problem)>1200:raise PCError('Describe the problem in up to 1,200 characters.')
  report=self.collect()
  if not self.app.infer.acquire(blocking=False):raise PCError('Freddy is busy. Try again after the current answer.',409)
  try:
   catalog={k:{'title':v[0],'description':v[1]} for k,v in ACTIONS.items()}
   system='You are Freddy Windows PC support. Give concise safe troubleshooting advice based only on the supplied local diagnostics and user issue. Distinguish evidence from guesses. Never invent causes or claim repairs completed. Never propose destructive or admin-elevated actions, security bypasses, downloads, or arbitrary commands. If an available action is suitable, propose exactly its key, otherwise use null. Return JSON only with summary (max 2000 chars) and action (string or null). The user must approve any action. Available actions: '+json.dumps(catalog)
   info=json.dumps({'problem':problem,'diagnostics':report},ensure_ascii=False)[:12000]
   r=self.ollama('/api/chat',{'model':self.app.profile['model'],'messages':[{'role':'system','content':system},{'role':'user','content':info}],'stream':False,'format':'json','options':{'num_predict':450,'temperature':0.2}},timeout=90)
   raw=r.get('message',{}).get('content','')
   try:result=json.loads(raw)
   except (ValueError,TypeError):result={'summary':str(raw)[:2000],'action':None}
   if not isinstance(result,dict):raise PCError('The local AI returned an invalid plan. Use the action menu.',502)
   plan=str(result.get('summary','No specific recommendation returned.'))[:2000];act=result.get('action');act=act if isinstance(act,str) and act in ACTIONS else None
   return {'summary':plan,'action':act,'diagnostics':report}
  finally:self.app.infer.release()
 def execute(self,b):
  self.windows();key=b.get('key')
  if not isinstance(key,str) or key not in ACTIONS:raise PCError('Unknown PC action. No command was executed.')
  if b.get('confirm') is not True:raise PCError('Approve this specific action first. No changes made.')
  if not self.lock.acquire(blocking=False):raise PCError('Another PC action is running.',409)
  try:
   title,description,target=ACTIONS[key]
   if target.startswith('ms-settings:'):
    os.startfile(target);result='Opened Windows Settings. No settings changed.'
   elif target=='taskmgr':
    subprocess.Popen([str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'Taskmgr.exe')]);result='Task Manager launch requested.'
   elif target=='ipconfig':
    r=subprocess.run([str(Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'ipconfig.exe'),'/flushdns'],capture_output=True,timeout=20,**NO_WINDOW)
    result='Windows confirmed DNS cache flushed.' if r.returncode==0 else 'Windows did not complete the flush. It may require administrator permission. Open Network settings instead.'
   elif target=='dns_test':
    r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',"$ErrorActionPreference='Stop'; Resolve-DnsName example.com -Type A | Out-Null"],capture_output=True,timeout=15,**NO_WINDOW)
    result='DNS lookup succeeded.' if r.returncode==0 else 'DNS lookup failed or timed out. Check the network connection.'
   else:raise PCError('Action is unavailable.')
   self.recent.append({'time':time.strftime('%H:%M:%S'),'action':title,'result':result});self.recent=self.recent[-30:];return {'result':result,'action':title}
  except PCError:raise
  except Exception:raise PCError('Windows could not complete the approved action. No automatic retry was made.',502) from None
  finally:self.lock.release()
 def action(self,name,b):
  self.windows()
  if name=='list':return self.list()
  if name=='diagnose':return {'diagnostics':self.collect()}
  if name=='advice':return self.advice(b)
  if name=='execute':return self.execute(b)
  raise PCError('Unknown PC Help action.',404)
