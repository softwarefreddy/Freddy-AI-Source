'use strict';
(()=>{
 const el=id=>document.getElementById(id),dialog=el('studioCompanionDialog');if(!dialog)return;
 let state=null,timer=null,pending=false,pairCode='',pairExpiry=0,releaseDirty=false;
 const note=text=>{el('studioCompanionStatus').textContent=text;};
 const call=(op,b={})=>api('studio/v1/owner/'+op,b);
 function options(select,items,value,placeholder){
  const old=value??select.value;select.replaceChildren();
  if(!items.length){let o=document.createElement('option');o.value='';o.textContent=placeholder;select.append(o);return;}
  for(const x of items){const o=document.createElement('option');o.value=String(x.value);o.textContent=x.label;select.append(o);}
  if(items.some(x=>String(x.value)===String(old)))select.value=String(old);
 }
 function render(data,initial=false){
  state=data;if(initial){el('studioReleaseUrl').value=data.release_url||'';el('studioReleaseSha').value=data.release_sha256||'';releaseDirty=false;}
  const local=location.hostname==='127.0.0.1';
  el('studioInstallState').textContent=data.native_windows?'Studio on this Freddy Windows host: '+(data.installed?'Installed (detected)':'Not detected'):(data.installed?'Studio detected on the Freddy host.':'Studio is Windows-only; installation detection refers to the Freddy host, not this browser computer.');
  el('studioInstallBundled').hidden=!(data.native_windows&&local&&data.bundled_available)||data.installed;
  let link=el('studioDownloadLink');link.hidden=!data.release_url;link.href=data.release_url||'#';
  if(data.release_url)link.textContent='Download Windows installer (verify SHA-256)';
  el('studioServerAddress').value=location.origin;
  if(pairCode&&Date.now()/1000<pairExpiry&&data.pair_expires_at===pairExpiry)el('studioPairCode').textContent='Code: '+pairCode+'  •  expires in '+Math.ceil(pairExpiry-Date.now()/1000)+'s';
  else {pairCode='';pairExpiry=0;el('studioPairCode').textContent=data.pair_expires_at?'A code has been generated in another panel; generate a fresh one if needed.':'No active pairing code.';}
  options(el('studioDevice'),(data.devices||[]).map(d=>({value:d.device,label:d.name+(d.online?' • Connected':' • Offline')})),data.selected||el('studioDevice').value,'No paired Studio');
  const device=(data.devices||[]).find(d=>d.device===el('studioDevice').value);
  el('studioOnline').textContent=device?(device.online?'Connected. Commands are sent when Studio polls.':'Paired but offline. Open Studio and connect first.'):'No paired Studio.';
  options(el('studioPad'),(device?.capabilities?.pads||[]).map(p=>({value:p.pad,label:'Pad '+p.pad+' — '+p.label})),null,'No sound pads advertised');
  options(el('studioRGB'),(device?.capabilities?.effects||[]).map(e=>({value:e,label:e})),null,'No effects advertised');
  el('studioVoiceEnable').checked=data.voice_enabled===true;
  el('studioPrivateChatEnable').disabled=!device;el('studioPrivateChatEnable').checked=device?.chat_allowed===true;
  el('studioLinkedVoiceEnable').disabled=!device?.chat_allowed;el('studioLinkedVoiceEnable').checked=device?.chat_allowed===true&&device?.voice_allowed===true;
  for(const id of ['studioPlay','studioStop','studioSetRGB','studioStopRGB','studioReadStatus'])el(id).disabled=!device?.online;
  el('studioPlay').disabled=el('studioPlay').disabled||!el('studioPad').value;el('studioSetRGB').disabled=el('studioSetRGB').disabled||!el('studioRGB').value;
  el('studioRevoke').disabled=!device;
  let log=el('studioCommandLog');log.replaceChildren();
  if(!(data.commands||[]).length){let p=document.createElement('p');p.className='fine';p.textContent='No commands yet.';log.append(p);}
  for(const cmd of data.commands||[]){let p=document.createElement('p');p.className='fine';p.textContent=cmd.action.replaceAll('_',' ')+' • '+cmd.state+' • '+cmd.message;log.append(p);}
 }
 async function refresh(initial=false){if(pending||!dialog.open)return;pending=true;try{render(await call('state'),initial);}catch(e){note(e.message);}finally{pending=false;}}
 async function doAction(op,b={}){try{const r=await call(op,b);await refresh();return r;}catch(e){note(e.message);return null;}}
 async function command(action,args={}){let device=el('studioDevice').value;if(!device)return;let req={device,action,args};if(globalThis.crypto?.randomUUID)req.request_id=crypto.randomUUID();let r=await doAction('command',req);if(r)note('Requested '+r.action.replaceAll('_',' ')+'. Waiting for Studio acknowledgement.');}
 el('studioCompanionOpen').onclick=()=>{dialog.showModal();refresh(true);clearInterval(timer);timer=setInterval(()=>refresh(),1800);};
 dialog.addEventListener('close',()=>{clearInterval(timer);timer=null;pairCode='';});
 el('studioPairGenerate').onclick=async()=>{try{let r=await call('pair-code');pairCode=r.code;pairExpiry=r.expires_at;note('Enter this one-time code in Stream Studio.');await refresh();}catch(e){note(e.message);}};
 el('studioPairCancel').onclick=async()=>{pairCode='';pairExpiry=0;await doAction('cancel-pair');note('Unused pairing code cancelled.');};
 el('studioDevice').onchange=()=>doAction('settings',{selected:el('studioDevice').value||null});
 el('studioVoiceEnable').onchange=()=>doAction('settings',{voice_enabled:el('studioVoiceEnable').checked});
 el('studioPrivateChatEnable').onchange=async()=>{let device=el('studioDevice').value;if(!device)return;let allowed=el('studioPrivateChatEnable').checked;let r=await doAction('chat-permission',{device,allowed});if(r)note(allowed?'Private assistant chat enabled for this Studio only.':'Private assistant chat revoked and its private context cleared.');else refresh();};
 el('studioLinkedVoiceEnable').onchange=async()=>{let device=el('studioDevice').value;if(!device)return;let allowed=el('studioLinkedVoiceEnable').checked;let r=await doAction('voice-permission',{device,allowed});if(r)note(allowed?'Linked Freddy voices enabled for this Studio only.':'Linked voice permission revoked and transient audio cleared.');else refresh();};
 el('studioPlay').onclick=()=>command('play_sound',{pad:Number(el('studioPad').value)});
 el('studioStop').onclick=()=>command('stop_sounds');
 el('studioSetRGB').onclick=()=>command('rgb_effect',{effect:el('studioRGB').value});
 el('studioStopRGB').onclick=()=>command('rgb_stop');
 el('studioReadStatus').onclick=()=>command('status');
 el('studioRevoke').onclick=async()=>{let device=el('studioDevice').value;if(!device)return;let r=await doAction('revoke',{device});if(r)note('Pairing revoked. That Studio can no longer receive commands.');};
 el('studioSaveRelease').onclick=async()=>{let r=await doAction('settings',{release_url:el('studioReleaseUrl').value.trim(),release_sha256:el('studioReleaseSha').value.trim()});if(r){render(r,true);note('Release details saved. Verify the downloaded file before running setup.');}};
 el('studioInstallBundled').onclick=async()=>{el('studioInstallBundled').disabled=true;note('Checking bundled installer SHA-256…');try{let r=await call('install-bundled',{confirm:true});note(r.message);}catch(e){note(e.message);}finally{el('studioInstallBundled').disabled=false;await refresh();}};
 el('studioSetupFile').onchange=async()=>{const file=el('studioSetupFile').files?.[0],out=el('studioFileVerify');if(!file)return;if(!state?.release_sha256){out.textContent='Save the expected release SHA-256 first.';return;}if(!globalThis.crypto?.subtle||file.size>512000000){out.textContent='Cannot hash this file here. Verify SHA-256 using Windows Get-FileHash before running it.';return;}try{out.textContent='Calculating SHA-256 locally…';const digest=await crypto.subtle.digest('SHA-256',await file.arrayBuffer()),actual=[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join('');out.textContent=actual===state.release_sha256?'SHA-256 matches the saved release hash. Run Setup.exe manually if you trust the creator.':'SHA-256 MISMATCH. Do not run this installer.';}catch(e){out.textContent='Could not verify the selected file.';}};
})();
