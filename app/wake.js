'use strict';
const WakeUtil={
  normalize:s=>s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9 ]/g,' ').replace(/\s+/g,' ').trim().replace(/\bfreddie\b/g,'freddy'),
  match(text,phrase){return (' '+this.normalize(text)+' ').includes(' '+this.normalize(phrase)+' ')},
  afterPhrase(text,phrase){
    const wanted=this.normalize(phrase).split(' ').filter(Boolean), words=[...text.matchAll(/[A-Za-z0-9]+/g)];
    for(let i=0;i<=words.length-wanted.length;i++)if(wanted.every((w,k)=>this.normalize(words[i+k][0])===w)){
      let end=words[i+wanted.length-1].index+words[i+wanted.length-1][0].length;
      return text.slice(end).replace(/^[\s,!.:;?–-]+/,'').trim();
    }
    return '';
  },
  wav(chunks,rate){
    const n=chunks.reduce((a,c)=>a+c.length,0), a=new ArrayBuffer(44+n*2),v=new DataView(a);
    const tag=(off,s)=>{for(let i=0;i<s.length;i++)v.setUint8(off+i,s.charCodeAt(i))};
    tag(0,'RIFF');v.setUint32(4,36+n*2,true);tag(8,'WAVE');tag(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,rate,true);v.setUint32(28,rate*2,true);v.setUint16(32,2,true);v.setUint16(34,16,true);tag(36,'data');v.setUint32(40,n*2,true);
    let pos=44;for(const c of chunks)for(const x of c){v.setInt16(pos,Math.max(-1,Math.min(1,x))*32767,true);pos+=2}
    return new Blob([a],{type:'audio/wav'})
  }
};
if(typeof module!=='undefined')module.exports=WakeUtil;
if(typeof document!=='undefined'){
  let stream=null,ctx=null,source=null,processor=null,silent=null,chunks=[],samples=0,checking=false,armed=false,phase='sleep',epoch=0,lastCheck=0,lastVoice=0,captureStart=0,initialRequest='',noiseFloor=.002,starting=false,retryTap=null;
  const autoKey='freddy-browser-auto-wake';
  function autoWanted(){try{return localStorage.getItem(autoKey)!=='0'}catch{return $('autoWake').checked}}
  function saveAuto(value){$('autoWake').checked=value;try{localStorage.setItem(autoKey,value?'1':'0')}catch{}}
  $('autoWake').checked=autoWanted();
  window.wakeActive=()=>armed;
  const modes={sleep:['Standby','Microphone off. Enable hands-free mode to wake Freddy.'],armed:['Awaiting wake phrase','Listening privately for your wake phrase.'],listening:['Listening','Speak your request now.'],thinking:['Thinking','Processing locally on your server.'],speaking:['Speaking','Freddy is reading the answer aloud.']};
  function mode(m,detail){document.body.dataset.mode=m;$('stateTitle').textContent=modes[m][0];$('stateDetail').textContent=detail||modes[m][1]}
  window.voiceMode=mode;
  window.restMode=()=>mode(armed?'armed':'sleep');
  function clear(){chunks=[];samples=0}
  function heard(t){$('lastHeard').textContent=t}
  function micMeter(energy){const n=Math.max(0,Math.min(100,Math.round((20*Math.log10(Math.max(energy,0.00001))+70)*100/60)));$('micLevel').value=n;$('micPercent').textContent=n+'%'}
  function awaken(prefix=''){if(!armed||busy||phase==='listening'||phase==='processing')return;phase='listening';initialRequest=typeof prefix==='string'?prefix.trim():'';clear();captureStart=Date.now();lastVoice=0;mode('listening');beep();status('Freddy is awake. Speak your request.');heard('Ready for your command.')}
  $('wakeNow').onclick=awaken;
  function stop(reason){epoch++;armed=false;phase='sleep';checking=false;clear();try{processor?.disconnect();source?.disconnect();silent?.disconnect();ctx?.close()}catch{}stream?.getTracks().forEach(t=>t.stop());stream=ctx=source=processor=silent=null;$('wakeToggle').textContent='◉ Enable hands-free';$('wakeToggle').setAttribute('aria-pressed','false');mode('sleep',reason);micMeter(0);heard('Microphone off');$('wakeNow').disabled=true;controls()}
  window.stopWake=stop;
  async function start(automatic=false){
    if(starting||armed||window.pywebview||desktopMode)return;

    if(!state?.voice){status('Install offline voice: Freddy Windows Setup');return}
    if(!window.isSecureContext||!navigator.mediaDevices){status('Trust your server CA and reload HTTPS. Microphone is not available on this connection.');return}
    if(busy||recorder?.state==='recording')return;
    if(automatic){
      if(!autoWanted())return;
      try{
        const permission=await navigator.permissions.query({name:'microphone'});
        if(permission.state!=='granted'){status('Allow microphone access once using Enable hands-free. Auto-wake is on.');return}
      }catch{status('Browser requires a one-time microphone permission. Click Enable hands-free.');return}
    }else{
      if(!confirm('Enable local microphone listening? Short speech clips are sent only to your Linux server. You can disable automatic listening any time.'))return;
    }
    const mine=++epoch;starting=true;$('wakeToggle').disabled=true;
    try{
      stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,channelCount:1}});
      if(mine!==epoch){stream.getTracks().forEach(t=>t.stop());return}
      ctx=new AudioContext();
      await Promise.race([ctx.resume(),new Promise((_,reject)=>setTimeout(()=>reject(Error('Browser requires interaction to start audio.')),2500))]);
      if(ctx.state!=='running')throw Error('Browser requires interaction to start audio.');
      await ctx.audioWorklet.addModule('/wake-worklet.js');
      source=ctx.createMediaStreamSource(stream);processor=new AudioWorkletNode(ctx,'wake-capture');silent=ctx.createGain();silent.gain.value=0;source.connect(processor);processor.connect(silent);silent.connect(ctx.destination);
      processor.port.onmessage=e=>onAudio(e.data);stream.getTracks().forEach(t=>t.onended=()=>stop('Microphone disconnected.'));
      armed=true;phase='armed';clear();lastCheck=Date.now();$('wakeToggle').textContent='■ Disable hands-free';$('wakeToggle').setAttribute('aria-pressed','true');if(state.tts)$('autovoice').checked=true;mode('armed');$('wakeNow').disabled=false;heard('Mic connected: '+(stream.getAudioTracks()[0]?.label||'default device'));controls();status('');
    }catch(e){
      stop();status('Microphone setup: '+e.message);
      if(automatic && autoWanted() && /interaction/i.test(e.message)){
        status('Your browser needs one click to unlock audio. Click anywhere in Freddy to start automatic listening.');
        if(retryTap)document.removeEventListener('pointerdown',retryTap);
        retryTap=ev=>{document.removeEventListener('pointerdown',retryTap);retryTap=null;if(autoWanted()&&!ev.target.closest('#wakeToggle,#autoWake'))start(true)};
        document.addEventListener('pointerdown',retryTap,{once:true});
      }
    }finally{starting=false;$('wakeToggle').disabled=false}
  }
  function beep(){try{const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=740;g.gain.value=.045;o.connect(g);g.connect(ctx.destination);o.start();o.stop(ctx.currentTime+.13)}catch{}}
  async function speech(data,rate,wake=false){const blob=WakeUtil.wav(data,rate);let encoded=await new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result.split(',')[1]);r.onerror=reject;r.readAsDataURL(blob)});return (await api('transcribe',{audio:encoded,wake})).text||''}
  function onAudio(data){
    if(!armed||!ctx)return;
    if(busy||(!$('audio').paused&&!$('audio').ended)){clear();return}
    const now=Date.now(),rate=ctx.sampleRate,energy=Math.sqrt(data.reduce((a,x)=>a+x*x,0)/data.length);
    micMeter(energy);
    if(phase==='armed'){
      noiseFloor=energy<noiseFloor?.85*noiseFloor+.15*energy:Math.min(.025,.995*noiseFloor+.005*energy);
      chunks.push(data);samples+=data.length;while(samples>rate*6&&chunks.length>1)samples-=chunks.shift().length;
      if(energy>.002)lastVoice=now;
      if(!checking&&now-lastCheck>2200&&samples>rate*2.8&&now-lastVoice<4500){lastCheck=now;detect(chunks.slice(),rate,epoch)}
    }else if(phase==='listening'){
      if(now-captureStart<250)return;
      chunks.push(data);samples+=data.length;if(energy>Math.max(.0025,noiseFloor*1.65))lastVoice=now;
      if(!checking&&((now-captureStart>1700&&lastVoice>=captureStart&&now-lastVoice>1300)||(initialRequest&&now-captureStart>1600&&lastVoice<captureStart)||now-captureStart>10000)){finish(chunks.slice(),rate,epoch);clear()}
    }
  }
  async function detect(data,rate,mine){
    checking=true;
    try{const words=await speech(data,rate,true);if(armed&&mine===epoch&&!busy&&phase==='armed'){heard(words.trim()?'Last heard: '+words.trim().slice(0,120):'No speech recognized; check the mic level.');if(WakeUtil.match(words,state.profile.wake))awaken(WakeUtil.afterPhrase(words,state.profile.wake))}}catch(e){if(mine===epoch&&!busy){stop('Voice detection stopped.');status(e.message)}}finally{if(mine===epoch)checking=false}
  }
  async function finish(data,rate,mine){
    checking=true;phase='processing';mode('thinking','Transcribing your request privately.');
    try{const words=(initialRequest&&lastVoice<captureStart)?'':await speech(data,rate);if(!armed||mine!==epoch)return;const text=[initialRequest,words.trim()].filter(Boolean).join(' ').trim();
      if(text){heard('Request: '+text.slice(0,150));if($('autosend').checked){const sent=await send(text);if(!sent&&!$('prompt').value.trim())$('prompt').value=text;}else{$('prompt').value+=($('prompt').value?' ':'')+text;status('Voice request ready. Review and send.')}}
      else status('No request heard. Say your wake phrase again.');
    }catch(e){if(mine===epoch)status(e.message)}finally{if(mine===epoch){checking=false;phase='armed';initialRequest='';clear();if($('audio').paused)mode('armed')}}
  }
  $('wakeToggle').onclick=()=>{if(armed){saveAuto(false);stop('Microphone off. Automatic wake disabled.')}else start(false)};
  $('autoWake').onchange=()=>{saveAuto($('autoWake').checked);if(!$('autoWake').checked){if(retryTap)document.removeEventListener('pointerdown',retryTap);stop('Automatic wake disabled.')}else if(!armed)start(false)};
  window.autoWakeOnPageLoad=()=>{if(state?.voice&&autoWanted()&&!desktopMode&&!window.pywebview)start(true)};
  window.addEventListener('pagehide',()=>stop());
}
