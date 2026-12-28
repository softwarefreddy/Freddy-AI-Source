'use strict';
(()=>{
 const d=$('tikfinityDialog'),s=$('tikfinityStatus'),logs=$('tikfinityLogs'),toggle=$('tikfinityAutoSpeak'),ai=$('tikfinityAI'),voice=$('tikfinityVoice'),note=$('tikfinitySpeechStatus');
 let auto=false,epoch=0,polling=false,session=null,seen=new Set(),queue=[],speaking=null,lastSpeak=0;
 const remember=r=>{seen=new Set(r.logs.map(x=>x.id));session=r.session;queue=[]};
 function stopSpeech(){if(speaking&&typeof speechSession!=='undefined'&&speechSession===speaking)$('speechStop').click();speaking=null;}
 function off(){epoch++;auto=false;toggle.checked=false;queue=[];stopSpeech();note.textContent='Auto Speak off.';}
 async function disable(){off();try{const r=await api('tikfinity/status');if(!r.outbound)await api('tikfinity/configure',{confirm:true,ai:false})}catch(e){note.textContent=e.message}}
 async function populate(){window.refreshCohostVoices?.();try{const cfg=await api('tikfinity/status'),models=await api('models'),sel=$('tikfinityReplyModel');$('tikfinityPublicNote').value=cfg.public_note||'';$('tikfinityReplyStyle').value=cfg.reply_style||'balanced';$('tikfinityPersonalitySaved').textContent=cfg.profile_saved?'Saved on this server. Restores after restart.':'Powerful default personality is loaded.';sel.replaceChildren(new Option('Automatic • smart local model',''));for(const m of models.models||[]){if(typeof m==='string'&&!m.toLowerCase().includes('cloud'))sel.append(new Option(m,m))}sel.value=cfg.reply_model||'';}catch{}try{const r=await api('state'),old=voice.value;voice.replaceChildren(new Option('Current Freddy voice',''));for(const [k,v] of Object.entries(r.voices||{}))voice.append(new Option(v,k));if([...voice.options].some(o=>o.value===old))voice.value=old}catch{}}
 function draw(r){s.textContent=r.state;$('multiStatus').textContent=r.multi_state||'Off';$('multiCounts').textContent=Object.entries(r.platform_counts||{}).map(([p,c])=>p+': '+c).join(' • ')||'No messages yet';$('multiManualStatus').textContent=r.manual_active?'Manual / Page input enabled':'Manual mode off';$('tikfinityJoinStatus').textContent=(r.join_count||0)+' welcomes received'+(r.last_join_name?' • Last: '+r.last_join_name:'')+(r.missing_join_count?' • '+r.missing_join_count+' skipped: no real name supplied by bridge':'');$('tikfinityJoinBridge').textContent=r.entry_state||'Off';$('tikfinityAIModelStatus').textContent=(r.ai?'Local AI on':'Local AI off')+(r.last_ai_model?' • '+r.last_ai_model:'')+(r.last_ai_error?' • '+r.last_ai_error:'');$('tikfinityTextStatus').textContent=r.out_state||'Off';$('tikfinityAutoSong').checked=!!r.auto_song;$('tikfinityIndicator').textContent=r.state.startsWith('Connected')?' • Connected':r.running?' • Connecting':'';if(!d.open)return;logs.replaceChildren();for(const row of r.logs){const card=document.createElement('article'),h=document.createElement('strong'),p=document.createElement('p'),q=document.createElement('p');h.textContent=(row.platform||'tiktok').toUpperCase()+' • '+row.user+(row.kind==='join'?' • welcome':'')+(row.avatar?' • '+row.avatar:'');p.textContent=row.text;q.textContent=row.pending?'Question queued for local AI…':'Suggested reply: '+row.reply+(row.reply_state?' • '+row.reply_state:'');const cp=document.createElement('button'),v=document.createElement('button');cp.type=v.type='button';cp.disabled=v.disabled=!!row.pending;cp.textContent='Copy reply';v.textContent='Speak reply here';cp.onclick=()=>copyText(row.reply);v.onclick=()=>window.speakCohostRow(row,voice.value).catch(e=>s.textContent=e.message);card.append(h,p,q,cp,v);if(row.kind==='song_request'&&row.topic&&!row.song_started){const b=document.createElement('button');b.type='button';b.textContent='Prepare in Song Studio';b.onclick=()=>{d.close();window.openSongCommand({request:{title:'Viewer song request',idea:row.topic,style:'Original song, no imitation of existing music',lyrics:'',voice:'vocal',duration:30,quality:'fast',keep_warm:0,format:'mp3',mode:'auto',language:'en',key:'C Major',bpm:112,steps:8,seed:null}})};card.append(b)}if(row.posted){const post=document.createElement('p');post.textContent=row.posted;card.append(post)}logs.append(card)}}
 async function tick(){
  if(polling||(!auto&&!d.open))return;polling=true;const version=epoch;
  try{
   const r=await api('tikfinity/status');draw(r);if(!auto||version!==epoch)return;
   if(!r.running){off();note.textContent='Auto Speak stopped: all chat sources disconnected.';return}
   if(session!==r.session){off();note.textContent='New connection. Enable Auto Speak again.';return}
   const now=r.now||Date.now()/1000;
   // Don't replay history or old messages on reopening or after a long delay.
   for(const row of [...r.logs].reverse()){
    if(row.pending||seen.has(row.id))continue;
    seen.add(row.id);
    if(row.speakable!==false&&now-row.created<=300)queue.push(row);
   }
   if(seen.size>2000)seen=new Set(r.logs.filter(x=>!x.pending).map(x=>x.id));
   queue=queue.filter(x=>now-x.created<=300);
   queue.sort((a,b)=>Number(!a.question)-Number(!b.question)||a.created-b.created);
   if(queue.length>150)queue=queue.slice(0,150);
   if(!speaking)note.textContent='Auto Speak: '+queue.length+' ready, '+(r.ai_waiting||0)+' AI questions queued'+(r.ai_processing?' • preparing answer':'')+(r.queue_overflow?' • '+r.queue_overflow+' queue overflow':'');
   // Always prioritise questions/chat over welcome messages, never overlap.
   if(speaking||busy||speechSession||!queue.length||Date.now()-lastSpeak<2000)return;
   const i=queue.findIndex(x=>x.question),j=i>=0?i:queue.findIndex(x=>x.kind==='chat'),row=queue.splice(j<0?0:j,1)[0];
   lastSpeak=Date.now();note.textContent='Speaking '+(row.kind==='join'?'welcome':'reply')+' automatically…';
   const promise=window.speakCohostRow(row,voice.value);
   const own=speechSession;speaking=own;
   promise.catch(e=>{note.textContent=e.message}).finally(()=>{if(speaking===own)speaking=null;if(auto&&version===epoch)note.textContent='Auto Speak enabled. Waiting for more events.'});
  }catch(e){if(auto)note.textContent='Connection check: '+e.message;else s.textContent=e.message}
  finally{polling=false}
 }
 setInterval(tick,700);
 $('tikfinityOpen').onclick=()=>{d.showModal();populate();tick()};
 toggle.onchange=async()=>{
  if(!toggle.checked){await disable();return}
  const version=++epoch;try{
   const r=await api('tikfinity/status');if(version!==epoch)return;
   if(!r.running){off();note.textContent='Connect a chat source or enable manual input first.';return}
   if(!confirm('Speak new viewer welcomes and chat replies through this device? They may be audible on your livestream.')){off();return}
   if(ai.checked&&!confirm('Use only the local AI model to answer public viewer questions? No private chats, files or tools are included.'))ai.checked=false;
   remember(r);await api('tikfinity/configure',{confirm:true,ai:ai.checked});if(epoch!==version)return;
   auto=true;note.textContent='Auto Speak enabled. Leave Freddy open on this streaming PC.';tick();
  }catch(e){off();note.textContent=e.message}
 };
 ai.onchange=async()=>{if(!auto)return;if(ai.checked&&!confirm('Enable local AI answers to public viewer questions?')){ai.checked=false;return}try{await api('tikfinity/configure',{confirm:true,ai:ai.checked})}catch(e){note.textContent=e.message}};
 $('multiConnect').onclick=async()=>{
  const sources=[['Twitch','multiTwitch'],['YouTube','multiYouTube'],['Kick','multiKick']].filter(([_,id])=>$(id).checked).map(([name])=>name);
  if(!sources.length||!confirm('Receive chat events from your own selected Streamer.bot broadcaster accounts? No automated text posts.'))return;
  const password=$('multiPassword').value;const port=Number($('multiPort').value);$('multiPassword').value='';
  try{draw(await api('tikfinity/multi_start',{sources,port,password,ai:ai.checked,confirm:true}));tick()}catch(e){$('multiStatus').textContent=e.message}
 };
 $('multiStop').onclick=async()=>{try{draw(await api('tikfinity/multi_stop'));tick()}catch(e){$('multiStatus').textContent=e.message}};
 $('multiManualStart').onclick=async()=>{if(!confirm('Enable manual input of public viewer comments?'))return;try{draw(await api('tikfinity/local_start',{ai:ai.checked,confirm:true}));tick()}catch(e){$('multiManualStatus').textContent=e.message}};
 $('multiManualSend').onclick=async()=>{try{draw(await api('tikfinity/manual_event',{platform:$('multiManualPlatform').value,name:$('multiManualName').value,text:$('multiManualText').value,confirm:true}));$('multiManualText').value='';tick()}catch(e){$('multiManualStatus').textContent=e.message}};
 $('multiFacebookOpen').onclick=()=>{d.close();$('facebookOpen').click()};
 $('tikfinityConnect').onclick=async()=>{if(!confirm('Connect to your TikFinity Event API? Freddy receives viewer events. If local AI is checked, it will compose private public-safe suggestions. Text posting requires separate opt-in.'))return;try{draw(await api('tikfinity/start',{host:$('tikfinityHost').value.trim(),port:Number($('tikfinityPort').value),ai:ai.checked,confirm:true}));tick()}catch(e){s.textContent=e.message}};
 $('tikfinityStop').onclick=async()=>{off();try{draw(await api('tikfinity/stop'))}catch(e){s.textContent=e.message}};
 $('tikfinitySavePersonality').onclick=async()=>{if(!confirm('Use this public context and selected local model for viewer replies?'))return;try{draw(await api('tikfinity/personality',{note:$('tikfinityPublicNote').value,model:$('tikfinityReplyModel').value,style:$('tikfinityReplyStyle').value,confirm:true}));note.textContent='Public co-host settings saved permanently.';$('tikfinityPersonalitySaved').textContent='Saved on this server. Restores after restart.'}catch(e){note.textContent=e.message}};
 $('tikfinityTestReply').onclick=async()=>{const b=$('tikfinityTestReply'),p=$('tikfinityTestResult');b.disabled=true;p.textContent='Testing selected saved local model…';try{const r=await api('tikfinity/preview_reply',{text:$('tikfinityTestQuestion').value,name:$('tikfinityTestReplyName').value});p.textContent=r.reply+(r.model?' • '+r.model:'')+(r.reply_state?' • '+r.reply_state:'')}catch(e){p.textContent=e.message}finally{b.disabled=false}};
 $('tikfinityTextStart').onclick=async()=>{if(!confirm('Enable rate-limited public AI text replies on your own TikTok LIVE through the dedicated Streamer.bot action?'))return;const pw=$('tikfinityBotPassword').value;$('tikfinityBotPassword').value='';try{draw(await api('tikfinity/outbound_start',{owner:$('tikfinityOwner').value.trim().replace(/^@/,''),port:Number($('tikfinityBotPort').value),password:pw,ai:ai.checked,confirm:true}))}catch(e){s.textContent=e.message}};
 $('tikfinityAutoSong').onchange=async()=>{const enabled=$('tikfinityAutoSong').checked;if(enabled&&!confirm('Allow short original songs on safe generic viewer topics? One per five minutes, three per connection, existing installed engine only. Nothing plays automatically.')){$('tikfinityAutoSong').checked=false;return}try{draw(await api('tikfinity/song_mode',{enabled,confirm:true}))}catch(e){s.textContent=e.message;$('tikfinityAutoSong').checked=false}};
 $('tikfinityTextStop').onclick=async()=>{try{draw(await api('tikfinity/outbound_stop'))}catch(e){s.textContent=e.message}};
 $('tikfinityJoinTest').onclick=async()=>{try{const result=await api('tikfinity/preview_join',{name:$('tikfinityTestName').value});note.textContent=result.reply;await window.speakCohostRow({reply:result.reply,avatar:window.selectedCohost?.()},voice.value)}catch(e){note.textContent=e.message}};
 $('tikfinityJoinConnect').onclick=async()=>{if(!confirm('Connect the private read-only User Joined action from your own livestream?'))return;const password=$('tikfinityJoinPassword').value;$('tikfinityJoinPassword').value='';try{draw(await api('tikfinity/entry_start',{port:Number($('tikfinityJoinPort').value),password,confirm:true}))}catch(e){note.textContent=e.message}};
 $('tikfinityJoinStop').onclick=async()=>{try{draw(await api('tikfinity/entry_stop'))}catch(e){note.textContent=e.message}};
 const previousStop=window.stopCohost;
 window.stopCohost=async()=>{off();if(previousStop)await previousStop();else await api('cohost/stop');tick()};
})();

;(()=>{
 const box=document.createElement('details');
 box.innerHTML=`<summary>♫ Music Requests • TikTok LIVE</summary>
 <div class="seo-card"><strong id="djState">OFF • Approve music for this session</strong>
 <p class="fine">Only select music you have permission to broadcast. Use one player window. Selections reset on reload. Search YouTube or Spotify for discovery only; approved local files are the only automatic playback source.</p>
 <div class="actions"><button type="button" id="djStudio">Browse Song Studio</button>
 <label>Add approved MP3 / WAV files<input type="file" id="djFiles" multiple accept=".mp3,.wav"></label></div>
 <details><summary>UGREEN / NAS music library (read only)</summary><p class="fine">Mount your dedicated Music share on the computer running Freddy. Enter its mounted folder; Windows supports drive paths and SMB UNC paths. Linux uses a mounted path such as /mnt/music. Freddy never mounts the share or stores NAS credentials.</p>
 <label>Music folder on Freddy host<input id="djNasPath" maxlength="1024" placeholder="/mnt/music or mapped Windows drive"></label><div class="actions"><button type="button" id="djNasConnect">Link authorized NAS folder</button><button type="button" id="djNasRefresh">Refresh NAS library</button><button type="button" id="djNasDisconnect">Disconnect NAS</button></div>
 <p id="djNasStatus" role="status" class="fine">Loading saved NAS folder…</p><label><input type="checkbox" id="djNasApprove"> Auto-approve this authorized NAS library for this session</label>
 <label>Filter NAS tracks<input id="djNasFilter" placeholder="Song title or artist"></label><div class="actions"><button type="button" id="djNasPrev">Previous</button><button type="button" id="djNasNext">Next</button></div><div id="djNasList"></div></details><div id="djChoices"></div><label><input type="checkbox" id="djAutoApprove"> Auto-approve saved Song Studio tracks for this stream</label><p class="fine">Enable only if all current and newly saved Song Studio songs are yours to broadcast. Viewer requests that match approved tracks queue automatically; online discovery results are never playable tracks.</p><p id="djAutoApprovalStatus" role="status" class="fine">Auto-approval off.</p><p id="djCount"></p>
 <label>Find a song or artist<input id="djSearch" maxlength="120" placeholder="Song title and artist"></label>
 <div class="actions"><button type="button" id="djYouTube">Search YouTube</button><button type="button" id="djSpotify">Search Spotify</button><button type="button" id="djAmazon">Amazon Music search</button></div>
 <label><input type="checkbox" id="djAutoLookup"> Automatically look up unmatched requests on YouTube (titles and links only)</label><p class="fine">Uses your existing optional YouTube Data API key in Music preferences. Maximum ten lookups per enabled session. Without a key, the search links still work. Amazon Music opens its Canadian search page. No remote music is downloaded or played automatically.</p><p id="djLookupStatus" role="status" class="fine">Automatic lookup off.</p>
 <ul id="djUnmatched"></ul>
 <div class="actions"><button type="button" id="djEnable">Enable requests</button><button type="button" id="djStop">Stop & clear</button>
 <button type="button" id="djNext">Skip</button><button type="button" id="djClear">Clear waiting</button></div>
 <label>Music level<input id="djVol" type="range" value="30" min="0" max="100"></label>
 <label><input type="checkbox" id="djVoice"> Speak updates with Freddy</label>
 <h3 id="djNow">Nothing playing</h3><audio id="djAudio" controls preload="metadata"></audio>
 <ol id="djQueue"></ol><p class="fine">Try !sr title or Freddy, play title • !playing • !queue • !myrequest • !cancel • !voteskip</p>
 <input id="djTry" placeholder="!sr song title" maxlength="125"><button type="button" id="djTest">Test request</button>
 <p role="status" id="djNote">Testing plays real audio, even with viewer requests off.</p>
 <details><summary>Approved tracks & genre tags</summary><div id="djList"></div></details></div>`;
 $('tikfinityDialog').querySelector('.library-head').after(box);
 const a=$('djAudio'),tracks=new Map(),cool=new Map(),votes=new Set(),unmatched=[],removedTracks=new Set();
 const norm=s=>s.normalize('NFKD').toLowerCase().replace(/\p{M}/gu,'').replace(/[^\p{L}\p{N}]+/gu,' ').trim();
 let q=[],current=null,live=false,session,seen=new Set(),pending=false,lastVoice=0,serial=0,lookupCount=0,lookupPending=false,lastLookup=0,lookupEpoch=0,approvalEpoch=0,approvalPending=false,nasTracks=[],nasEpoch=0,nasPending=false,nasFolder='',nasCount=0,nasTotal=0,nasOffset=0,nasQuery='',nasTimer=null,nasScanning=false;
 async function searchService(service){const query=$('djSearch').value.trim().slice(0,120);if(!query)return note('Enter a title or artist.');
   if(service==='amazon'){if(window.pywebview?.api?.open_web_search){try{await window.pywebview.api.open_web_search('amazon',query)}catch(e){note('Amazon Music could not open.');return}}else window.open('https://music.amazon.ca/search','_blank','noopener,noreferrer');try{await navigator.clipboard.writeText(query);note('Search text copied. Paste it into Amazon Music search.')}catch{note('Search for '+query+' in Amazon Music.')}return}
   const url=service==='youtube'?'https://www.youtube.com/results?search_query='+encodeURIComponent(query):'https://open.spotify.com/search/'+encodeURIComponent(query);if(window.pywebview?.api?.open_web_search){try{if(await window.pywebview.api.open_web_search(service,query)){note('Search opened in your browser.');return}}catch(e){note('Search could not open. Copy the query to your browser.');return}}window.open(url,'_blank','noopener,noreferrer')}
 $('djYouTube').onclick=()=>searchService('youtube');$('djSpotify').onclick=()=>searchService('spotify');$('djAmazon').onclick=()=>searchService('amazon');
 $('djAutoLookup').onchange=()=>{lookupEpoch++;if($('djAutoLookup').checked&&!confirm('Allow public song titles only to be sent to YouTube Data API for search metadata? No media is fetched or played.'))$('djAutoLookup').checked=false;$('djLookupStatus').textContent=$('djAutoLookup').checked?'Automatic title lookup enabled.':'Automatic lookup off.';};
 function renderUnmatched(){
   $('djUnmatched').replaceChildren(...unmatched.map(t=>{const li=document.createElement('li'),b=document.createElement('button');b.type='button';b.textContent='Review search';b.onclick=()=>{$('djSearch').value=t.query};li.append(document.createTextNode(t.query+' '),b);
     if(t.status){const p=document.createElement('p');p.textContent=t.status;li.append(p)}
     for(const item of t.results||[]){const p=document.createElement('p'),copy=document.createElement('button');p.textContent=item.title+' — '+item.channel;copy.type='button';copy.textContent='Copy result link';copy.onclick=()=>copyText(item.url);p.append(copy);li.append(p)}return li}));
 }
 async function lookupUnmatched(t){
   if(!$('djAutoLookup').checked||lookupPending||lookupCount>=10||Date.now()-lastLookup<8000)return;
   lookupPending=true;lastLookup=Date.now();lookupCount++;const token=lookupEpoch;t.status='Looking up title metadata…';renderUnmatched();
   try{const config=await api('youtube/state');if(token!==lookupEpoch)return;if(!config.configured){t.status='No YouTube key configured; use the search buttons.';return}
     const r=await api('youtube/lookup',{query:t.query});if(token!==lookupEpoch)return;
     const list=r.match?[r.match]:Array.isArray(r.candidates)?r.candidates:[];
     t.results=list.slice(0,5).filter(x=>x&&typeof x.title==='string'&&typeof x.channel==='string'&&typeof x.url==='string'&&/^https:\/\/www\.youtube\.com\/watch\?v=[A-Za-z0-9_-]{11}$/.test(x.url));
     t.status=t.results.length?(r.match?'Matching result found (metadata only).':'Select from possible matches.'):'No confident match; try a regular search.';
   }catch(e){if(token===lookupEpoch)t.status='Lookup unavailable; use the search buttons.'}finally{lookupPending=false;renderUnmatched();$('djLookupStatus').textContent=$('djAutoLookup').checked?lookupCount+' of 10 lookups used this session.':'Automatic lookup off.'}
 }
 function rememberUnmatched(query){query=String(query).trim().slice(0,120);if(!query)return;let t=unmatched.find(x=>norm(x.query)===norm(query));if(!t){t={query,status:'Ready for review.',results:[]};unmatched.unshift(t);if(unmatched.length>20)unmatched.pop();renderUnmatched();lookupUnmatched(t)}else renderUnmatched();}
 function note(t,voice=false){
   $('djNote').textContent=t;
   if(voice&&$('djVoice').checked&&!busy&&!speechSession&&Date.now()-lastVoice>6500){
     lastVoice=Date.now();
     window.speakCohostRow({reply:t},$('tikfinityVoice').value).catch(()=>{$('djNote').textContent='Check Freddy voice settings.'});
   }
 }
 function draw(){
   $('djState').textContent=live?'LIVE • Listening for TikTok requests':'OFF • Viewer requests disabled';
   $('djEnable').disabled=live||pending;
   $('djCount').textContent=tracks.size+' approved tracks';
   $('djNow').textContent=current?(a.paused?'Paused • ':'Now playing • ')+current.t.title+' / '+current.name:'Nothing playing';
   $('djQueue').replaceChildren(...q.map(x=>{const li=document.createElement('li');li.textContent=x.t.title+' / '+x.name;return li}));
 }
 function approve(t){
   if(tracks.has(t.src))return;
   if(tracks.size>=2200)return note('Up to 2,200 approved tracks per session.');
   tracks.set(t.src,t);
   const line=document.createElement('p'),tag=document.createElement('input'),remove=document.createElement('button');
   tag.placeholder='Genre e.g. country';tag.maxLength=35;tag.oninput=()=>t.tag=norm(tag.value);
   remove.type='button';remove.textContent='Remove';
   remove.onclick=()=>{removedTracks.add(t.src);removeApproved(t)};t.line=line;
   line.append(t.title+' ',tag,remove);$('djList').append(line);draw();
 }
 function nasSource(t){return '/nas-music/'+t.id+'.'+t.format}
 function validNas(t){return t&&t.kind==='nas'&&/^[a-f0-9]{32}$/.test(t.id)&&['mp3','wav','m4a','flac','ogg'].includes(t.format)&&typeof t.title==='string'}
 function nasTitle(t){return (t.artist?t.artist+' — ':'')+t.title}
 function renderNas(){const rows=nasTracks;$('djNasList').replaceChildren(...rows.map(t=>{const b=document.createElement('button');b.type='button';b.textContent=(tracks.has(nasSource(t))?'Approved • ':'Approve • ')+nasTitle(t);b.disabled=tracks.has(nasSource(t));b.onclick=()=>{if(!confirm('Approve this NAS track for your stream? Confirm broadcast permission.'))return;removedTracks.delete(nasSource(t));approve({title:nasTitle(t),artist:t.artist,src:nasSource(t),nas:true});renderNas()};return b}));const p=document.createElement('p');p.textContent=nasTotal?'Showing '+(nasOffset+1)+'–'+(nasOffset+rows.length)+' of '+nasTotal+' matching tracks.':'No matches yet.';$('djNasList').append(p);$('djNasPrev').disabled=nasOffset===0;$('djNasNext').disabled=nasOffset+rows.length>=nasTotal}
 function applyNas(r){
   const folder=r.folder||'';if(folder!==nasFolder){const revoked=[...tracks.values()].filter(t=>t.nas);q=q.filter(x=>!x.t.nas);if(current?.t.nas)next();for(const t of revoked)removeApproved(t);nasFolder=folder;$('djNasPath').value=folder;}
   nasTracks=(Array.isArray(r.tracks)?r.tracks:[]).filter(validNas);nasCount=Number(r.count||nasTracks.length);nasTotal=Number(r.total||nasTracks.length);nasOffset=Number(r.offset)||0;nasScanning=!!r.scanning;
   $('djNasStatus').textContent=(r.state||'Not connected')+' • '+nasCount.toLocaleString()+' indexed tracks'+(nasScanning?' • '+Number(r.scanned||0).toLocaleString()+' scanned this pass':'')+(r.truncated?' • catalogue limit reached':'')+($('djNasApprove').checked?' • auto-approve eligible NAS requests':'');renderNas();
 }
 async function nasAction(action,body={}){if(nasPending)return;nasPending=true;const stamp=nasEpoch;try{const r=await api('nas-music/'+action,body);if(stamp===nasEpoch)applyNas(r)}catch(e){$('djNasStatus').textContent=e.message}finally{nasPending=false;draw()}}
 $('djNasFilter').oninput=()=>{clearTimeout(nasTimer);nasTimer=setTimeout(()=>{nasQuery=$('djNasFilter').value.trim();nasOffset=0;nasAction('search',{query:nasQuery,offset:0,limit:50})},250)};
 $('djNasPrev').onclick=()=>nasAction('search',{query:nasQuery,offset:Math.max(0,nasOffset-50),limit:50});$('djNasNext').onclick=()=>nasAction('search',{query:nasQuery,offset:nasOffset+50,limit:50});
 $('djNasConnect').onclick=()=>{if(confirm('Authorize Freddy read-only access to this dedicated music folder? Select only audio you are authorized to use.')){nasEpoch++;$('djNasApprove').checked=false;nasQuery='';nasOffset=0;nasAction('configure',{folder:$('djNasPath').value.trim(),confirm:true})}};
 $('djNasRefresh').onclick=()=>nasAction('refresh');
 $('djNasDisconnect').onclick=()=>{if(confirm('Disconnect the NAS music folder? No files will be deleted.')){nasEpoch++;$('djNasApprove').checked=false;nasAction('disconnect',{confirm:true})}};
 $('djNasApprove').onchange=()=>{nasEpoch++;if($('djNasApprove').checked&&!confirm('Approve this NAS music library for automatic viewer requests during this stream? Enable only if you have permission to broadcast the tracks.'))$('djNasApprove').checked=false;nasAction('status',{query:nasQuery,offset:nasOffset,limit:50});};
 nasAction('status');setInterval(()=>{if(nasScanning)nasAction('status',{query:nasQuery,offset:nasOffset,limit:50})},2500);
 function removeApproved(t){tracks.delete(t.src);q=q.filter(x=>x.t!==t);if(current?.t===t)next();if(t.src.startsWith('blob:'))URL.revokeObjectURL(t.src);t.line?.remove();draw()}
 async function autoApprove(){
   if(approvalPending||!$('djAutoApprove').checked)return;
   approvalPending=true;const epoch=approvalEpoch;
   try{const r=await api('music/library');if(epoch!==approvalEpoch||!$('djAutoApprove').checked)return;
     const eligible=(Array.isArray(r.tracks)?r.tracks:[]).filter(t=>t.kind==='song'&&['mp3','wav'].includes(t.format)&&/^[a-f0-9]{32}$/.test(t.id)&&typeof t.title==='string');
     const ids=new Set(eligible.map(t=>'/music/'+t.id+'.'+t.format));
     for(const t of [...tracks.values()])if(t.autoApproved&&!ids.has(t.src))removeApproved(t);
     let count=0;for(const t of eligible){const src='/music/'+t.id+'.'+t.format;if(!removedTracks.has(src)&&!tracks.has(src)&&tracks.size<250){approve({title:t.title,src,autoApproved:true});count++}}
     $('djAutoApprovalStatus').textContent='Auto-approval on • '+[...tracks.values()].filter(t=>t.autoApproved).length+' Song Studio tracks approved'+(count?' • '+count+' newly added':'');
   }catch(e){if(epoch===approvalEpoch)$('djAutoApprovalStatus').textContent='Local library unavailable; will retry.'}finally{approvalPending=false;draw()}
 }
 $('djAutoApprove').onchange=()=>{approvalEpoch++;if($('djAutoApprove').checked&&!confirm('Approve all current and future saved Song Studio songs during this stream? Enable only if you have the right to broadcast every song in that library. You can remove tracks individually.'))$('djAutoApprove').checked=false;if($('djAutoApprove').checked){$('djAutoApprovalStatus').textContent='Checking your Song Studio library…';autoApprove()}else $('djAutoApprovalStatus').textContent='Auto-approval off; previously approved tracks remain until removed.';};
 setInterval(autoApprove,15000);
 $('djFiles').onchange=e=>{
   if(!confirm('Do you have permission to play these selected audio files on your stream?')){e.target.value='';return}
   for(const f of e.target.files)if(/\.(mp3|wav)$/i.test(f.name))approve({title:f.name.replace(/\.[^.]+$/,''),src:URL.createObjectURL(f)});
   e.target.value='';note('Choose a title under Approved tracks to test with !sr.');
 };
 $('djStudio').onclick=async()=>{
   try{
    const list=$('djChoices');list.replaceChildren();
    const r=await api('music/library');
    for(const t of r.tracks.filter(x=>['song','source','mashup','beat'].includes(x.kind)&&['wav','mp3'].includes(x.kind==='beat'?'wav':x.format)&&/^[a-f0-9]{32}$/.test(x.id))){
     const b=document.createElement('button');b.type='button';b.textContent='Approve • '+t.title;
     b.onclick=()=>{if(!confirm('Approve this local track for livestream playback? Confirm you have permission to broadcast it.'))return;const src='/music/'+t.id+'.'+(t.kind==='beat'?'wav':t.format);removedTracks.delete(src);approve({title:t.title,src});b.remove()};list.append(b);
    }
    if(!list.children.length)note('No saved Song Studio tracks found.');
   }catch(e){note(e.message)}
 };
 function level(){a.volume=Number($('djVol').value)/100*(typeof speechSession!=='undefined'&&speechSession?0.18:1)}
 setInterval(level,150);level();
 function next(){
   const id=++serial;current=null;votes.clear();a.pause();a.removeAttribute('src');a.load();
   current=q.shift()||null;draw();if(!current)return;
   a.src=current.t.src;
   a.play().catch(e=>{if(id===serial&&e.name==='NotAllowedError')note('Click Play on the audio controls to start playback.')});
 }
 a.onended=next;
 a.onerror=()=>{if(current&&a.hasAttribute('src')){note('Skipped an unreadable track.');next()}};
 a.onplaying=()=>{for(const id of ['deckAudio','musicPlayer','songPlayer','mashupPlayer'])if($(id)&&!$(id).paused)$(id).pause();draw();if(current&&!current.announced){current.announced=true;note('Playing '+current.t.title+(current.name?' for '+current.name:'')+'.',true)}};
 for(const id of ['deckAudio','musicPlayer','songPlayer','mashupPlayer'])$(id)?.addEventListener('play',()=>{if(!a.paused)a.pause()});
 a.onpause=draw;
 a.ontimeupdate=()=>{if(a.currentTime>=480)next()};
 async function request(row,test=false){
   const user=test?'#host':row.viewer_key,name=test?'Host test':row.user==='Viewer'?'':String(row.user||'').slice(0,60);
   const say=t=>note(t,true),i=q.findIndex(x=>x.user===user);
   switch(row.command){
    case '!queue':return say(q.length?q.length+' waiting. Next up, '+q[0].t.title+'.':'No songs waiting.');
    case '!playing':return say(current?(a.paused?'Paused, ':'Playing ')+current.t.title:'Nothing playing.');
    case '!myrequest':return say(current?.user===user?'Your track is on the player.':i<0?'No pending request.':'Your position is '+(i+1)+'.');
    case '!cancel':if(i<0)return note('No waiting track to cancel.');q.splice(i,1);draw();return say('Request cancelled.');
    case '!voteskip':if(!current||!user)return;votes.add(user);if(votes.size>=3){next();return}return note(votes.size+' of 3 skip votes.');
    case 'play':break;
    default:return;
   }
   if(!user)return note('No viewer ID available.');
   const query=norm(row.query.replace(/\s+please[.!?]*$/i,''));
   if(!query)return;
   const all=[...tracks.values()],used=t=>[current,...q].some(x=>x&&(x.t.src===t.src||norm(x.t.title)===norm(t.title)));if(q.length>=20||(!test&&i>=0))return note('Queue full or viewer already waiting.');if(!test&&Date.now()-(cool.get(user)||0)<300000)return note('One request per viewer every five minutes.');
   const genre=query.replace(/^some /,'').replace(/ music$/,'');
   let hits=all.filter(t=>norm(t.title)===query);
   if(!hits.length)hits=all.filter(t=>t.tag&&t.tag===genre&&!used(t)).slice(0,1);
   if(!hits.length&&query.length>=3)hits=all.filter(t=>norm(t.title).includes(query));
   if(!hits.length){const parts=query.split(' ').filter(x=>x!=='by');if(parts.length>1)hits=all.filter(t=>parts.every(x=>norm(t.title).split(' ').includes(x)))}
   if(!hits.length&&$('djNasApprove').checked&&nasFolder){
     const stamp=nasEpoch,sessionStamp=epoch;
     try{const r=await api('nas-music/resolve',{query:row.query.slice(0,180)});if(stamp!==nasEpoch||sessionStamp!==epoch||!$('djNasApprove').checked)return;
       let candidates=(r.tracks||[]).filter(validNas).map(t=>({title:nasTitle(t),artist:t.artist,src:nasSource(t),nas:true})).filter(t=>!used(t)&&!removedTracks.has(t.src));
       if(r.mode==='artist'){hits=candidates.slice(0,1)}else if(r.mode==='exact'&&candidates.length&&new Set(candidates.map(t=>norm(t.title))).size===1){hits=candidates.slice(0,1)}else hits=candidates;
       if(!hits.length&&nasScanning)return say('The NAS index is still building; try that request again shortly.');
     }catch(e){return note('NAS lookup unavailable. Refresh the library.')}
   }
   if(hits.length!==1){if(!hits.length)rememberUnmatched(row.query);return say(hits.length?'Several songs match. Please include the title and artist.':'That track is unavailable in this stream’s approved music.');}
   const t=hits[0];
   if(used(t))return note('Already on the player or in the queue.');
   if(q.length>=20||(!test&&i>=0))return note('Queue full or viewer already waiting.');
   if(!test&&Date.now()-(cool.get(user)||0)<300000)return note('One request per viewer every five minutes.');
   if(!test)cool.set(user,Date.now());
   q.push({t,user,name});
   if(!current)next();else{draw();say(t.title+' is number '+q.length+' in the queue.')}
 }
 function stop(msg){live=false;session=null;q=[];lookupEpoch++;approvalEpoch++;$('djAutoApprove').checked=false;$('djNasApprove').checked=false;nasEpoch++;$('djAutoApprovalStatus').textContent='Auto-approval off.';next();note(msg)}
 $('djStop').onclick=()=>stop('Music stopped and queue cleared.');
 $('djNext').onclick=next;$('djClear').onclick=()=>{q=[];draw()};
 $('djTest').onclick=()=>{
   const s=$('djTry').value.trim();
   request({command:/^!(playing|queue|cancel|myrequest|voteskip)$/i.test(s)?s.toLowerCase():'play',query:s.replace(/^(?:!sr\s+|freddy[, :]+play\s+)/i,'')},true);
 };
 let epoch=0;
 async function poll(start=false){
   if(pending||(!live&&!start))return;
   if(start&&!tracks.size&&!$('djAutoLookup').checked&&!$('djNasApprove').checked)return note('Approve a track or enable automatic title lookup for discovery-only mode.');
   pending=true;draw();const version=epoch;
   try{
     const r=await api('tikfinity/status');
     if(version!==epoch)return;
     if(!r.music_connected||(!start&&session!==r.session))return stop('Connect TikFinity, then enable requests again.');
     if(start){session=r.session;live=true;lookupCount=0;lookupEpoch++;note('Ready for new TikTok chat requests.')}
     else for(const row of [...r.logs].reverse()){
       if(row.kind==='jukebox'&&row.platform==='tiktok'&&!row.manual&&!seen.has(row.id)&&r.now-row.created<30)await request(row);
     }
     seen=new Set(r.logs.map(x=>x.id));
   }catch(e){if(version===epoch)stop('Connection error. Reconnect and enable requests again.')}
   finally{pending=false;draw()}
 }
 $('djStop').addEventListener('click',()=>epoch++);
 $('djEnable').onclick=()=>{if(confirm('Enable viewer requests and automatic playback of only your approved local tracks in this window?'))poll(true)};setInterval(()=>poll(),1200);setInterval(()=>{if(live&&$('djAutoLookup').checked){const t=unmatched.find(x=>x.status==='Ready for review.');if(t)lookupUnmatched(t)}},1000);draw();
})();
