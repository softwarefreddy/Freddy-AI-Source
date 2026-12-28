'use strict';
(()=>{
 const d=$('alexaDialog'),note=$('alexaStatus'),pair=$('alexaPairStatus'),model=$('alexaModel'),id=$('alexaSkillId');
 let initial=false,working=false;
 function draw(r){note.textContent=r.status;pair.textContent=r.paired?'Paired account approved.':r.pending_code?'Pending pairing: code '+r.pending_code+'. Compare it with the Echo before approving.':r.armed?'Pairing armed. Ask Alexa to open Freddy Assistant.':'Not paired.';
  $('alexaInstall').disabled=working||r.installing||r.running;
  $('alexaStart').disabled=working||!r.installed||r.running||r.installing;
  $('alexaStop').disabled=working||!r.running;
  $('alexaArm').disabled=working||!r.ready||r.paired;
  $('alexaApprove').disabled=working||!r.pending_code;
  $('alexaForget').disabled=working||(!r.paired&&!r.armed&&!r.pending_code);
  if(!initial){id.value=r.skill_id||'';model.value=r.model||'';initial=true}
 }
 async function tick(){if(!d.open||working)return;try{draw(await api('alexa/status'))}catch(e){note.textContent=e.message}}
 async function action(name,b){working=true;try{let r=await api('alexa/'+name,{confirm:true,...b});working=false;draw(r)}catch(e){working=false;note.textContent=e.message}}
 $('alexaOpen').onclick=async()=>{initial=false;d.showModal();try{const r=await api('models');model.replaceChildren(new Option('Automatic fast local model',''));for(const name of r.models||[])if(typeof name==='string'&&!name.toLowerCase().includes('cloud'))model.append(new Option(name,name))}catch{}tick()};
 $('alexaRefresh').onclick=tick;
 $('alexaInstall').onclick=()=>{if(confirm('Install the free Amazon verification SDK in a separate Python environment on this Windows computer? It does not change your existing voice or AI engines.'))action('install',{})};
 $('alexaStart').onclick=()=>{if(confirm('Start the signed-request-only Alexa gateway on local loopback port 8790? No internet tunnel is opened by Freddy.'))action('start',{skill_id:id.value.trim(),model:model.value})};
 $('alexaStop').onclick=()=>action('stop',{});
 $('alexaArm').onclick=()=>action('arm',{});
 $('alexaApprove').onclick=()=>{const code=$('alexaPairCode').value.trim();if(confirm('Approve this Alexa account only if its spoken code matches the pending code?'))action('approve',{code});$('alexaPairCode').value=''};
 $('alexaForget').onclick=()=>{if(confirm('Revoke the currently paired Amazon account and cancel pairing?'))action('forget',{})};
 setInterval(tick,1500);
})();
