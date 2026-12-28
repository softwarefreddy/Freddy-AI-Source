let ownerToolSeen=null,ownerToolInitialized=false,ownerToolPolling=false;
window.handleOwnerTool=async function(action){
 if(!action||!action.panel)return;
 if(action.event_id){if(ownerToolSeen===action.event_id)return;ownerToolSeen=action.event_id;ownerToolInitialized=true;}
 const ids={studio:'studioCompanionOpen',song:'songOpen',music:'musicOpen',photo:'photoOpen',video:'video',media:'mediaNav',videos:'videoLibrary',workspace:'workspaceOpen',quote:'quoteOpen',seo:'seoOpen',settings:'settings',voice:'realVoiceOpen',pc:'pcHelpOpen',performance:'perfOpen',update:'updateOpen',tiktok:'tiktokOpen',twitch:'twitchOpen',facebook:'facebookOpen',streaming:'twitchOpen',musiclinks:'musicLinksOpen'};
 const el=document.getElementById(ids[action.panel]);
 if(action.panel==='seo'&&action.text){document.getElementById('seoURL').value=action.text;document.getElementById('seoConfirm').checked=false;}
 if(action.panel==='photo'&&action.text)document.getElementById('photoPrompt').value=action.text;
 if(action.panel==='video'&&action.text)document.getElementById('videoTopic').value=action.text;
 // Called after chat controls become enabled.
 if(el)el.click();
 if(!action.id||!['photo','video'].includes(action.panel))return;
 const kind=action.panel,s=document.getElementById(kind+'Status'),make=document.getElementById(kind==='photo'?'makePhoto':'makeVideo');
 if(make)make.disabled=true;
 try{
 for(let i=0;i<720;i++){const r=await api(kind+'/status',{id:action.id});if(r.status==='failed')throw Error(r.error||'Generation failed.');
 if(r.status==='complete'){if(kind==='photo'){const im=document.getElementById('photoPreview');im.src=r.url;im.hidden=false;}else{const v=document.getElementById('movie'),d=document.getElementById('videoDownload');v.src=r.url;v.hidden=false;d.href=r.url+'?download=1';d.hidden=false;}s.textContent='Finished and saved to your local media library.';return;}s.textContent='Generating locally…';await new Promise(r=>setTimeout(r,2500));}
 s.textContent='Check saved media later; the job may still be running.';
 }catch(e){s.textContent=e.message;}finally{if(make)make.disabled=false;}
};

async function pollOwnerTool(){
 if(ownerToolPolling||document.hidden||busy||document.querySelector('dialog[open]'))return;
 ownerToolPolling=true;
 try{
  const r=await api('owner-tool/status'),ev=r.event;
  if(!ownerToolInitialized){ownerToolInitialized=true;if(ev&&!r.active){ownerToolSeen=ev.event_id;return;}}
  if(ev&&ev.event_id!==ownerToolSeen&&!document.hidden&&!busy&&!document.querySelector('dialog[open]'))window.handleOwnerTool(ev);
 }catch(e){}finally{ownerToolPolling=false;}
}
setInterval(pollOwnerTool,3000);pollOwnerTool();
document.addEventListener('visibilitychange',()=>{if(!document.hidden)pollOwnerTool()});
