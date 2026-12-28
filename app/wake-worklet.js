class WakeCapture extends AudioWorkletProcessor {
  constructor(){super();this.buffer=new Float32Array(4096);this.pos=0}
  process(inputs){const s=inputs[0]?.[0];if(s)for(const v of s){this.buffer[this.pos++]=v;if(this.pos===this.buffer.length){const out=this.buffer;this.port.postMessage(out,[out.buffer]);this.buffer=new Float32Array(4096);this.pos=0}}return true}
}
registerProcessor('wake-capture',WakeCapture);
