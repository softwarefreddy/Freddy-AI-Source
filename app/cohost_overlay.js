'use strict';
(()=>{
 const defaults={theme:'neon',layout:'grid',anchor:'center',background:'transparent',accent:'#5ce8e2',card:'#101c2d',text:'#f4f9ff',title:'FREDDY LIVE',width:85,radius:18,gap:12,caption_size:22,header:true,names:true,status:true,captions:true,motion:true};
 function normalise(input={}){const out={...defaults};
  for(const [k,choices] of Object.entries({theme:['neon','broadcast','minimal'],layout:['grid','row','column','focus'],anchor:['center','top','bottom','left','right'],background:['transparent','dark','green','blue']}))if(choices.includes(input[k]))out[k]=input[k];
  for(const k of ['accent','card','text'])if(typeof input[k]==='string'&&/^#[0-9a-f]{6}$/i.test(input[k]))out[k]=input[k];
  for(const [k,lo,hi] of [['width',25,100],['radius',0,36],['gap',0,28],['caption_size',12,36]])if(Number.isInteger(input[k])&&input[k]>=lo&&input[k]<=hi)out[k]=input[k];
  for(const k of ['header','names','status','captions','motion'])if(typeof input[k]==='boolean')out[k]=input[k];
  if(typeof input.title==='string')out.title=input.title.replace(/\s+/g,' ').trim().slice(0,60);return out;
 }
 window.cohostDesignDefaults=defaults;window.normaliseCohostDesign=normalise;
 let design=normalise();
 function applyDesign(root,count){
  const cols=design.layout==='row'?count:design.layout==='column'||design.layout==='focus'?1:count===3||count>=5?3:Math.min(2,count);
  for(const [k,v] of Object.entries({'--overlay-accent':design.accent,'--overlay-card':design.card,'--overlay-text':design.text,'--overlay-width':design.width+'vw','--overlay-radius':design.radius+'px','--overlay-gap':design.gap+'px','--overlay-caption-size':design.caption_size+'px','--overlay-cols':Math.max(1,cols),'--overlay-rows':Math.max(1,Math.ceil(count/Math.max(1,cols)))}))root.style?.setProperty(k,String(v));
  Object.assign(root.dataset,{theme:design.theme,layout:design.layout,names:String(design.names),status:String(design.status),captions:String(design.captions),motion:String(design.motion)});
  const scene=root.parentElement,frame=scene?.parentElement;
  if(frame?.classList.contains('cohost-preview-frame')){
   Object.assign(frame.dataset,{anchor:design.anchor,background:design.background,header:String(design.header)});
   frame.style.setProperty('--preview-width',design.width+'%');frame.style.setProperty('--overlay-accent',design.accent);frame.style.setProperty('--overlay-text',design.text);
   const title=scene.querySelector('.cohost-preview-title span');if(title)title.textContent=design.title;
  }
  if(document.body.classList.contains('cohost-overlay-page')){
   Object.assign(document.body.dataset,{theme:design.theme,anchor:design.anchor,background:design.background,header:String(design.header),names:String(design.names),status:String(design.status),captions:String(design.captions)});
   for(const [k,v] of [['--overlay-width',design.width+'vw'],['--overlay-accent',design.accent],['--overlay-text',design.text],['--overlay-cols',cols],['--overlay-rows',Math.ceil(count/Math.max(1,cols))],['--overlay-gap',design.gap+'px']]) document.body.style?.setProperty(k,String(v));
   const title=document.getElementById?.('overlayTitle');if(title)title.textContent=design.title;
  }
 }
 const containers=document.querySelectorAll('.cohost-stage');
 const stages=[],hosts=window.FREDDY_COHOST_HOSTS;let savedRoster=['alex','nova'];
 const builtins=new Set(Object.keys(hosts));
 function addTile(root,tiles,key,host,before=null){const name=host.name;
   const tile=document.createElement('article');tile.className='cohost-tile '+key;
   const pic=document.createElement('div');pic.className='cohost-portrait';
   const motion=document.createElement('div');motion.className='cohost-motion';pic.append(motion);
   for(const pose of ['idle','talk','rounded','blink']){
    const asset=window.FREDDY_COHOST_PHOTOS[key][pose];if(!asset)continue;const layer=document.createElement('div');layer.className='cohost-pose cohost-'+pose+'-layer';const img=document.createElement('img');img.src=asset;img.alt=pose==='idle'?name+' — fictional AI host':'';img.draggable=false;layer.append(img);motion.append(layer);
   }
   const bar=document.createElement('div');bar.className='cohost-nameplate';const title=document.createElement('strong'),label=document.createElement('small');title.textContent=name;label.textContent='Standby';bar.append(title,label);tile.append(pic,bar);root.insertBefore(tile,before);tiles[key]={tile,label,title};
 }
 for(const root of containers){
  const tiles={};for(const [key,host] of Object.entries(hosts))addTile(root,tiles,key,host);
  const caption=document.createElement('div');caption.className='cohost-caption';caption.textContent='Ready for the next viewer';root.append(caption);stages.push({tiles,caption,root});
 }
 function updateCustom(list){
  if(!Array.isArray(list))return;
  const valid=list.filter(x=>x&&typeof x.id==='string'&&/^custom_[a-f0-9]{32}$/.test(x.id)&&typeof x.name==='string'&&x.name.length<=48&&typeof x.avatar==='string'&&(/^(?:\/cohost-avatar\/|avatar\/)custom_[a-f0-9]{32}\/[a-f0-9]{16}\.png$/.test(x.avatar))&&x.avatar.includes(x.id));
  for(const {tiles} of stages)for(const key of Object.keys(tiles))if(!builtins.has(key)&&!valid.some(x=>x.id===key)){tiles[key].tile.remove();delete tiles[key]}
  for(const row of valid){
   hosts[row.id]={...(hosts[row.id]||{}),name:row.name,kind:'Custom fictional host'};
   window.FREDDY_COHOST_PHOTOS[row.id]={idle:row.avatar};
   for(const {root,tiles,caption} of stages){
    if(!tiles[row.id]){addTile(root,tiles,row.id,hosts[row.id],caption);tiles[row.id].tile.classList.add('custom-avatar')}
    const tile=tiles[row.id];tile.title.textContent=row.name;const img=tile.tile.querySelector('img');if(img.getAttribute('src')!==row.avatar)img.src=row.avatar;img.alt=row.name+' — fictional AI host';
   }
  }
 }
 function paint(event={}){
  updateCustom(event.custom_hosts);
  if(event.design&&typeof event.design==='object')design=normalise(event.design);
  const present=key=>builtins.has(key)||stages.some(({tiles})=>Object.hasOwn(tiles,key));const host=present(event.host)?event.host:'';
  if(Array.isArray(event.roster))savedRoster=[...new Set(event.roster.filter(k=>present(k)))];
  let shown=savedRoster.length?[...savedRoster]:['alex','nova'];
  if(host&&!shown.includes(host))shown.push(host);
  const phase=['playing','pending','paused'].includes(event.phase)?event.phase:'idle';
  if(design.layout==='focus')shown=[host&&phase!=='idle'?host:shown[0]];
  for(const {tiles,caption,root} of stages){
   applyDesign(root,shown.length);
   for(let n=1;n<=6;n++)root.classList.toggle('count-'+n,n===shown.length);
   if(document.body.classList.contains('cohost-overlay-page'))document.body.dataset.rosterCount=String(shown.length);
   for(const [key,{tile,label}] of Object.entries(tiles)){
    tile.hidden=!shown.includes(key);const active=host===key&&phase!=='idle';tile.classList.toggle('active',active);tile.classList.toggle('talking',active&&phase==='playing'&&event.mouth===true);tile.classList.toggle('speaking-motion',active&&phase==='playing');tile.classList.toggle('paused-motion',active&&phase==='paused');const jaw=active&&phase==='playing'?Math.max(0,Math.min(1,Number.isFinite(event.jaw)?event.jaw:(event.mouth?1:0))):0;const round=active&&phase==='playing'?Math.max(0,Math.min(1,Number.isFinite(event.rounded)?event.rounded:0)):0;tile.style?.setProperty('--jaw',jaw.toFixed(3));tile.style?.setProperty('--rounded',round.toFixed(3));tile.style?.setProperty('--talk-opacity',Math.min(1,jaw*1.24*(1-round*.70)).toFixed(3));tile.style?.setProperty('--rounded-opacity',Math.min(1,jaw*round*.85).toFixed(3));
    label.textContent=active?({playing:'Speaking',pending:'Preparing',paused:'Paused'}[phase]):'Standby';
   }
   caption.textContent=host&&phase!=='idle'&&typeof event.caption==='string'?event.caption.slice(0,250):'Ready for the next viewer';
  }
 }
 window.paintCohost=paint;paint();
 if(document.body.classList.contains('cohost-overlay-page')){
  let last=0;
  if(location.pathname.startsWith('/cohost-view/')){
   let polling=false;
   const tick=async()=>{if(polling)return;polling=true;try{const r=await fetch('./snapshot',{cache:'no-store'});if(!r.ok){paint();return}paint(await r.json());last=Date.now()}catch{paint()}finally{polling=false}};
   setInterval(tick,65);setInterval(()=>{if(Date.now()-last>2500)paint()},500);tick();return;
  }
  if(typeof BroadcastChannel!=='undefined'){
   const channel=new BroadcastChannel('freddy-live-cohosts-v1');
   let activeSource='',activeUntil=0;channel.onmessage=e=>{const frame=e.data;if(frame?.type!=='cohost')return;const now=Date.now(),sender=frame.source||'legacy';if(activeUntil>now&&activeSource!==sender)return;if(['pending','playing','paused'].includes(frame.phase)){activeSource=sender;activeUntil=now+2200}else{activeSource='';activeUntil=0}last=now;paint(frame)};
   setInterval(()=>{if(Date.now()-last>2200)paint()},500);
   channel.postMessage({type:'overlay-ready'});
  }
 }
})();
