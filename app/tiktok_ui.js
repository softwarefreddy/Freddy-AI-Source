'use strict';
(()=>{
 const d=$('tiktokDialog'),s=$('tiktokStatus'),log=$('tiktokLog');let timer=null,spoken=false,speaking=false,seen=new Set();
 function ask(t){return new Promise(resolve=>{const q=document.createElement('dialog'),p=document.createElement('p'),a=document.createElement('div'),yes=document.createElement('button'),no=document.createElement('button');q.className='delete-confirm-dialog';p.textContent=t;a.className='actions';yes.textContent='Confirm';no.textContent='Cancel';yes.type=no.type='button';let ok=false;yes.onclick=()=>{ok=true;q.close()};no.onclick=()=>q.close();a.append(no,yes);q.append(p,a);document.body.append(q);q.addEventListener('close',()=>{q.remove();resolve(ok)},{once:true});q.showModal();no.focus()})}
 function render(r){s.textContent=r.state+' • '+r.mode+' • '+r.forwarded+' forwarded to connector (not confirmed delivered)';$('tiktokIndicator').textContent=r.running?' • '+r.mode.toUpperCase():'';
  $('tiktokPreview').disabled=r.running||!r.supported;$('tiktokAuto').disabled=r.running||!r.supported;$('tiktokStop').disabled=!r.running;log.replaceChildren();
  for(const x of r.logs){const a=document.createElement('article'),head=document.createElement('strong'),t=document.createElement('p'),p=document.createElement('p');a.className='music-track';head.textContent=x.user+' • '+x.status;t.textContent=x.text;p.textContent='[Freddy AI] '+x.reply;a.append(head,t,p);
   if(r.running&&r.outbound&&r.mode==='preview'&&x.status==='Preview'){const button=document.createElement('button');button.type='button';button.textContent='Forward this reply';button.onclick=async()=>{if(await ask('Forward this exact reply to the dedicated TikTok chatbot action? It may appear publicly.'))await call('approve',{id:x.id,confirm:true})};a.append(button)}log.append(a)}
  if(spoken&&r.running&&!speaking&&!busy&&!(typeof speechSession!=='undefined'&&speechSession)){const replies=r.logs.filter(x=>x.status==='Forwarded (unverified)'&&!seen.has(x.id));for(const x of r.logs)seen.add(x.id);if(seen.size>2000)seen=new Set(r.logs.map(x=>x.id));if(replies.length){speaking=true;const voice=$('tiktokVoice').value;speak(replies[0].reply,voice?{voice_id:voice}:{}).catch(()=>{}).finally(()=>speaking=false)}}
  if(!r.running&&spoken)voiceOff()
 }
 async function call(action,b={}){try{const r=await api('tiktok/'+action,b);render(r);return r}catch(e){s.textContent=e.message;return null}}
 function voiceOff(){spoken=false;$('tiktokRead').checked=false;if(speaking&&typeof speechSession!=='undefined'&&speechSession)$('speechStop').click()}
 window.stopTikTokVoice=voiceOff;
 async function voices(){try{const r=await api('state'),v=$('tiktokVoice'),old=v.value;v.replaceChildren(new Option('Current Freddy voice',''));for(const [id,label] of Object.entries(r.voices||{}))v.append(new Option(label,id));if([...v.options].some(x=>x.value===old))v.value=old}catch{}}
 $('tiktokOpen').onclick=()=>{d.showModal();voices();call('status');if(!timer)timer=setInterval(()=>call('status'),2500)};
 d.addEventListener('close',()=>{$('tiktokPassword').value='';if(!spoken&&timer){clearInterval(timer);timer=null}});
 $('tiktokRead').onchange=async()=>{if(!$('tiktokRead').checked){voiceOff();return}const r=await call('status');if(!r?.running){voiceOff();s.textContent='Connect the bridge first.';return}seen=new Set(r.logs.map(x=>x.id));spoken=true;if(!timer)timer=setInterval(()=>call('status'),2500)};
 $('tiktokStop').onclick=()=>{voiceOff();call('stop')};
 async function start(mode){const outbound=$('tiktokOutbound').checked;
  if(!$('tiktokOwn').checked){s.textContent='Confirm the connected stream belongs to you.';return}
  if(mode==='auto'&&!outbound){s.textContent='Automatic text replies require the outbound action.';return}
  if(outbound&&!$('tiktokActionConfirmed').checked){s.textContent='Confirm the dedicated action is configured.';return}
  if(!await ask(mode==='auto'?'Enable public automatic replies to your own TikTok LIVE through TikFinity?':'Start preview? No messages are forwarded unless individually approved.')) return;
  const ai=$('tiktokAI').checked;if(ai&&!await ask('Allow bounded local AI replies from public viewer comments and your public stream note?'))return;
  const password=$('tiktokPassword').value;$('tiktokPassword').value='';
  await call('start',{channel:$('tiktokChannel').value.trim(),event_port:Number($('tiktokEventPort').value),bot_port:Number($('tiktokBotPort').value),password,outbound,action_confirm:$('tiktokActionConfirmed').checked,mode,ai,ai_confirm:ai,note:$('tiktokNote').value.trim(),confirm:true});
 }
 $('tiktokPreview').onclick=()=>start('preview');$('tiktokAuto').onclick=()=>start('auto');
 $('tiktokCopyCode').onclick=async()=>{try{await navigator.clipboard.writeText($('tiktokCode').value);s.textContent='Action code copied.'}catch{$('tiktokCode').focus();$('tiktokCode').select();s.textContent='Select and copy this code manually.'}};
 const oldStop=window.stopCohost;window.stopCohost=async()=>{voiceOff();if(oldStop)await oldStop();else await api('cohost/stop');await call('status')};
})();
