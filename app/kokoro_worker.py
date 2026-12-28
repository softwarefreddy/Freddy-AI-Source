"""Isolated CPU Kokoro speech worker. All inference uses local, checksum-verified model files."""
import json,os,sys,wave
from pathlib import Path
import numpy as np
os.environ['ONNX_PROVIDER']='CPUExecutionProvider'
os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
import onnxruntime
onnxruntime.disable_telemetry_events()
from kokoro_onnx import Kokoro
from kokoro_pack import BLENDS,VOICES

def main():
 root=Path(sys.argv[1]);req=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'));output=Path(sys.argv[3]);voice=req['voice'];speed=float(req['speed']);text=req['text'];lang='en-gb' if voice.startswith('b') else 'en-us'
 if not (0.75<=speed<=1.30) or not isinstance(text,str) or not text.strip() or len(text)>6000:raise ValueError('Invalid speech request')
 k=Kokoro(str(root/'kokoro-v1.0.onnx'),str(root/'voices-v1.0.bin'))
 # The existing local model accepts a bundled style key or a blended style
 # vector. Never load a user-supplied speaker embedding, celebrity recording or URL.
 if 'kokoro:'+voice not in VOICES:raise ValueError('Unknown local voice')
 if voice in BLENDS:
  a,b,weight,scale,lang,_=BLENDS[voice]
  voice=k.get_voice_style(a)*weight+k.get_voice_style(b)*(1-weight)
  speed=max(.75,min(1.30,speed*scale))
 samples,rate=k.create(text,voice=voice,speed=speed,lang=lang)
 pcm=(np.clip(np.nan_to_num(samples),-1,1)*32767).astype('<i2').reshape(-1)
 if len(pcm)<100 or not np.any(pcm):raise RuntimeError('Voice returned silence')
 with wave.open(str(output),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(int(rate));w.writeframes(pcm.tobytes())
if __name__=='__main__':main()
