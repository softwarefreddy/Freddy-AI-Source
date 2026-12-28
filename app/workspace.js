'use strict';
const QuoteMath={
 calculate(v){
  for(const x of Object.values(v))if(typeof x!=='number'||!Number.isFinite(x)||x<0)throw Error('Enter valid non-negative numbers.');
  if(v.margin>=100||v.tax>100)throw Error('Margin must be below 100%; maximum tax input is 100%.');
  const material=v.grams/1000*v.kg*(1+v.waste/100),machine=v.hours*v.machine,cost=material+machine+v.labour+v.setup+v.shipping;
  const subtotal=Math.max(v.minimum,cost/(1-v.margin/100)),tax=subtotal*v.tax/100;
  return {material,machine,cost,subtotal,profit:subtotal-cost,tax,total:subtotal+tax};
 }
};
if(typeof module!=='undefined')module.exports=QuoteMath;
if(typeof document!=='undefined'){
 const money=n=>new Intl.NumberFormat('en-CA',{style:'currency',currency:'CAD'}).format(n);
 let items=[],editId=null,photoJob=false,workspaceLoad=0,workspaceDeleting=false;
 const kinds={memory:'Memory',note:'Note',task:'Task',document:'Document'};
 const ws=(action,b={})=>api('workspace/'+action,b);
 function workspaceStatus(text){$('workspaceStatus').textContent=text}
 async function loadWorkspace(quiet=false){const request=++workspaceLoad;try{const result=await ws('list',{query:$('workspaceSearch').value});if(request!==workspaceLoad)return;if(!quiet||JSON.stringify(items)!==JSON.stringify(result.items)){items=result.items;render();workspaceStatus(Object.entries(result.counts).map(([k,v])=>kinds[k]+': '+v).join(' • '))}}catch(e){if(!quiet&&request===workspaceLoad)workspaceStatus(e.message)}}
 setInterval(()=>{if($('workspaceDialog').open&&!document.hidden&&!workspaceDeleting&&$('workspaceEditor').hidden)loadWorkspace(true)},4000);
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&$('workspaceDialog').open&&!workspaceDeleting&&$('workspaceEditor').hidden)loadWorkspace(true)});
 function render(){
  const list=$('workspaceItems');list.replaceChildren();let filter=$('workspaceFilter').value;
  for(const it of items.filter(x=>filter==='all'||x.kind===filter)){
    const card=document.createElement('article');card.className='workspace-card';
    const heading=document.createElement('strong');heading.textContent=it.title;
    const meta=document.createElement('p');meta.className='fine';meta.textContent=kinds[it.kind]+(it.due?' • due '+it.due:'')+(it.kind==='task'?(it.done?' • Complete':' • Open'):'');
    const preview=document.createElement('p');preview.textContent=it.preview;
    const buttons=document.createElement('div');buttons.className='actions';
    function button(label,fn){const b=document.createElement('button');b.type='button';b.textContent=label;b.onclick=fn;buttons.append(b);return b}
    button('Edit / view',async()=>{try{let full=await ws('get',{id:it.id});editor(it.id,full)}catch(e){workspaceStatus(e.message)}});
    if(it.kind==='task')button(it.done?'Reopen':'✓ Complete',async()=>{try{await ws('toggle',{id:it.id,done:!it.done});await loadWorkspace()}catch(e){workspaceStatus(e.message)}});
    button('Copy',async()=>{try{const full=await ws('get',{id:it.id});copyText(full.title+'\n'+full.text)}catch(e){workspaceStatus(e.message)}});
    button('Delete',async()=>{if(workspaceDeleting)return;workspaceDeleting=true;try{if(!await confirmServerDelete(it.title,'workspace item'))return;await ws('delete',{id:it.id,confirm:true});if(editId===it.id){$('workspaceEditor').hidden=true;editId=null}await loadWorkspace();workspaceStatus('Workspace item deleted from this server.')}catch(e){workspaceStatus(e.message)}finally{workspaceDeleting=false}}).className='danger';
    card.append(heading,meta,preview,buttons);list.append(card);
  }
  if(!list.children.length){let p=document.createElement('p');p.className='fine';p.textContent='No items found. Add a memory, note, document or task.';list.append(p)}
 }
 function kindFields(){$('dueLabel').hidden=$('itemKind').value!=='task';$('fileLabel').hidden=$('itemKind').value!=='document';$('itemText').maxLength=$('itemKind').value==='document'?200000:12000}
 function editor(id,it={}){editId=id;$('workspaceEditor').hidden=false;$('editorHeading').textContent=id?'Edit workspace item':'New workspace item';$('itemKind').value=it.kind||($('workspaceFilter').value==='all'?'note':$('workspaceFilter').value);$('itemKind').disabled=!!id;$('itemTitle').value=it.title||'';$('itemText').value=it.text||'';$('itemDue').value=it.due||'';$('docFile').value='';kindFields();$('workspaceEditor').scrollIntoView({block:'nearest'})}
 $('workspaceOpen').onclick=()=>{$('workspaceDialog').showModal();loadWorkspace()};
 $('workspaceFilter').onchange=render;$('workspaceSearch').oninput=()=>loadWorkspace();$('newItem').onclick=()=>editor(null);$('itemKind').onchange=kindFields;$('cancelItem').onclick=()=>{$('workspaceEditor').hidden=true;editId=null};
 async function base64File(f){return new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(f)})}
 $('saveItem').onclick=async()=>{try{const kind=$('itemKind').value,b={id:editId,title:$('itemTitle').value,kind,text:$('itemText').value,due:$('itemDue').value};const f=$('docFile').files[0];if(kind==='document'&&f){if(!b.title)b.title=f.name;if(f.name.toLowerCase().endsWith('.pdf')){if(f.size>5000000)throw Error('PDF must be under 5 MB.');b.pdf=await base64File(f)}else{if(f.size>200000)throw Error('Text file must be under 200 KB.');b.text=await f.text()}}
 await ws('save',b);$('workspaceEditor').hidden=true;editId=null;await loadWorkspace();workspaceStatus('Saved locally.')}catch(e){workspaceStatus(e.message)}};
 $('backupWorkspace').onclick=async()=>{try{const data=await ws('list');let full=[];for(const i of data.items)full.push({id:i.id,...await ws('get',{id:i.id})});const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(full,null,2)],{type:'application/json'}));a.download='freddy-workspace-backup.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000);workspaceStatus('Private workspace export prepared.')}catch(e){workspaceStatus(e.message)}};
 function quoteInputs(){const get=id=>Number($(id).value);return{grams:get('qGrams'),kg:get('qKg'),waste:get('qWaste'),hours:get('qHours'),machine:get('qMachine'),labour:get('qLabour'),setup:get('qSetup'),shipping:get('qShipping'),margin:get('qMargin'),tax:get('qTax'),minimum:get('qMinimum')}}
 function quote(){const v=quoteInputs(),r=QuoteMath.calculate(v);const title=$('quoteName').value||'Print estimate';return {title:'Draft estimate: '+title,summary:[title,'CAD • Estimate only','Material: '+money(r.material),'Machine: '+money(r.machine),'Labour/design: '+money(v.labour),'Setup/finishing: '+money(v.setup),'Packaging/shipping: '+money(v.shipping),'Estimated cost: '+money(r.cost),'Estimated profit: '+money(r.profit),'Subtotal: '+money(r.subtotal),'Tax: '+money(r.tax),'Total: '+money(r.total)].join('\n'),r}}
 function renderQuote(){try{const q=quote();$('quoteResult').textContent=q.summary;$('quoteStatus').textContent=''}catch(e){$('quoteStatus').textContent=e.message}}
 $('quoteOpen').onclick=()=>{$('quoteDialog').showModal();renderQuote()};$('quoteDialog').addEventListener('input',renderQuote);$('copyQuote').onclick=()=>{try{copyText(quote().summary)}catch(e){$('quoteStatus').textContent=e.message}};
 $('saveQuote').onclick=async()=>{try{const q=quote();await ws('save',{kind:'note',title:q.title.slice(0,140),text:q.summary,due:''});$('quoteStatus').textContent='Draft quote saved in the workspace.'}catch(e){$('quoteStatus').textContent=e.message}};
 async function loadPhotos(){try{const r=await api('photo/library'),g=$('photoGallery');g.replaceChildren();if(!photoJob)$('photoStatus').textContent=r.installed?'Local SDXL installed. Photos remain private.':'Optional photo model not installed. Run Freddy Windows Setup (Full option). You can still import images.';$('makePhoto').disabled=photoJob||!r.installed;
 for(const p of r.photos){const card=document.createElement('article');card.className='photo-card';const img=document.createElement('img');img.src=p.url;img.loading='lazy';img.alt=p.title;const title=document.createElement('p');title.textContent=p.title;const buttons=document.createElement('div');buttons.className='actions';const dl=document.createElement('button');dl.type='button';dl.textContent='Download';dl.onclick=async()=>{try{let name='freddy-'+p.id;if(desktopMode&&window.pywebview?.api?.save_video){await window.pywebview.api.save_video(p.url,name);return}let r=await fetch(p.url);if(!r.ok)throw Error('Download failed');let a=document.createElement('a');a.href=URL.createObjectURL(await r.blob());a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(a.href),60000)}catch(e){$('photoStatus').textContent=e.message}};
 const del=document.createElement('button');del.type='button';del.className='danger';del.textContent='Delete';del.onclick=async()=>{if(confirm('Permanently delete this photo?')){try{await api('photo/delete',{id:p.id,confirm:true});await loadPhotos()}catch(e){$('photoStatus').textContent=e.message}}};buttons.append(dl,del);card.append(img,title,buttons);g.append(card)}
 }catch(e){$('photoStatus').textContent=e.message}}
 $('photoOpen').onclick=()=>{if(window.wakeActive?.())window.stopWake?.('Hands-free paused for photo maker.');$('photoDialog').showModal();loadPhotos()};$('photoRefresh').onclick=loadPhotos;
 $('photoFile').onchange=async()=>{try{let f=$('photoFile').files[0];if(!f)return;if(f.size>8000000)throw Error('Image must be under 8 MB.');await api('photo/import',{title:f.name.slice(0,120),data:await base64File(f)});await loadPhotos()}catch(e){$('photoStatus').textContent=e.message}finally{$('photoFile').value=''}};
 $('makePhoto').onclick=async()=>{if(photoJob||busy)return;let prompt=$('photoPrompt').value.trim();if(!prompt)return;photoJob=true;setBusy(true);$('makePhoto').disabled=true;$('photoStatus').textContent='Generating local image…';
 try{const j=await api('photo/start',{prompt,negative:$('photoNegative').value,size:$('photoSize').value,steps:Number($('photoSteps').value)});while(true){await new Promise(r=>setTimeout(r,2500));const v=await api('photo/status',{id:j.id});if(v.status==='complete'){$('photoPreview').src=v.url;$('photoPreview').hidden=false;$('photoStatus').textContent='Image ready. Seed '+v.seed;break}if(v.status==='failed')throw Error(v.error);$('photoStatus').textContent='Generating locally on your GPU…'}}
 catch(e){$('photoStatus').textContent=e.message}finally{photoJob=false;setBusy(false);$('makePhoto').disabled=false;const message=$('photoStatus').textContent;await loadPhotos();$('photoStatus').textContent=message}};
}
