"""Bounded local Piper synthesis child for linked Stream Studio speech."""
import io,os,re,sys,wave
from pathlib import Path
MAX=5*1024*1024
class Limited(io.BytesIO):
    def write(self,data):
        if self.tell()+len(data)>MAX:raise ValueError('Audio exceeds 5 MiB.')
        return super().write(data)
def main():
    if len(sys.argv)!=3:raise ValueError('Invalid voice worker arguments.')
    data=Path(sys.argv[1]).resolve();voice=sys.argv[2]
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',voice) or '..' in voice:raise ValueError('Invalid installed voice.')
    folder=(data/'piper').resolve();model=folder/(voice+'.onnx');config=folder/(voice+'.onnx.json')
    if not model.is_file() or not config.is_file() or model.resolve().parent!=folder or config.resolve().parent!=folder:raise ValueError('Installed Piper voice missing.')
    text=sys.stdin.buffer.read(10000).decode('utf-8')
    if not text.strip() or len(text)>1800:raise ValueError('Invalid speech length.')
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    try:from piper_tts import PiperVoice
    except ImportError:from piper import PiperVoice
    engine=PiperVoice.load(str(model));buf=Limited()
    with wave.open(buf,'wb') as output:engine.synthesize_wav(text,output)
    raw=buf.getvalue()
    if not raw.startswith(b'RIFF') or len(raw)>MAX:raise ValueError('Invalid generated audio.')
    sys.stdout.buffer.write(raw);sys.stdout.buffer.flush()
if __name__=='__main__':main()
