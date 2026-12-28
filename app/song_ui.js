'use strict';
(()=>{
 const d=$('songDialog'),out=$('songStatus'),player=$('songPlayer'),rows=$('songLibrary');let statusTimer=null,songs=[],now=null,renderBusy=false;
 const genres={
 'Cinematic epic':'Epic cinematic trailer music, thunderous orchestral drums, huge strings, brass, rising tension, massive melodic climax, polished wide stereo',
 'Epic rock anthem':'Arena rock anthem, punchy drums, distorted guitars, powerful emotive lead vocals, big singalong chorus, dramatic bridge',
 'Festival EDM':'High-energy festival EDM, euphoric build, powerful melodic synth drop, deep bass, dance drums, huge stereo mix',
 'Hip-hop / trap':'Modern hip-hop, heavy 808 bass, crisp drums, rhythmic verses, memorable hook, atmospheric synths',
 'Powerful pop':'Uplifting pop anthem, powerful melody, layered backing vocals, driving drums, radio-ready chorus',
 'Country rock':'Country rock, energetic live drums, warm guitars, expressive lead singing, catchy chorus',
 'Metal':'Heavy metal, tight double-kick drums, aggressive guitar riffs, dramatic melodic vocals and a massive chorus',
 'Lo-fi':'Warm lo-fi instrumental, mellow chords, relaxed groove, soft bass and textured drums',
 'Custom':''
 };
 const say=s=>out.textContent=s;
 const el=(tag,text,cls)=>{const x=document.createElement(tag);if(text)x.textContent=text;if(cls)x.className=cls;return x};
 for(const name of Object.keys(genres))$('songPreset').append(new Option(name,name));
 $('songPreset').onchange=()=>{const preset=genres[$('songPreset').value];if(preset)$('songStyle').value=preset};
 $('songPreset').value='Cinematic epic';$('songStyle').value=genres['Cinematic epic'];
 function lengthHint(){const sec=Number($('songDuration').value);$('songLengthHint').textContent=Number.isInteger(sec)&&sec>=10&&sec<=180?'Target: '+Math.floor(sec/60)+':'+String(sec%60).padStart(2,'0')+($('songHardware').value==='cpu'?' • CPU generation can be very slow.':' • Longer tracks take more time.'):'Enter 10–180 seconds.'}
 $('songDuration').addEventListener('input',lengthHint);
 function opts(){let seed=$('songSeed').value.trim();return {title:$('songTitle').value.trim(),style:$('songStyle').value.trim(),idea:$('songIdea').value.trim(),lyrics:$('songLyrics').value.trim(),voice:$('songVoice').value,mode:$('songHardware').value,quality:$('songQuality').value,keep_warm:Number($('songKeepWarm').value),duration:Number($('songDuration').value),bpm:Number($('songBpm').value),steps:Number($('songSteps').value),key:$('songKey').value,language:$('songLanguage').value,seed:seed===''?null:Number(seed),format:$('songFormat').value}}
 function state(r){
  const active=['installing','generating'].includes(r.state);
  if((r.command_id||r.job_id)&&(r.command_id||r.job_id)!==lastCommand&&r.request){fillRequest(r.request);lastCommand=r.command_id||r.job_id;filledRequest=r.request}
  else if((r.command_id||r.job_id)&&(r.command_id||r.job_id)===lastCommand&&filledRequest&&r.request?.lyrics&&!filledRequest.lyrics&&!$('songLyrics').value){$('songLyrics').value=r.request.lyrics;filledRequest=r.request}
  $('songInstall').disabled=active||r.installed||!r.hardware?.supported;
  $('songGenerate').disabled=active||!r.installed;
  $('songCancel').disabled=!active&&r.state!=='not_installed';$('songRetry').disabled=active||!r.installed||!r.request||!['error','cancelled','interrupted','blocked','ready'].includes(r.state);
  $('songEngine').textContent=r.engine+' • '+(r.installed?'installed':'not installed')+' • '+(r.hardware?.gpu||'unknown hardware')+(r.hardware?.vram_gb?' • '+r.hardware.vram_gb+' GB VRAM':'')+(r.hardware?.supported?'':' • unsupported architecture');
  say(r.message||r.state);
  const request=r.request, labels={idle:'READY FOR REQUEST',not_installed:'WAITING FOR ENGINE INSTALL',installing:'INSTALLING',generating:'GENERATING',done:'COMPLETED',error:'FAILED',cancelled:'CANCELLED',blocked:'NOT STARTED',interrupted:'INTERRUPTED',ready:'ENGINE READY'};
  $('songJobState').textContent=labels[r.state]||r.state.toUpperCase();
  $('songJobTitle').textContent=request?.title||'No song requested yet';
  $('songJobDetails').textContent=request?request.voice+' • '+request.duration+' seconds • '+request.bpm+' BPM • '+request.format.toUpperCase()+(r.state==='done'?' • Saved in the library below':r.state==='generating'?' • Audio not saved yet':''):(!r.installed?'Install engine before creating a song.':'Ask Freddy to create a song or fill in the form.');
  $('songJobStyle').textContent=request?.style||'';
  $('songJobLyrics').textContent=request?.lyrics||'Lyrics are shown when they are prepared.';
  $('songBadge').textContent=active?' • '+(r.state==='installing'?'INSTALLING':'GENERATING'):r.state==='not_installed'?' • QUEUED':r.state==='error'?' • ERROR':r.state==='done'?' • READY':'';
  if(r.blocked_message)say(r.blocked_message+' Current job: '+(request?.title||'running'));
  $('songWarmState').textContent=r.warm?'Engine warm: '+r.warm_remaining+'s remaining. New songs skip model loading.':'Engine not warm (loads only when required).';
  $('songRelease').disabled=active||!r.warm;
  const t=r.timings;$('songTimings').textContent=t?'Lyrics '+(t.lyrics_seconds??'—')+'s • model load '+(t.engine_load_seconds??'—')+'s'+(t.reused_engine?' (reused)':'')+' • music '+(t.generation_seconds??'—')+'s • total '+(t.total_seconds??'—')+'s':'Timing shown after generation.';
  if(r.state==='done'&&!songs.some(s=>s.id===r.id))load();
  if(active){$('songPulse').hidden=false}else $('songPulse').hidden=true;
  if(d.open)statusTimer=setTimeout(poll,2400);
 }
 async function poll(){clearTimeout(statusTimer);try{state(await api('song/status'))}catch(e){say(e.message);if(d.open)statusTimer=setTimeout(poll,4000)}}
 function fillRequest(b){if(!b)return;const map={songTitle:'title',songStyle:'style',songIdea:'idea',songLyrics:'lyrics',songVoice:'voice',songHardware:'mode',songQuality:'quality',songKeepWarm:'keep_warm',songDuration:'duration',songBpm:'bpm',songSteps:'steps',songKey:'key',songLanguage:'language',songSeed:'seed',songFormat:'format'};$('songPreset').value='Custom';for(const [id,k] of Object.entries(map)){const node=$(id);if(b[k]===undefined)continue;const value=b[k]===null?'':String(b[k]);if(node.tagName==='SELECT'&&![...node.options].some(o=>o.value===value))node.append(new Option(value+(id==='songDuration'?' seconds':''),value));node.value=value}$('songVoice').onchange();lengthHint();}
 let lastCommand=null,filledRequest=null,sidebarCommand=null,sidebarInitialized=false;
 window.openSongCommand=r=>{sidebarCommand=r?.command_id||sidebarCommand;if(r?.request){fillRequest(r.request);lastCommand=r.command_id||r.job_id||null;sidebarCommand=r.command_id||null;filledRequest=r.request}if(!d.open)d.showModal();if(r?.state==='not_installed')say('Song prepared. Approve Install free music engine; Freddy will then generate it automatically.');else if(r?.state==='blocked')say('Review the prepared settings and retry when the engine is available.');poll();load()};
 $('songOpen').onclick=()=>{if(!d.open)d.showModal();poll();load()};
 $('songRefresh').onclick=()=>{poll();load()};
 $('songRetry').onclick=async()=>{try{state(await api('song/retry'))}catch(e){say(e.message)}};
 async function watchSong(){if(document.hidden||d.open)return;try{const r=await api('song/status');const id=r.command_id||null;const active=['not_installed','installing','generating'].includes(r.state);$('songBadge').textContent=active?' • '+(r.state==='not_installed'?'QUEUED':r.state.toUpperCase()):r.state==='done'?' • READY':r.state==='error'?' • ERROR':'';
  if(sidebarInitialized&&id&&id!==sidebarCommand&&active&&!document.querySelector('dialog[open]')){sidebarCommand=id;window.openSongCommand(r)}
  else if(!sidebarInitialized){sidebarInitialized=true;sidebarCommand=id}
 }catch{}}
 setInterval(watchSong,3500);document.addEventListener('visibilitychange',()=>{if(!document.hidden)watchSong()});
 // First call initializes the marker; opening the panel always fetches current state.
 watchSong();
 d.addEventListener('close',()=>{clearTimeout(statusTimer);player.pause();releaseAudio()});
 $('songInstall').onclick=async()=>{if(!await confirmEngine())return;try{state(await api('song/install',{confirm:true}))}catch(e){say(e.message)}};
 function confirmEngine(){const q=$('songInstallConfirm');return new Promise(resolve=>{let accepted=false;$('songInstallYes').onclick=()=>{accepted=true;q.close()};$('songInstallNo').onclick=()=>q.close();q.addEventListener('close',()=>resolve(accepted),{once:true});q.showModal()})}
 $('songGenerate').onclick=async()=>{try{const b=opts();if(!b.style){say('Describe the musical style.');return}if(!Number.isInteger(b.duration)||b.duration<10||b.duration>180){say('Enter a song length from 10 to 180 seconds.');return}state(await api('song/generate',b))}catch(e){say(e.message)}};
 $('songRelease').onclick=async()=>{try{state(await api('song/release'))}catch(e){say(e.message)}};
 $('songQuality').onchange=()=>{$('songSteps').value=$('songQuality').value==='detailed'?'12':'8'};
 $('songCancel').onclick=async()=>{try{state(await api('song/cancel'))}catch(e){say(e.message)}};
 $('songVoice').onchange=()=>{$('songLyrics').disabled=$('songVoice').value==='instrumental';$('songIdea').disabled=$('songVoice').value==='instrumental'};
 $('songHardware').onchange=()=>{if($('songHardware').value==='cpu'){$('songKeepWarm').value='0'}lengthHint()};
 function pauseWake(){if(desktopMode)window.pywebview?.api?.set_busy(true).catch(()=>{});else if(window.wakeActive?.())window.stopWake?.('Hands-free paused during music playback.')}
 function releaseAudio(){if(desktopMode&&!busy)window.pywebview?.api?.set_busy(false).catch(()=>{})}
 function play(t){if(!t)return;now=t;player.src='/music/'+t.id+'.'+t.format;player.hidden=false;$('songNow').textContent=t.title;player.play().catch(e=>say('Playback unavailable: '+e.message));say('Playing '+t.title)}
 player.addEventListener('play',pauseWake);player.addEventListener('pause',releaseAudio);
 player.addEventListener('ended',()=>{const mode=$('songPlayback').value;if(mode==='playlist'&&songs.length){const i=songs.findIndex(t=>t.id===now?.id);play(songs[(i+1)%songs.length])}else releaseAudio()});
 $('songPlayback').onchange=()=>{player.loop=$('songPlayback').value==='loop'};
 $('songVolume').oninput=()=>{player.volume=Number($('songVolume').value)/100};
 $('songPlayAll').onclick=()=>{if(songs.length){$('songPlayback').value='playlist';player.loop=false;play(songs[0])}};
 $('songPause').onclick=()=>player.pause();
 function downloadLink(t){
  const ext=t.format;if(!/^[a-f0-9]{32}$/.test(t.id)||!['mp3','wav'].includes(ext))throw Error('Invalid saved song.');
  const url='/music/'+t.id+'.'+ext,name=(String(t.title||'Freddy song').replace(/[^A-Za-z0-9 _-]/g,'').trim().slice(0,80)||'Freddy song')+'.'+ext;
  const a=el('a','Download '+ext.toUpperCase(),'download');a.href=url+'?download=1';a.setAttribute('role','button');
  // A real link with a server attachment response preserves the original click;
  // mobile WebView downloads can fail with a synthetic click or blob URL.
  a.onclick=async(e)=>{
   if(!window.pywebview?.api?.save_video){say('Download requested. Choose a destination in your browser or phone save dialog.');return;}
   e.preventDefault();say('Preparing '+name+'…');
   try{
    const ok=await window.pywebview.api.save_video(url,name);
    say(ok?'Saved '+name:'Save cancelled.');
   }catch(error){
    say('Native save failed: '+(error?.message||String(error))+'. Use the Browser download link beside this button.');
   }
  };
  const fallback=el('a','Browser download','download');fallback.href=url+'?download=1';fallback.setAttribute('role','button');fallback.hidden=!window.pywebview;
  fallback.onclick=()=>say('Browser transfer requested. If your desktop save is unavailable, open this Freddy session in a regular browser.');
  return [a,fallback];
 }
 async function load(){if(renderBusy)return;renderBusy=true;try{const r=await api('music/library');songs=r.tracks.filter(t=>t.kind==='song'&&['mp3','wav'].includes(t.format));rows.replaceChildren();
  if(!songs.length){rows.textContent='No generated songs. Your original music will appear here.';return}
  for(const t of songs){const card=el('article',null,'music-track'),actions=el('div',null,'actions');card.append(el('strong',t.title),el('p',t.engine+' • '+t.voice+' • '+t.bpm+' BPM • '+(t.actual_duration??t.duration)+'s '+(t.actual_duration?'':'requested')+' • '+t.format.toUpperCase(),'fine'),el('p',t.style,'fine'));
   function button(label,fn){const b=el('button',label);b.type='button';b.onclick=fn;actions.append(b);return b}
   button('▶ Play',()=>play(t));actions.append(...downloadLink(t));button('Create variation',()=>{for(const [id,v] of [['songTitle',t.title+' (variation)'],['songStyle',t.style],['songLyrics',t.lyrics==='[Instrumental]'?'':t.lyrics],['songVoice',t.voice],['songIdea',t.idea],['songBpm',t.bpm],['songDuration',t.duration],['songKey',t.key],['songFormat',t.format],['songLanguage',t.language],['songQuality',t.quality||'fast'],['songKeepWarm',t.keep_warm??300]])$(id).value=v??'';$('songSeed').value='';$('songVoice').onchange();lengthHint();say('Settings loaded; choose Generate for a new variation.')});
   button('View lyrics',()=>{$('songLyrics').value=t.lyrics||'';say('Lyrics loaded for '+t.title)});
   button('Delete',async()=>{if(!await confirmServerDelete(t.title,'song'))return;try{if(now?.id===t.id){player.pause();player.removeAttribute('src');player.load();now=null;$('songNow').textContent='No song selected'}await api('music/delete',{id:t.id,confirm:true});load();say('Deleted from your server.')}catch(e){say(e.message)}}).className='danger';
   card.append(actions);rows.append(card);
  }
 }catch(e){say(e.message)}finally{renderBusy=false}}
})();
