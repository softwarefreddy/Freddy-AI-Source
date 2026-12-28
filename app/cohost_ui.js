'use strict';
(()=>{
 const mode=$('avatarMode'),info=$('avatarStatus'),controls=$('avatarRosterControls');
 const hosts=window.FREDDY_COHOST_HOSTS,keys=Object.keys(hosts),inputs={},voices={},speeds={},cards={};const builtins=[...keys];let customRows=[];
 const designKeys={theme:'odTheme',layout:'odLayout',anchor:'odAnchor',background:'odBackground',accent:'odAccent',card:'odCard',text:'odText',title:'odTitle',width:'odWidth',radius:'odRadius',gap:'odGap',caption_size:'odCaptionSize',header:'odHeader',names:'odNames',status:'odStatus',captions:'odCaptions',motion:'odMotion'};
 let savedDesign=window.normaliseCohostDesign(),draftDesign={...savedDesign},designDirty=false,demo=false;
 function populateDesign(value){draftDesign=window.normaliseCohostDesign(value);for(const [k,id] of Object.entries(designKeys)){const el=$(id);if(!el)continue;if(typeof draftDesign[k]==='boolean')el.checked=draftDesign[k];else el.value=String(draftDesign[k]);}}
 function readDesign(){let value={};for(const [k,id] of Object.entries(designKeys)){const el=$(id);if(!el)continue;const type=typeof savedDesign[k];value[k]=type==='boolean'?el.checked:type==='number'?Number(el.value):el.value;}return window.normaliseCohostDesign(value)}
 function designMessage(text){if($('odMessage'))$('odMessage').textContent=text}
 for(const id of Object.values(designKeys))if($(id))$(id).oninput=()=>{draftDesign=readDesign();designDirty=true;previewDraft();designMessage('Unsaved preview — click Save overlay design to update your stream.');};
 if($('odSave'))$('odSave').onclick=async()=>{try{const r=await api('tikfinity/overlay_design',{confirm:true,design:readDesign()});savedDesign=window.normaliseCohostDesign(r.design);populateDesign(savedDesign);designDirty=false;lastSent=0;if(!active)publish();designMessage('Saved permanently. Open overlay and OBS source update automatically.')}catch(e){designMessage(e.message)}};
 if($('odReset'))$('odReset').onclick=()=>{populateDesign(window.cohostDesignDefaults);designDirty=true;previewDraft();designMessage('Defaults previewed. Save to apply them.');};
 if($('odPreview'))$('odPreview').onclick=()=>{if(active){designMessage('Wait until the host finishes talking.');return}demo=true;const host=draft[0]||'byte';window.paintCohost?.({host,phase:'playing',jaw:.62,rounded:.5,roster:draft.length?draft:['alex','nova','byte'],caption:'Welcome to the stream! This is a private overlay preview.',design:draftDesign});designMessage('Silent preview only. Nothing is broadcast.');setTimeout(()=>{demo=false;previewDraft()},3500)};
 const presets={off:[],duo:['alex','nova'],humans:['alex','nova','dylan','riley'],cartoons:['byte','maple'],all:[...keys]};
 for(const key of keys)presets[key]=[key];
 let roster=[],draft=[];
 function addCard(key,host){
  const card=document.createElement('article');card.className='avatar-choice';
  const head=document.createElement('label'),check=document.createElement('input'),img=document.createElement('img'),label=document.createElement('span');
  check.type='checkbox';check.setAttribute('aria-label','Include '+host.name);img.src=window.FREDDY_COHOST_PHOTOS[key].idle;img.alt=host.name;
  label.textContent=host.name+' • '+host.kind;head.append(check,img,label);
  const select=document.createElement('select');select.setAttribute('aria-label',host.name+' voice');const voiceLabel=document.createElement('label');voiceLabel.textContent='Voice';voiceLabel.append(select);
  const speedLabel=document.createElement('label'),pace=document.createElement('input'),paceText=document.createElement('span');pace.type='range';pace.min='0.75';pace.max='1.30';pace.step='0.05';pace.value='1';paceText.textContent='Speech speed: 1.00×';speedLabel.append(paceText,pace);pace.oninput=()=>{paceText.textContent='Speech speed: '+Number(pace.value).toFixed(2)+'×'};
  const test=document.createElement('button');test.type='button';test.textContent='Test '+host.name;test.onclick=()=>window.speakCohostRow({avatar:key,reply:host.test}).catch(e=>info.textContent=e.message);
  card.append(head,voiceLabel,speedLabel);
  if(key==='byte'){const effect=document.createElement('select'),effectLabel=document.createElement('label');effect.id='byteVoiceEffect';effectLabel.textContent='Byte voice effect';effectLabel.append(effect);for(const [value,label] of [['robot','Robotic (default)'],['light','Light metallic'],['off','Natural voice']])effect.append(new Option(label,value));effect.value=get('freddy-byte-effect')||'robot';effect.onchange=()=>set('freddy-byte-effect',effect.value);card.append(effectLabel)}
  card.append(test);controls.append(card);cards[key]=card;inputs[key]=check;voices[key]=select;speeds[key]=pace;
  check.onchange=()=>{mode.value='custom';draft=keys.filter(k=>inputs[k].checked);if(draft.length>6){check.checked=false;draft=keys.filter(k=>inputs[k].checked);info.textContent='Choose up to six hosts per overlay.'}previewDraft()};
 }
 for(const key of builtins)addCard(key,hosts[key]);
 function checkRoster(list){draft=keys.filter(k=>list.includes(k));for(const k of keys)inputs[k].checked=draft.includes(k);previewDraft()}
 function previewDraft(){if(!active&&!demo)window.paintCohost?.({roster:draft.length?draft:['alex','nova'],design:draftDesign,custom_hosts:publicCustom()})}
 mode.onchange=()=>{if(mode.value!=='custom')checkRoster(presets[mode.value]||[])};
 let available={},saved='off',active=null,channel=null,lastFrame='',lastSent=0,popup,obsEnabled=false,obsInFlight=false,obsNext=null,obsChecking=false,obsErrorAt=0,obsStatusAt=0,liveTest=false;
 const source=globalThis.crypto?.randomUUID?.()||('tab-'+Date.now()+'-'+Math.random().toString(36).slice(2));
 try{channel=new BroadcastChannel('freddy-live-cohosts-v1');channel.onmessage=e=>{if(e.data?.type==='overlay-ready')lastSent=0}}catch{}
 function get(key){try{return localStorage.getItem(key)}catch{return null}}
 function set(key,value){try{localStorage.setItem(key,value)}catch{}}
 function publish(host='',phase='idle',mouth=false,caption='',jaw=0,rounded=0){
  const data={type:'cohost',host,phase,mouth,caption,roster,jaw,rounded,design:savedDesign,source,custom_hosts:publicCustom()},frame=JSON.stringify(data);
  if(frame===lastFrame&&Date.now()-lastSent<900)return;
  lastFrame=frame;lastSent=Date.now();if(!demo)window.paintCohost?.({...data,design:draftDesign});channel?.postMessage(data);if(obsEnabled){obsNext=data;flushObs()}
 }
 async function flushObs(){
  if(!obsEnabled||obsInFlight||!obsNext)return;
  const frame=obsNext;obsNext=null;obsInFlight=true;
  try{const r=await api('tikfinity/overlay_frame',frame);if(!r.enabled){obsEnabled=false;$('cohostObsUrl').value='';info.textContent='OBS source expired or stopped. Create a new one.'}else if($('cohostObsStatus')&&r.accepted!==false&&Date.now()-obsStatusAt>900){obsStatusAt=Date.now();$('cohostObsStatus').textContent='Live relay connected • '+(frame.phase==='playing'?'Speaking • mouth '+Math.round(frame.jaw*100)+'%':frame.phase==='pending'?'Preparing voice':frame.phase==='paused'?'Paused':'Ready');}}catch(e){if(Date.now()-obsErrorAt>2500){obsErrorAt=Date.now();if($('cohostObsStatus'))$('cohostObsStatus').textContent='Overlay relay interrupted; retrying.'}}finally{obsInFlight=false}
 }
 async function resumeObs(){
  if(obsChecking)return;obsChecking=true;
  try{const r=await api('tikfinity/overlay_status');if(r.enabled&&typeof r.path==='string'&&/^\/cohost-view\/[a-f0-9]{48}\/cohost_overlay\.html$/.test(r.path)){const was=obsEnabled;obsEnabled=true;$('cohostObsUrl').value=location.origin+r.path;if(!was){lastSent=0;if(!active)publish();if($('cohostObsStatus'))$('cohostObsStatus').textContent='Restored active OBS relay.'}}else if(r.enabled===false){obsEnabled=false;obsNext=null;$('cohostObsUrl').value='';if($('cohostObsStatus'))$('cohostObsStatus').textContent='No active link. Create an OBS link.'}}catch{}finally{obsChecking=false}
 }
 setInterval(resumeObs,5000);
 if(typeof location!=='undefined')resumeObs();
 if($('cohostObsLiveTest'))$('cohostObsLiveTest').onclick=async()=>{
  if(active||liveTest||speechSession){info.textContent='Wait until speaking finishes.';return}
  if(!obsEnabled&&!popup){info.textContent='Open the overlay or create an OBS link first.';return}
  if(!confirm('Show a silent three-second mouth-motion test on your public overlay?'))return;
  liveTest=true;const host=roster[0]||'byte',start=performance.now();
  const run=()=>{const t=performance.now()-start;if(!liveTest)return;if(t>=3000){liveTest=false;publish();return}const jaw=(Math.floor(t/220)%2)?.95:0;publish(host,'playing',jaw>0,'Silent overlay animation test',jaw,0);setTimeout(run,100)};run();
 };
 if($('cohostObsCreate'))$('cohostObsCreate').onclick=async()=>{
  if(!confirm('Create an eight-hour, read-only private OBS overlay link? Anyone on your network with this link can see the public avatars and captions until revoked.'))return;
  try{const r=await api('tikfinity/overlay_open',{confirm:true});$('cohostObsUrl').value=location.origin+r.path;obsEnabled=true;lastSent=0;if(!active)publish();info.textContent='Paste this private URL into an OBS Browser Source (1280 × 720). Capture Freddy audio separately.'}catch(e){info.textContent=e.message}
 };
 if($('cohostObsCopy'))$('cohostObsCopy').onclick=()=>copyText($('cohostObsUrl').value);
 if($('cohostObsStop'))$('cohostObsStop').onclick=async()=>{try{await api('tikfinity/overlay_close');obsEnabled=false;obsNext=null;liveTest=false;$('cohostObsUrl').value='';info.textContent='OBS source revoked.'}catch(e){info.textContent=e.message}};
 setInterval(flushObs,65);
 function publicCustom(){return customRows.filter(x=>roster.includes(x.id)||draft.includes(x.id)||active?.host===x.id).map(({id,name,avatar})=>({id,name,avatar}))}
 function syncCustom(rows){
   customRows=rows;
   for(const key of [...keys])if(key.startsWith('custom_')&&!rows.some(x=>x.id===key)){cards[key]?.remove();delete cards[key];delete inputs[key];delete voices[key];delete speeds[key];delete hosts[key];delete window.FREDDY_COHOST_PHOTOS[key];keys.splice(keys.indexOf(key),1)}
   for(const item of rows){
    const key=item.id,known=keys.includes(key);hosts[key]={name:item.name,kind:'Custom fictional host',voice:item.voice_id,test:'Hello! I am '+item.name+', your custom AI co-host.'};window.FREDDY_COHOST_PHOTOS[key]={idle:item.avatar};
    if(known){cards[key]?.remove();delete cards[key];delete inputs[key];delete voices[key];delete speeds[key]}else keys.push(key);
    addCard(key,hosts[key]);
   }
   roster=roster.filter(x=>keys.includes(x));draft=draft.filter(x=>keys.includes(x));renderEditorChoices();
 }
 function chosenVoice(key){return voices[key]?.value||''}
 const editor=document.createElement('details');editor.open=true;const heading=document.createElement('summary');heading.textContent='Custom Co-host Studio';editor.append(heading);
 const note=document.createElement('p');note.textContent='Create up to eight fictional hosts using your own image and an installed voice. Custom portraits react to speaking but do not synthesize lip shapes. Choose up to six hosts for the active roster. Images stay local except on the overlay you deliberately share.';editor.append(note);
 const grid=document.createElement('div');grid.className='quote-grid';editor.append(grid);
 function labelField(c,caption){const l=document.createElement('label');l.textContent=caption;l.append(c);grid.append(l);return c}
 const selectCustom=labelField(document.createElement('select'),'Custom host');
 const customName=labelField(document.createElement('input'),'Display name');customName.maxLength=48;
 const personality=labelField(document.createElement('textarea'),'Personality & speaking style');personality.maxLength=1200;personality.rows=4;
 const voiceChoice=labelField(document.createElement('select'),'Installed voice');
 const photo=labelField(document.createElement('input'),'Own avatar image');photo.type='file';photo.accept='image/png,image/jpeg,image/webp';
 const photoPreview=document.createElement('img');photoPreview.className='custom-cohost-preview';photoPreview.alt='Avatar preview';photoPreview.hidden=true;grid.append(photoPreview);
 const actions=document.createElement('div');actions.className='actions';editor.append(actions);const editorStatus=document.createElement('p');editorStatus.className='fine';editorStatus.setAttribute('role','status');editor.append(editorStatus);
 let avatarData=null;let imageLoading=false;
 function renderEditorChoices(){
    const selected=selectCustom.value,voice=voiceChoice.value;
    selectCustom.replaceChildren(new Option('Create new custom host',''));for(const row of customRows)selectCustom.append(new Option(row.name,row.id));selectCustom.value=customRows.some(x=>x.id===selected)?selected:'';
    voiceChoice.replaceChildren(new Option('Current Freddy voice',''));for(const [id,label] of Object.entries(available))voiceChoice.append(new Option(label,id));voiceChoice.value=Object.hasOwn(available,voice)?voice:'';
 }
 function loadCustom(id){const row=customRows.find(x=>x.id===id);selectCustom.value=row?.id||'';customName.value=row?.name||'';personality.value=row?.personality||'';voiceChoice.value=row?.voice_id||'';photo.value='';avatarData=null;photoPreview.hidden=!row;if(row)photoPreview.src=row.avatar;else photoPreview.removeAttribute('src');editorStatus.textContent=row?'Editing '+row.name:'New fictional co-host.'}
 selectCustom.onchange=()=>loadCustom(selectCustom.value);
 photo.onchange=async()=>{
    const file=photo.files?.[0];if(!file)return;avatarData=null;imageLoading=true;
    try{if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>8000000)throw Error('Use a PNG, JPEG or WebP file under 8 MB.');
      const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(file)});
      const img=await new Promise((resolve,reject)=>{const im=new Image();im.onload=()=>resolve(im);im.onerror=()=>reject(Error('Image could not be decoded.'));im.src=data});
      if(!img.naturalWidth||!img.naturalHeight||img.naturalWidth*img.naturalHeight>25000000)throw Error('Choose a smaller image.');
      const ratio=Math.min(1,256/Math.max(img.naturalWidth,img.naturalHeight));const canvas=document.createElement('canvas');canvas.width=Math.max(1,Math.round(img.naturalWidth*ratio));canvas.height=Math.max(1,Math.round(img.naturalHeight*ratio));canvas.getContext('2d').drawImage(img,0,0,canvas.width,canvas.height);avatarData=canvas.toDataURL('image/png');photoPreview.src=avatarData;photoPreview.hidden=false;editorStatus.textContent='Avatar decoded and resized locally. Save to persist.';
    }catch(e){photo.value='';editorStatus.textContent=e.message||'Avatar image could not be read.'}finally{imageLoading=false}
 };
 function button(label,action){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=action;actions.append(b);return b}
 button('Save custom host',async()=>{if(imageLoading){editorStatus.textContent='Wait for the image preview.';return}if(active||speechSession){editorStatus.textContent='Wait for speaking to finish.';return}if(!confirm('Save this custom fictional co-host locally?'))return;try{const r=await api('tikfinity/custom_hosts',{action:'save',confirm:true,id:selectCustom.value,name:customName.value,personality:personality.value,voice_id:voiceChoice.value,avatar:avatarData});set('freddy-cohost-'+r.id,voiceChoice.value);await window.refreshCohostVoices();loadCustom(r.id);editorStatus.textContent='Saved. Select this host in the roster and save the roster.'}catch(e){editorStatus.textContent=e.message}});
 button('Preview voice (private)',async()=>{if(speechSession||active){editorStatus.textContent='Wait for speaking to finish.';return}try{await speak('Hello! I am '+(customName.value.trim()||'your custom AI co-host')+'.',{...(voiceChoice.value?{voice_id:voiceChoice.value}:{})});editorStatus.textContent='Private voice preview complete.'}catch(e){editorStatus.textContent=e.message}});
 button('New host',()=>loadCustom(''));
 button('Delete host',async()=>{if(active||speechSession){editorStatus.textContent='Wait for speaking to finish.';return}const id=selectCustom.value;if(!id||!confirm('Delete this custom co-host and remove it from the roster? Built-in hosts remain.'))return;try{await api('tikfinity/custom_hosts',{action:'delete',id,confirm:true});await window.refreshCohostVoices();loadCustom('');editorStatus.textContent='Custom host deleted.'}catch(e){editorStatus.textContent=e.message}});
 button('Reset custom hosts',async()=>{if(active||speechSession){editorStatus.textContent='Wait for speaking to finish.';return}if(!confirm('Delete all custom co-hosts? Built-ins and other Freddy settings remain.'))return;try{await api('tikfinity/custom_hosts',{action:'reset',confirm:true});await window.refreshCohostVoices();loadCustom('');editorStatus.textContent='Custom hosts reset.'}catch(e){editorStatus.textContent=e.message}});
 controls.parentNode.insertBefore(editor,controls);
 window.refreshCohostVoices=async()=>{
  try{
   const [state,config,custom]=await Promise.all([api('state'),api('tikfinity/status'),api('tikfinity/custom_hosts',{action:'list'})]);available=state.voices||{};syncCustom(custom.hosts||[]);saved=config.avatar_mode||'off';mode.value=saved;
   roster=Array.isArray(config.avatar_roster)?config.avatar_roster.filter(k=>keys.includes(k)):(presets[saved]||[]);
   savedDesign=window.normaliseCohostDesign(config.overlay_design);if(!designDirty)populateDesign(savedDesign);
   checkRoster(roster);if(typeof location!=='undefined')await resumeObs();
   for(const key of keys){
    const selector=voices[key],choice=get('freddy-cohost-'+key)??hosts[key].voice;selector.replaceChildren(new Option('Current Freddy voice',''));
    for(const [id,label] of Object.entries(available))selector.append(new Option(label,id));
    selector.value=Object.hasOwn(available,choice)?choice:'';const pace=Number(get('freddy-cohost-speed-'+key)??1);speeds[key].value=Number.isFinite(pace)&&pace>=.75&&pace<=1.30?String(pace):'1';speeds[key].oninput();
   }
   if(builtins.some(k=>!Object.hasOwn(available,hosts[k].voice)))info.textContent='Install the free Kokoro realistic voice pack for every default character voice. You can use any installed voice.';
   lastSent=0;if(!active)publish();
  }catch(e){info.textContent=e.message}
 };
 $('avatarApply').onclick=async()=>{
  try{
   const picked=mode.value==='custom'?keys.filter(k=>inputs[k].checked):(presets[mode.value]||[]);
   if(mode.value==='custom'&&!picked.length){info.textContent='Choose at least one host or Freddy voice only.';return}
   const result=await api('tikfinity/avatar_mode',{mode:mode.value,roster:picked,confirm:true});saved=result.avatar_mode;roster=result.avatar_roster||picked;
   for(const key of keys){set('freddy-cohost-'+key,voices[key].value);set('freddy-cohost-speed-'+key,speeds[key].value)}
   checkRoster(roster);lastSent=0;if(!active)publish();
   info.textContent=roster.length?'Saved permanently: '+roster.map(k=>hosts[k].name).join(', ')+'. Enable Auto Speak for new viewer events.':'Freddy voice only.';
  }catch(e){info.textContent=e.message}
 };
 $('avatarOverlay').onclick=()=>{
  popup=window.open('/cohost-overlay','freddy_human_cohosts','popup,width=900,height=620');
  if(!popup)info.textContent='Allow pop-ups for Freddy and try again.';else{popup.focus();info.textContent='Capture the Freddy LIVE overlay window in OBS or TikTok LIVE Studio. Audio still plays through the main Freddy tab.'}
 };
 window.selectedCohost=()=>roster[0];
 // Read the PCM amplitude already returned by the existing speech endpoint.
 // No audio is sent to the overlay, no microphone access or playback rerouting.
 function rmsEnvelope(encoded){
  try{
   const bytes=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0)),v=new DataView(bytes.buffer);
   const four=i=>String.fromCharCode(...bytes.subarray(i,i+4));if(four(0)!=='RIFF'||four(8)!=='WAVE')return null;
   let fmt,offset,count;
   for(let i=12;i+8<=bytes.length;){const tag=four(i),size=v.getUint32(i+4,true),start=i+8,actual=Math.min(size,bytes.length-start);
    if(tag==='fmt '&&actual>=16){let format=v.getUint16(start,true);if(format===65534&&actual>=40)format=v.getUint16(start+24,true);fmt={format,ch:v.getUint16(start+2,true),rate:v.getUint32(start+4,true),bits:v.getUint16(start+14,true)}}
    if(tag==='data'){offset=start;count=actual;break}if(size>bytes.length-start)break;i=start+size+(size%2)}
   if(!fmt||offset==null||!fmt.ch||fmt.ch>8||fmt.rate<8000||fmt.rate>192000||!((fmt.format===1&&[8,16,24,32].includes(fmt.bits))||(fmt.format===3&&fmt.bits===32)))return null;
   const width=fmt.bits/8,step=fmt.ch*width,win=Math.max(1,Math.floor(fmt.rate*.04)),frames=[],stride=Math.max(1,Math.floor(fmt.rate/10000));
   function sample(p){if(fmt.format===3){const x=v.getFloat32(p,true);return Number.isFinite(x)?Math.max(-1,Math.min(1,x)):0}if(width===1)return (v.getUint8(p)-128)/128;if(width===2)return v.getInt16(p,true)/32768;if(width===3){const x=v.getUint8(p)|(v.getUint8(p+1)<<8)|(v.getUint8(p+2)<<16);return (x<<8>>8)/8388608}return v.getInt32(p,true)/2147483648}
   for(let f=0;f*step<count;f+=win){let sum=0,samples=0,cross=0,prev=0;const end=Math.min(count,(f+win)*step);
    for(let j=f*step;j+step<=end;j+=step*stride){let value=0;for(let ch=0;ch<fmt.ch;ch++){const x=sample(offset+j+ch*width);value+=x*x}sum+=value/fmt.ch;const first=sample(offset+j);if(samples&&((prev<0)!==(first<0)))cross++;prev=first;samples++}
    frames.push({rms:Math.sqrt(sum/Math.max(1,samples)),zcr:cross/Math.max(1,samples-1)});
   }
   const voiced=frames.map(f=>f.rms).filter(x=>x>.003).sort((a,b)=>a-b);const peak=Math.max(.025,voiced[Math.floor(voiced.length*.86)]||0);return {frames,peak};
  }catch{return null}
 }
 window.cohostEnvelope=rmsEnvelope;
 // Audio-reactive articulation, not phoneme-perfect lip-sync: a normalized
 // envelope drives gradual jaw opening and a low-frequency voicing hint
 // blends the rounded pose. Silent windows close the mouth.
 function articulation(signal,seconds,previous=0){
  const f=signal?.frames[Math.max(0,Math.floor(seconds/.04))];
  if(!f)return {jaw:0,rounded:0};
  const floor=Math.max(.003,signal.peak*.035),target=f.rms<=floor?0:Math.min(1,.22+.88*Math.sqrt((f.rms-floor)/Math.max(.011,signal.peak-floor)));
  const jaw=target===0?0:previous+(target-previous)*(target>previous?.78:.55);
  const rounded=jaw>.12&&jaw<.86?Math.max(0,Math.min(.8,(.24-f.zcr)*3.5))*(1-jaw*.45):0;
  return {jaw:Math.round(jaw*20)/20,rounded:Math.round(rounded*20)/20};
 }
 window.cohostArticulation=articulation;
 window.cohostAudioReady=(x,encoded)=>{if(active?.session===x){active.signal=rmsEnvelope(encoded);if(!active.signal&&$('cohostObsStatus'))$('cohostObsStatus').textContent='Voice audio format not recognised for animation.'}};
 window.speakCohostRow=async(row,fallback='')=>{
  const key=keys.includes(row.avatar)?row.avatar:roster[0],caption=String(row.reply||'').slice(0,250);
  if(!keys.includes(key))return speak(row.reply,fallback?{voice_id:fallback}:{});
  if(speechSession){info.textContent='Wait for the current reply, or stop speaking first.';return}
  liveTest=false;demo=false;
  const requested=chosenVoice(key),selected=Object.hasOwn(available,requested)?requested:fallback;
  const pace=Number(speeds[key]?.value||1);const promise=speak(row.reply,{...(selected?{voice_id:selected}:{}),speed:Number.isFinite(pace)&&pace>=.75&&pace<=1.30?pace:1,...(key==='byte'?{voice_effect:($('byteVoiceEffect')?.value||get('freddy-byte-effect')||'robot')}: {})});
  const session=speechSession;active={host:key,session,caption,signal:null,lastTick:0,elapsed:0,jaw:0,lastPhase:''};
  publish(key,'pending',false,caption);
  try{await promise}finally{if(active?.session===session){active=null;publish()}}
 };
 setInterval(()=>{
  if(liveTest)return;
  if(!active||active.session!==speechSession){if(active){active=null;publish()}else if(obsEnabled||popup||roster.length)publish();return}
  const {host,session,caption,signal}=active,phase=session?.phase||'idle';let jaw=0,rounded=0;
  const now=performance.now();if(phase==='playing'){
   if(active.lastPhase==='playing'&&active.lastTick)active.elapsed+=Math.max(0,(now-active.lastTick)/1000);
   const seconds=session.native?active.elapsed:$('audio').currentTime;
   const pose=articulation(signal,seconds,active.jaw);jaw=pose.jaw;rounded=pose.rounded;
  }
  active.lastTick=now;active.lastPhase=phase;active.jaw=jaw;publish(host,phase,jaw>.07,caption,jaw,rounded);
 },40);
})();
