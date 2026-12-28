'use strict';
(()=>{
 const $id=id=>document.getElementById(id);
 const body=document.body,main=document.querySelector('main'),side=document.querySelector('aside'),header=main?.querySelector('header'),hud=main?.querySelector('.hud-layout'),composer=$id('composer');
 if(!main||!side||!header||!hud||!composer)return;
 const narrow=window.matchMedia('(max-width: 900px)');
 const get=(k,fallback)=>{try{const v=localStorage.getItem('freddy-mobile-'+k);return v===null?fallback:v==='1'}catch(e){return fallback}};
 const put=(k,v)=>{try{localStorage.setItem('freddy-mobile-'+k,v?'1':'0')}catch(e){}};
 const make=(tag,cls,text)=>{const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x};
 const button=(label,handler,cls='')=>{const x=make('button',cls,label);x.type='button';x.onclick=handler;return x};
 const toggle=(b,on,a,bLabel)=>{b.setAttribute('aria-expanded',String(on));b.textContent=on?bLabel:a};
 let compact=get('compact',true),menu=false,panels=get('panels',false),options=get('options',false),extras=get('extras',false);
 // Controls are placed inside existing UI. No tool, chat, or voice control is removed.
 side.id='freddyMobileDrawer';
 const backdrop=button('Close menu',()=>setMenu(false,true),'mobile-drawer-backdrop');backdrop.hidden=true;backdrop.setAttribute('aria-label','Close navigation menu');body.insertBefore(backdrop,side);
 const top=make('div','mobile-command-bar');top.setAttribute('aria-label','Mobile controls');
 const menuButton=button('☰ Menu',()=>setMenu(!menu,true));menuButton.setAttribute('aria-controls','freddyMobileDrawer');
 const title=make('div','mobile-command-title');const name=make('strong',null,'FREDDY');const model=make('small',null,'Local AI');title.append(name,model);
 const song=button('♫ Song',()=>{$id('songOpen')?.click();setMenu(false,false)});song.setAttribute('aria-label','Open Song Studio');
 const panelButton=button('Panels',()=>{panels=!panels;put('panels',panels);sync()});panelButton.setAttribute('aria-controls','mobilePanelRegion');
 const optionButton=button('⋯',()=>{options=!options;put('options',options);sync()});optionButton.setAttribute('aria-label','More chat and display options');optionButton.setAttribute('aria-controls','freddyMobileHeader');
 const mode=button('Full layout',()=>{compact=!compact;put('compact',compact);setMenu(false,false);sync();if(compact)window.scrollTo?.(0,0)},'mobile-mode-button');mode.setAttribute('aria-label','Switch compact or full mobile layout');
 const buttons=make('div','mobile-command-actions');buttons.append(menuButton,title,song,panelButton,optionButton,mode);top.append(buttons);main.insertBefore(top,header);header.id='freddyMobileHeader';
 const speechBar=make('div','mobile-speech-proxy');const pause=button('Pause',()=>$id('speechPause')?.click()),stop=button('Stop',()=>$id('speechStop')?.click(),'danger');speechBar.append(make('span','fine','Voice playback'),pause,stop);top.append(speechBar);
 function speechState(){const p=$id('speechPause'),s=$id('speechStop');if(!p||!s)return;speechBar.hidden=s.disabled;pause.disabled=p.disabled;stop.disabled=s.disabled;pause.textContent=p.textContent.includes('Resume')?'Resume':'Pause'}
 if($id('speechStop'))new MutationObserver(speechState).observe($id('speechStop'),{attributes:true,attributeFilter:['disabled']});
 if($id('speechPause'))new MutationObserver(speechState).observe($id('speechPause'),{childList:true,attributes:true,subtree:true,attributeFilter:['disabled']});
 speechState();
 function refreshTitle(){name.textContent=$id('name')?.textContent?.trim()||'Freddy';model.textContent=($id('model')?.textContent||'Local AI').replace(' • runs locally','').slice(0,60)}
 if($id('model'))new MutationObserver(refreshTitle).observe($id('model'),{childList:true,characterData:true,subtree:true});
 if($id('name'))new MutationObserver(refreshTitle).observe($id('name'),{childList:true,characterData:true,subtree:true});
 refreshTitle();
 const menuHeading=make('div','mobile-drawer-heading');menuHeading.append(make('strong',null,'Freddy tools'),button('✕ Close',()=>setMenu(false,true)));side.prepend(menuHeading);
 function setMenu(open,focus){menu=Boolean(open&&narrow.matches&&compact);sync();if(focus){if(menu)menuHeading.querySelector('button')?.focus();else menuButton.focus()}}
 side.addEventListener('click',e=>{if(!menu)return;const b=e.target.closest('button');if(b&&!menuHeading.contains(b))setMenu(false,false)});
 document.addEventListener('keydown',e=>{if(e.key==='Escape'&&menu){e.preventDefault();setMenu(false,true)}});
 // Each individual panel has its own persisted visibility switch.
 const fold=[];
 for(const [selector,key,label] of [['.cockpit','voice','Voice & animated Freddy'],['.dashboard','system','System status'],['.toolkit','quick','Quick tasks']]){
  const panel=hud.querySelector(selector);if(!panel)continue;let open=get('panel-'+key,false);
  const b=button(label,()=>{open=!open;put('panel-'+key,open);update()},'mobile-panel-toggle');
  function update(){panel.classList.toggle('mobile-panel-folded',!open);toggle(b,open,'▸ '+label,'▾ '+label)}
  panel.prepend(b);panel.classList.add('mobile-optional-panel');fold.push(update);update();
 }
 const region=make('span','mobile-panel-sr','Optional dashboard panels below the chat.');region.id='mobilePanelRegion';region.hidden=true;main.insertBefore(region,hud);
 const composerAction=composer.querySelector(':scope > .actions:last-child')||$id('send')?.parentElement;
 const toolButton=button('＋ Chat tools',()=>{extras=!extras;put('extras',extras);sync()},'mobile-chat-tools');
 if(composerAction&&$id('send'))composerAction.insertBefore(toolButton,$id('send'));
 for(const x of [composer.querySelector('.context-options'),composer.querySelector('.web-search-tools'),$id('mic'),$id('attachText')?.closest('label'),$id('autovoice')?.closest('label')])if(x)x.classList.add('mobile-composer-extra');
 // Keep the browser guidance accurate when Android already provides native microphone controls.
 function nativeStatus(){const s=$id('status');if(window.FreddyAndroidNative&&s&&/^Allow microphone access once using Enable hands-free/i.test(s.textContent))s.textContent='Use the microphone controls above.'}
 if($id('status'))new MutationObserver(nativeStatus).observe($id('status'),{childList:true,characterData:true,subtree:true});
 // Song Studio itself: keep job and saved tracks visible,
 // fold detailed creation fields and streaming playback independently.
 const studioFolds=[];
 function studioFold(first,last,key,label,initial){
  if(!first||!last||first.parentNode!==last.parentNode)return;
  const details=make('details','mobile-studio-fold'),summary=make('summary',null,label);
  const parent=first.parentNode;parent.insertBefore(details,first);details.append(summary);
  let item=first;while(item){const next=item.nextSibling;details.append(item);if(item===last)break;item=next}
  let mobileOpen=get('studio-'+key,initial),internal=false;
  details.addEventListener('toggle',()=>{if(!internal&&compact&&narrow.matches){mobileOpen=details.open;put('studio-'+key,mobileOpen)}});
  studioFolds.push(()=>{const want=!(compact&&narrow.matches)||mobileOpen;if(details.open!==want){internal=true;details.open=want;setTimeout(()=>internal=false,0)}});
 }
 const songForm=$id('songDialog')?.querySelector('form');
 if(songForm){
  const first=$id('songTitle')?.closest('.quote-grid'),last=$id('songGenerate')?.nextElementSibling;
  studioFold(first,last,'create','Create or edit a song',false);
  const playerCard=$id('songPlayer')?.closest('.seo-card');studioFold(playerCard,playerCard,'player','Streaming player & volume',false);
 }
 function sync(){
  body.classList.toggle('mobile-compact',narrow.matches&&compact);body.classList.toggle('mobile-full',narrow.matches&&!compact);
  body.classList.toggle('mobile-menu-open',menu&&narrow.matches&&compact);
  body.classList.toggle('mobile-panels-open',panels);body.classList.toggle('mobile-options-open',options);body.classList.toggle('mobile-extras-open',extras);
  backdrop.hidden=!(menu&&narrow.matches&&compact);
  toggle(menuButton,menu,'☰ Menu','✕ Menu');toggle(panelButton,panels,'Panels','Panels ▲');toggle(optionButton,options,'⋯','✕');toggle(toolButton,extras,'＋ Chat tools','− Chat tools');
  mode.textContent=compact?'Full layout':'Compact layout';mode.setAttribute('aria-pressed',String(compact));
  // Closing the drawer on desktop prevents a stuck overlay when rotating the phone.
  for(const update of studioFolds)update();
  if(!narrow.matches){menu=false;backdrop.hidden=true;body.classList.remove('mobile-menu-open');menuButton.setAttribute('aria-expanded','false')}
 }
 if(narrow.addEventListener)narrow.addEventListener('change',()=>{menu=false;sync()});else narrow.addListener(()=>{menu=false;sync()});
 document.addEventListener('visibilitychange',()=>{if(!document.hidden){nativeStatus();refreshTitle();sync()}});
 sync();nativeStatus();
})();

;(()=>{
 // Desktop panel preferences are independent of mobile's existing folds.
 const get=(key,def)=>{try{const x=localStorage.getItem('freddy-desktop-panel-'+key);return x===null?def:x==='yes'}catch{return def}};
 const put=(key,open)=>{try{localStorage.setItem('freddy-desktop-panel-'+key,open?'yes':'no')}catch{}};
 for(const [sel,key,label,def] of [['.cockpit','voice','Voice & Freddy',true],['.dashboard','system','System telemetry',true],['.toolkit','tasks','Quick tasks',false]]){
   const p=document.querySelector(sel);if(!p)continue;let open=get(key,def);const b=document.createElement('button');b.type='button';b.className='desktop-panel-toggle';
   const draw=()=>{b.textContent=(open?'▾ ':'▸ ')+label;b.setAttribute('aria-expanded',String(open));p.classList.toggle('desktop-panel-collapsed',!open)};
   b.onclick=()=>{open=!open;put(key,open);draw()};p.prepend(b);draw();
 }
})();
