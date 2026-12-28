'use strict';
(()=>{
 const deck=$('dashboardMediaDeck'),audio=$('deckAudio'),select=$('deckTrack'),search=$('deckSearch'),repeat=$('deckRepeat'),shuffle=$('deckShuffle'),duck=$('deckDuck'),download=$('deckDownload');
 const note=$('deckStatus'),now=$('deckNowPlaying'),play=$('deckPlay');let tracks=[],current=null,loading=false,initial=true,ducked=false,normalVolume=.75,adjusting=false;
 const read=(key,def='')=>{try{return localStorage.getItem('freddy-deck-'+key)??def}catch{return def}};
 const save=(key,value)=>{try{localStorage.setItem('freddy-deck-'+key,String(value))}catch{}};
 deck.open=read('open','yes')==='yes';deck.ontoggle=()=>save('open',deck.open?'yes':'no');
 let savedVolume=Number(read('volume','0.75'));if(Number.isFinite(savedVolume)&&savedVolume>=0&&savedVolume<=1)normalVolume=savedVolume;
 audio.volume=normalVolume;duck.checked=read('duck','no')==='yes';repeat.value=['off','all','one'].includes(read('repeat'))?read('repeat'):'off';shuffle.setAttribute('aria-pressed',read('shuffle','no')==='yes'?'true':'false');
 const fmt=t=>t.kind==='beat'?'wav':t.format;
 const valid=t=>t&&typeof t.id==='string'&&/^[a-f0-9]{32}$/.test(t.id)&&['song','beat','mashup','source','nas'].includes(t.kind)&&['wav','mp3','flac','m4a','ogg'].includes(fmt(t));
 const title=t=>String((t.artist?t.artist+' — ':'')+(t.title||'Untitled track')).slice(0,180);
 const localUrl=t=>(t.kind==='nas'?'/nas-music/':'/music/')+t.id+'.'+fmt(t);
 function shown(){const q=search.value.trim().toLowerCase();return tracks.filter(t=>!q||title(t).toLowerCase().includes(q)||String(t.artist||'').toLowerCase().includes(q)||t.kind.includes(q))}
 function buttons(){play.textContent=audio.paused?'▶ Play':'Ⅱ Pause';play.disabled=!current&&!tracks.length;$('deckPrev').disabled=$('deckNext').disabled=!tracks.length;download.hidden=!current||current.kind==='nas';}
 function updateOptions(){const list=shown();select.replaceChildren(new Option(list.length?'Choose a saved track':'No matching tracks',''));for(const t of list){select.append(new Option(title(t)+' · '+t.kind,t.id))}if(current&&list.some(t=>t.id===current.id))select.value=current.id;buttons();}
 function status(s){note.textContent=s}
 download.onclick=async e=>{if(!current||!window.pywebview?.api?.save_video)return;e.preventDefault();try{const name=title(current)+'.'+fmt(current);status(await window.pywebview.api.save_video(localUrl(current),name)?'Saved '+name:'Cancelled.')}catch(err){status('Native save failed: '+err.message)}};
 function selectTrack(t){if(!valid(t))return false;if(current?.id!==t.id){audio.pause();audio.src=localUrl(t);audio.load();current=t;save('track',t.id)}else current=t;
  now.textContent=title(t);download.href=localUrl(t)+'?download=1';download.hidden=t.kind==='nas';select.value=t.id;buttons();return true;
 }
 function clear(){current=null;audio.pause();audio.removeAttribute('src');audio.load();now.textContent='No track selected';download.removeAttribute('href');download.hidden=true;buttons();}
 async function refresh(manual=false){if(loading)return;loading=true;try{const r=await api('music/library');let nas=[];try{const n=await api('nas-music/search',{query:search.value.trim(),offset:0,limit:50});nas=Array.isArray(n.tracks)?n.tracks:[]}catch{}tracks=[...(Array.isArray(r.tracks)?r.tracks:[]),...nas].filter(valid);
  $('deckTrackCount').textContent=tracks.length+' saved '+(tracks.length===1?'track':'tracks');
  if(current&&!tracks.some(t=>t.id===current.id)){if(current.kind==='nas'){tracks.push(current)}else{clear();status('Track removed from your server.')}}
  if(initial){initial=false;const t=tracks.find(x=>x.id===read('track'))||tracks[0];if(t)selectTrack(t)}
  updateOptions();if(manual)status(tracks.length?'Library refreshed.':'No saved songs yet. Open Song Studio or import your own audio.')
 }catch(e){if(manual||initial)status('Library unavailable. '+e.message)}finally{loading=false}}
 async function start(t=current){if(!t)t=shown()[0]||tracks[0];if(!t){status('No saved audio yet. Open Song Studio.');return}if(!selectTrack(t))return;
  try{await audio.play();status('Playing '+title(t))}catch(e){status('Playback unavailable: '+e.message)}
 }
 function step(dir,auto=false){let list=shown();if(!list.length)list=tracks;if(!list.length)return;if(auto&&repeat.value==='off'){status('Track finished.');return}
  if(auto&&repeat.value==='one'&&current){audio.currentTime=0;start();return}
  let i=list.findIndex(t=>t.id===current?.id),next;
  if(shuffle.getAttribute('aria-pressed')==='true'&&list.length>1){const candidates=list.filter(t=>t.id!==current?.id);next=candidates[Math.floor(Math.random()*candidates.length)]}
  else next=list[(i+(dir>0?1:list.length-1))%list.length]||list[0];start(next);
 }
 select.onchange=()=>{const t=tracks.find(x=>x.id===select.value);if(t){const wasPlaying=!audio.paused;selectTrack(t);if(wasPlaying)start(t);else status('Selected '+title(t))}};
 let searchTimer;search.oninput=()=>{updateOptions();clearTimeout(searchTimer);searchTimer=setTimeout(()=>refresh(),250)};$('deckRefresh').onclick=()=>refresh(true);$('deckSongOpen').onclick=()=>$('songOpen').click();
 $('deckPrev').onclick=()=>step(-1);$('deckNext').onclick=()=>step(1);play.onclick=()=>audio.paused?start():audio.pause();
 repeat.onchange=()=>save('repeat',repeat.value);shuffle.onclick=()=>{const on=shuffle.getAttribute('aria-pressed')!=='true';shuffle.setAttribute('aria-pressed',String(on));save('shuffle',on?'yes':'no')};
 duck.onchange=()=>{save('duck',duck.checked?'yes':'no');if(!duck.checked&&ducked){ducked=false;audio.volume=normalVolume}};
 audio.onplay=()=>{buttons();for(const id of ['musicPlayer','songPlayer','mashupPlayer'])if($(id)&&!$(id).paused)$(id).pause();if(current)status('Playing '+title(current))};
 for(const id of ['musicPlayer','songPlayer','mashupPlayer'])$(id)?.addEventListener('play',()=>{if(!audio.paused)audio.pause()});
 audio.onpause=buttons;audio.onended=()=>{buttons();step(1,true)};audio.onerror=()=>{buttons();status('The saved file could not be played. Refresh your library.')};
 audio.onvolumechange=()=>{if(!ducked&&!adjusting){normalVolume=audio.volume;save('volume',normalVolume)}};
 // Optional, only affect this music player; never reroute or interrupt speech.
 setInterval(()=>{const speaking=typeof speechSession!=='undefined'&&speechSession?.phase==='playing';const shouldDuck=duck.checked&&speaking&&!audio.paused;if(shouldDuck!==ducked){ducked=shouldDuck;adjusting=true;audio.volume=shouldDuck?normalVolume*.25:normalVolume;setTimeout(()=>{adjusting=false},100)}},150);
 setInterval(()=>{if(!document.hidden&&deck.open)refresh()},15000);refresh();
})();
