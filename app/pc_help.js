'use strict';
(()=>{const d=$('pcHelpDialog'),statusNode=$('pcHelpStatus'),out=$('pcHelpDiagnostics'),plan=$('pcHelpPlan'),select=$('pcHelpAction');let catalog=[];
 function showReport(r){out.textContent=JSON.stringify(r,null,2)}
 function renderAction(){const a=catalog.find(x=>x.key===select.value);$('pcHelpActionDescription').textContent=a?.description||'';$('pcHelpRun').disabled=!a}
 async function list(){const r=await api('pchelp/list');catalog=r.actions;let old=select.value;select.replaceChildren(new Option('Choose an action',''));for(const a of catalog)select.append(new Option(a.title,a.key));if(catalog.some(a=>a.key===old))select.value=old;renderAction();$('pcHelpHistory').textContent=r.recent.map(x=>`${x.time} • ${x.action}: ${x.result}`).join('\n')||'No approved actions yet.'}
 window.openPCProblem=async(issue='')=>{if(!d.open)d.showModal();if(issue)$('pcHelpProblem').value=issue;await list();if(issue)$('pcHelpAsk').click();};
 $('pcHelpOpen').onclick=async()=>{d.showModal();try{await list();statusNode.textContent='Ready. Describe your issue or run diagnostics.'}catch(e){statusNode.textContent=e.message}};
 select.onchange=renderAction;
 function buttons(disabled){for(const i of ['pcHelpCheck','pcHelpAsk','pcHelpRun'])$(i).disabled=disabled;if(!disabled)renderAction()}
 $('pcHelpCheck').onclick=async()=>{buttons(true);statusNode.textContent='Checking Windows hardware, audio, network and services…';try{const r=await api('pchelp/diagnose');showReport(r.diagnostics);statusNode.textContent='Diagnostics collected locally.'}catch(e){statusNode.textContent=e.message}finally{buttons(false)}};
 $('pcHelpAsk').onclick=async()=>{buttons(true);statusNode.textContent='Freddy is checking your PC and suggesting a fix…';try{const r=await api('pchelp/advice',{problem:$('pcHelpProblem').value});showReport(r.diagnostics);plan.textContent=r.summary;select.value=r.action||'';renderAction();statusNode.textContent='Review the advice before approving any action.'}catch(e){statusNode.textContent=e.message}finally{buttons(false)}};
 $('pcHelpRun').onclick=async()=>{const a=catalog.find(x=>x.key===select.value);if(!a||!confirm('Approve this exact action?\n'+a.title+'\n'+a.description))return;buttons(true);statusNode.textContent='Running approved action…';try{const r=await api('pchelp/execute',{key:a.key,confirm:true});statusNode.textContent=r.result;await list()}catch(e){statusNode.textContent=e.message}finally{buttons(false)}};
})();
