'use strict';
(()=>{
 const dialog=$('perfDialog'),note=$('perfStatus'),details=$('perfDetails');let poll=null;
 function render(r){const cfg=r.settings;$('perfMode').value=cfg.mode;$('perfKeep').value=cfg.keep;$('perfCandid').checked=cfg.candid;details.replaceChildren();
  $('perfRouting').value=cfg.routing||'manual';
  for(const [id,key] of [['perfFastModel','fast_model'],['perfDeepModel','deep_model'],['perfCreativeModel','creative_model']]){
   const node=$(id);while(node.options.length>1)node.remove(1);for(const model of r.installed_models||[])node.append(new Option(model,model));node.value=cfg[key]||'';
   if(node.selectedIndex<0)node.selectedIndex=0;
  }
  for(const [id,use,model] of [['perfInstallQuick','perfUseQuick','qwen2.5:1.5b'],['perfInstallCoding','perfUseCoding','qwen2.5:7b']]){
   const installed=(r.installed_models||[]).includes(model);$(id).disabled=installed||r.download?.state==='running';$(use).disabled=!installed;
  }
  $('perfQwenStatus').textContent=['qwen2.5:1.5b','qwen2.5:7b'].includes(r.download?.model)?r.download.message:'Optional local downloads. Your current model stays selected.';
  $('perfUseMuse').disabled=!r.muse_installed;$('perfInstallMuse').disabled=r.download?.state==='running'||r.muse_installed;
  $('perfMuseStatus').textContent=r.download?.model==='muse-glimmer-1.5:30b-q4_K'?r.download.message:(r.muse_installed?'Muse is installed locally.':'Not installed. Qwen remains available.');
  const add=t=>{const p=document.createElement('p');p.className='fine';p.textContent=t;details.append(p)};
  if(r.models===null)add('Model residency unavailable.');
  else if(r.models?.length){for(const m of r.models){const n=Number(m.size)||0,v=Number(m.size_vram)||0;add(m.name+' • '+(n>0?Math.round(v/n*100)+'% reported in GPU memory':'memory size unavailable'))}}
  else add('No model currently loaded. Select Warm AI for a faster first reply.');
  $('perfUseDolphin').disabled=!r.dolphin_installed;$('perfInstallDolphin').disabled=r.download?.state==='running'||r.dolphin_installed;$('perfDownloadStatus').textContent=(r.download?.model==='dolphin3:8b'?r.download.message:'')|| (r.dolphin_installed?'Dolphin installed.':'Optional download.');clearTimeout(poll);if(r.download?.state==='running'&&dialog.open)poll=setTimeout(refresh,2500);const l=r.last||{};if(l.mode){add('Last response: '+(l.model?l.model+' ('+(l.route||'manual')+') • ':'')+l.mode+' • '+l.total_seconds+' s total • '+l.load_seconds+' s model load'+(l.tokens_per_second?' • '+l.tokens_per_second+' tokens/sec':''));if(l.truncated)add('Last response reached its output limit. Choose Detailed for longer replies.')}
 }
 async function refresh(){try{render(await api('performance/status'));note.textContent='Ready'}catch(e){note.textContent=e.message}}
 $('perfOpen').onclick=()=>{dialog.showModal();refresh()};dialog.addEventListener('close',()=>clearTimeout(poll));
 function confirmMuse(){return new Promise(resolve=>{const box=document.createElement('dialog');box.className='delete-confirm-dialog';const h=document.createElement('h3'),p=document.createElement('p'),cancel=document.createElement('button'),yes=document.createElement('button');h.textContent='Download Meta Muse?';p.textContent='This installs approximately 19 GB of local model files through Ollama. No paid API. Your current model stays selected.';cancel.textContent='Cancel';yes.textContent='Download model';let accepted=false;cancel.onclick=()=>box.close();yes.onclick=()=>{accepted=true;box.close()};box.append(h,p,cancel,yes);document.body.append(box);box.addEventListener('close',()=>{box.remove();resolve(accepted)},{once:true});box.showModal()})}
 $('perfInstallMuse').onclick=async()=>{if(!await confirmMuse())return;try{await api('performance/install-muse',{confirm:true});refresh()}catch(e){note.textContent=e.message}};
 function routing(){return {routing:$('perfRouting').value,fast_model:$('perfFastModel').value,deep_model:$('perfDeepModel').value,creative_model:$('perfCreativeModel').value}}
 $('perfSaveRouting').onclick=async()=>{try{await api('performance/save',routing());note.textContent='Saved model routing.';refresh()}catch(e){note.textContent=e.message}};
 $('perfInstallDolphin').onclick=async()=>{if(!confirm('Download Dolphin 3 (about 4.9 GB) to your local machine? No paid API.'))return;try{await api('performance/install-dolphin',{confirm:true});refresh()}catch(e){note.textContent=e.message}};
 for(const [id,action,size] of [['perfInstallQuick','install-quick','about 1 GB'],['perfInstallCoding','install-coding','about 4.7 GB']])$(id).onclick=async()=>{if(!confirm('Download this local Qwen model ('+size+')? No paid API.'))return;try{await api('performance/'+action,{confirm:true});refresh()}catch(e){note.textContent=e.message}};
 for(const [id,model] of [['perfUseQuick','qwen2.5:1.5b'],['perfUseCoding','qwen2.5:7b'],['perfUseDolphin','dolphin3:8b'],['perfUseFast','qwen2.5:3b'],['perfUseMuse','muse-glimmer-1.5:30b-q4_K']])$(id).onclick=async()=>{if(busy){note.textContent='Wait for current response.';return}try{await api('profile',{model});await api('performance/save',{routing:'manual'});await window.refresh?.();note.textContent='Active model: '+model;refresh()}catch(e){note.textContent=e.message}};
 $('perfSave').onclick=async()=>{try{await api('performance/save',{mode:$('perfMode').value,keep:$('perfKeep').value,candid:$('perfCandid').checked,...routing()});note.textContent='Saved locally.';refresh()}catch(e){note.textContent=e.message}};
 for(const [id,action] of [['perfWarm','warm'],['perfUnload','unload']])$(id).onclick=async()=>{if(busy){note.textContent='Wait for current response.';return}$(id).disabled=true;note.textContent=action==='warm'?'Loading the selected local model…':'Releasing model…';try{const r=await api('performance/'+action);note.textContent=r.message;render(await api('performance/status'))}catch(e){note.textContent=e.message}finally{$(id).disabled=false}};
})();
