'use strict';
(()=>{
 let files=[],filter='all',selected=null,currentFetch=0;
 const size=n=>n>=1073741824?(n/1073741824).toFixed(2)+' GB':n>=1048576?(n/1048576).toFixed(1)+' MB':(n/1024).toFixed(1)+' KB';
 function view(name){document.body.dataset.view=name;$('mediaPage').hidden=name!=='media';$('helpCentre').hidden=name!=='help';for(const [id,mode] of [['deckNav','deck'],['mediaNav','media'],['helpNav','help']]){$(id).classList.toggle('nav-selected',name===mode);$(id).setAttribute('aria-current',name===mode?'page':'false')}if(name!=='deck')document.body.classList.remove('focus-hud');}
 window.showCommandDeck=()=>view('deck');
 $('deckNav').onclick=()=>view('deck');
 $('helpNav').onclick=()=>{if(window.wakeActive?.())window.stopWake?.('Hands-free paused for Help Centre.');view('help');$('helpSearch').focus({preventScroll:true})};
 $('helpBack').onclick=()=>view('deck');
 $('helpSearch').oninput=()=>{const q=$('helpSearch').value.trim().toLowerCase();let n=0;document.querySelectorAll('.help-card').forEach(c=>{c.hidden=!c.textContent.toLowerCase().includes(q);if(!c.hidden)n++});$('helpCount').textContent=n+' '+(n===1?'guide':'guides');$('helpEmpty').hidden=n!==0;};
 document.querySelectorAll('[data-help-open]').forEach(x=>x.onclick=()=>{const target=$(x.dataset.helpOpen);if(target){view('deck');target.click();}});
 
 $('mediaNav').onclick=()=>{if(window.wakeActive?.())window.stopWake?.('Hands-free paused for media gallery.');view('media');load()};
 $('videoLibrary').onclick=()=>{view('media');setFilter('video');load()};
 $('galleryPhotoMaker').onclick=()=>{$('photoOpen').click()};$('galleryVideoMaker').onclick=()=>{$('video').click()};$('galleryRefresh').onclick=load;
 function setFilter(v){filter=v;document.querySelectorAll('[data-media-filter]').forEach(b=>b.classList.toggle('nav-selected',b.dataset.mediaFilter===v));render()}
 document.querySelectorAll('[data-media-filter]').forEach(b=>b.onclick=()=>setFilter(b.dataset.mediaFilter));
 $('gallerySearch').oninput=render;$('gallerySort').onchange=render;
 async function load(){let id=++currentFetch;$('galleryStatus').textContent='Loading private media…';try{let [p,v]=await Promise.all([api('photo/library'),api('video/library')]);if(id!==currentFetch)return;files=[...p.photos.map(x=>({...x,type:'photo'})),...v.videos.map(x=>({...x,type:'video'}))];$('mediaBadge').textContent=files.length;$('galleryPhotos').textContent=p.photos.length;$('galleryVideos').textContent=v.videos.length;$('galleryBytes').textContent=size(files.reduce((n,x)=>n+x.bytes,0));$('galleryStatus').textContent='';render()}catch(e){if(id===currentFetch)$('galleryStatus').textContent=e.message}}
 function render(){
 const q=$('gallerySearch').value.toLowerCase().trim(),sort=$('gallerySort').value;let rows=files.filter(x=>(filter==='all'||x.type===filter)&&(!q||x.title.toLowerCase().includes(q)));
 rows.sort((a,b)=>sort==='old'?a.modified-b.modified:sort==='size'?b.bytes-a.bytes:sort==='name'?a.title.localeCompare(b.title):b.modified-a.modified);
 const grid=$('mediaGrid');grid.replaceChildren();
 if(!rows.length){let div=document.createElement('div');div.className='gallery-empty';div.textContent='No matching files. Create media with Photo Maker or Video Studio.';grid.append(div);return}
 for(const f of rows){
  const card=document.createElement('article');card.className='media-card';
  const preview=document.createElement('button');preview.type='button';preview.className='media-thumb';preview.setAttribute('aria-label','Open '+f.title);
  if(f.type==='photo'){const img=document.createElement('img');img.loading='lazy';img.src=f.url;img.alt=f.title;preview.append(img)}else{const vid=document.createElement('video');vid.src=f.url;vid.preload='metadata';vid.muted=true;vid.playsInline=true;preview.append(vid);const play=document.createElement('span');play.className='play-mark';play.textContent='▶';preview.append(play)}
  const badge=document.createElement('span');badge.className='media-kind';badge.textContent=f.type.toUpperCase();preview.append(badge);preview.onclick=()=>open(f);
  const title=document.createElement('h3');title.textContent=f.title;const info=document.createElement('p');info.className='fine';info.textContent=size(f.bytes)+' • '+new Date(f.modified*1000).toLocaleDateString('en-CA');
  const controls=document.createElement('div');controls.className='media-actions';
  const makeButton=(label,fn,danger=false)=>{const b=document.createElement('button');b.textContent=label;b.onclick=fn;if(danger)b.className='danger';controls.append(b)};
  makeButton('View',()=>open(f));makeButton('Download',()=>download(f));makeButton('Delete',()=>remove(f),true);
  card.append(preview,title,info,controls);grid.append(card)
 }
 }
 function open(f){selected=f;$('mediaViewTitle').textContent=f.title;$('mediaViewInfo').textContent=size(f.bytes)+' • '+new Date(f.modified*1000).toLocaleString('en-CA');const img=$('mediaViewImage'),vid=$('mediaViewVideo');vid.pause();vid.removeAttribute('src');vid.load();img.hidden=f.type!=='photo';vid.hidden=f.type!=='video';if(f.type==='photo'){img.src=f.url;img.alt=f.title}else{vid.src=f.url;vid.load();if(desktopMode&&window.pywebview?.api)window.pywebview.api.set_busy(true).catch(()=>{})}$('mediaViewDialog').showModal()}
 $('mediaViewDialog').addEventListener('close',()=>{const vid=$('mediaViewVideo');vid.pause();vid.removeAttribute('src');vid.load();$('mediaViewImage').removeAttribute('src');selected=null;if(desktopMode&&!busy&&window.pywebview?.api)window.pywebview.api.set_busy(false).catch(()=>{})});
 $('mediaViewDownload').onclick=()=>{if(selected)download(selected)};$('mediaViewDelete').onclick=()=>{if(selected)remove(selected)};
 async function download(f){let statusNode=$('mediaViewDialog').open?$('mediaViewInfo'):$('galleryStatus'),ext=f.type==='video'?'.mp4':f.id.slice(f.id.lastIndexOf('.')),name=(f.title.replace(/[^a-zA-Z0-9 _-]/g,'').slice(0,100)||'freddy-media')+ext;
 if(f.type==='video'){await downloadVideo(f.url,name,statusNode);return}
 try{statusNode.textContent='Preparing download…';if(desktopMode&&window.pywebview?.api?.save_video){const result=await window.pywebview.api.save_video(f.url,name);statusNode.textContent=result?'Saved.':'Cancelled.';return}
 const r=await fetch(f.url,{credentials:'same-origin'});if(!r.ok)throw Error('HTTP '+r.status);const blob=await r.blob();if(!blob.size||!blob.type.startsWith('image/'))throw Error('Image not received');const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);statusNode.textContent='Download prepared.'}catch(e){statusNode.textContent='Download failed: '+e.message}}
 async function remove(f){if(!confirm('Permanently delete "'+f.title+'"?'))return;try{if(selected?.id===f.id)$('mediaViewDialog').close();await api(f.type+'/delete',{id:f.id,confirm:true});await load();$('galleryStatus').textContent='Deleted '+f.title+'.'}catch(e){$('galleryStatus').textContent=e.message}}
 // Badge is based on verified saved files, not a fabricated count.
 for(const id of ['photoDialog','videoDialog'])$(id).addEventListener('close',()=>{if(document.body.dataset.view==='media')load()});
 api('photo/library').then(p=>api('video/library').then(v=>{$('mediaBadge').textContent=p.photos.length+v.videos.length})).catch(()=>{});
 view('deck');
})();
