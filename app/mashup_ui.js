'use strict';
(()=>{
 const d=$('mashupDialog'),status=$('mashupStatus'),rows=$('mashupLibrary'),player=$('mashupPlayer');
 let tracks=[],running=false,selected=null;
 function msg(t){status.textContent=t}
 function optionText(t){return t.title+' ('+t.kind+', '+(t.actual_duration??t.duration??'?')+'s)'}
 function fmt(t){return t.kind==='beat'?'wav':t.format}
 async function load(){
  const r=await api('mashup/library');tracks=r.tracks;
  for(const id of ['mashupA','mashupB']){
   const el=$(id),old=el.value;el.replaceChildren(new Option('Choose local audio',''));
   for(const t of tracks)el.append(new Option(optionText(t),t.id));if(tracks.some(t=>t.id===old))el.value=old;
  }
  rows.replaceChildren();for(const t of tracks.filter(x=>['source','mashup'].includes(x.kind))){
   const card=document.createElement('article'),h=document.createElement('strong'),info=document.createElement('p'),actions=document.createElement('div');
   h.textContent=t.title;info.textContent=t.kind+' • '+fmt(t).toUpperCase()+' • '+(t.duration??'?')+'s';actions.className='actions';
   const url='/music/'+t.id+'.'+fmt(t);
   const play=document.createElement('button');play.type='button';play.textContent='▶ Play';play.onclick=()=>{selected=t.id;player.src=url;player.play().catch(e=>msg(e.message))};
   const download=document.createElement('a');download.href=url+'?download=1';download.textContent='Download '+fmt(t).toUpperCase();download.setAttribute('role','button');download.onclick=async e=>{if(!window.pywebview?.api?.save_video)return;e.preventDefault();try{msg(await window.pywebview.api.save_video(url,t.title+'.'+fmt(t))?'Saved.':'Cancelled.')}catch(err){msg('Native save failed: '+err.message)}};
   const del=document.createElement('button');del.type='button';del.className='danger';del.textContent='Delete';del.onclick=async()=>{if(!await confirmServerDelete(t.title,'audio file'))return;try{if(selected===t.id){player.pause();player.removeAttribute('src');player.load();selected=null}await api('music/delete',{id:t.id,confirm:true});await load();msg('Deleted.')}catch(e){msg(e.message)}};
   actions.append(play,download,del);card.append(h,info,actions);rows.append(card);
  }
 }
 function open(){if(!d.open)d.showModal();load().catch(e=>msg(e.message))}
 window.openMashupStudio=open;$('mashupOpen').onclick=open;$('mashupFromSong').onclick=()=>{const song=$('songDialog');if(song?.open)song.close();open()};
 $('mashupUpload').onclick=async()=>{
  if(running)return;const f=$('mashupFile').files[0];if(!f)return msg('Select a local MP3 or WAV file first.');
  const ext=f.name.split('.').pop().toLowerCase();if(!['mp3','wav'].includes(ext)||f.size>50*1024*1024)return msg('Choose MP3 or WAV, maximum 50 MiB.');
  if(!confirm('Confirm this file is yours or you have permission to edit it.'))return;
  running=true;$('mashupUpload').disabled=$('mashupRender').disabled=true;
  try{msg('Uploading audio to your private server…');const data=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result).split(',')[1]);reader.onerror=()=>reject(Error('Could not read file'));reader.readAsDataURL(f)});await api('mashup/upload',{confirm:true,title:f.name.replace(/\.[^.]+$/,'').slice(0,100),format:ext,data});$('mashupFile').value='';await load();msg('Audio imported. Choose it in the track selector.')}
  catch(e){msg(e.message)}finally{running=false;$('mashupUpload').disabled=$('mashupRender').disabled=false}
 };
 $('mashupMode').onchange=()=>{$('mashupFade').disabled=$('mashupMode').value!=='crossfade'};
 $('mashupRender').onclick=async()=>{
  if(running)return;const a=$('mashupA').value,b=$('mashupB').value;if(!a||!b)return msg('Choose two existing audio tracks.');
  if(!confirm('Confirm you have permission to edit both tracks. Save the mix as a new file?'))return;
  const body={a,b,title:$('mashupTitle').value.trim()||'Mashup',mode:$('mashupMode').value,format:$('mashupFormat').value,fade:Number($('mashupFade').value),confirm:true};
  for(const k of ['a','b'])for(const field of ['start','length','speed','gain'])body[k+'_'+field]=Number($('mashup_'+k+'_'+field).value);
  running=true;$('mashupUpload').disabled=$('mashupRender').disabled=true;
  try{msg('Editing the existing audio locally…');const job=await api('mashup/start',body);for(let i=0;i<160;i++){await new Promise(r=>setTimeout(r,1000));const r=await api('music/status',{id:job.id});if(r.status==='done'){await load();msg('Mashup ready. Play or download it below.');return}if(r.status==='error')throw Error(r.error||'Audio edit failed.')}msg('Still processing. Reopen Mashup Studio to check the saved files.')}
  catch(e){msg(e.message)}finally{running=false;$('mashupUpload').disabled=$('mashupRender').disabled=false}
 };
})();
