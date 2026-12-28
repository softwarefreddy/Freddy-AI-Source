"""Run directly on Windows at end of setup. Fail with a clear logfile before claiming success."""
import os,sys,io,wave,subprocess
from pathlib import Path
import webview, vosk, sounddevice, faster_whisper, pypdf, imageio_ffmpeg
from piper import PiperVoice
import server,pc_help,kokoro_pack,facebook_live,music_studio,update_center,seo_audit,performance,workspace
assert server.ROOT.joinpath("seo_ui.js").is_file()
assert seo_audit.MAX_PAGES==100
assert 'confirmServerDelete' in server.ROOT.joinpath("app.js").read_text(encoding="utf-8")
assert update_center.UpdateCentre(server.ROOT,server.DATA,"windows").status()["revision"]>=18
assert (server.ROOT/"song_ui.js").is_file() and (server.ROOT/"tiktok_ui.js").is_file()
if len(sys.argv)>1 and sys.argv[1]=="chat-only":
    print("Freddy desktop imports and current app revision are verified.",flush=True);sys.exit(0)
root=Path(os.environ['LOCALAI_DATA'])
for item in ('vosk-model-small-en-us-0.15/conf/model.conf','whisper/model.bin','whisper/tokenizer.json','piper/en_GB-alan-medium.onnx','piper/en_GB-alan-medium.onnx.json','piper/en_US-joe-medium.onnx','piper/en_US-joe-medium.onnx.json'):
    if not (root/item).is_file():raise RuntimeError('Missing required local asset: '+item)
# Synthesize a real short speech sample without a microphone or speaker.
for name in ('en_GB-alan-medium','en_US-joe-medium'):
    v=PiperVoice.load(str(root/'piper'/(name+'.onnx')))
    b=io.BytesIO()
    with wave.open(b,'wb') as w:v.synthesize_wav('Freddy is ready.',w)
    with wave.open(io.BytesIO(b.getvalue()),'rb') as w:
        assert w.getnframes()>0, 'Neural voice returned no audio'
from faster_whisper import WhisperModel
model=WhisperModel(str(root/'whisper'),device='cpu',compute_type='int8',local_files_only=True)
from vosk import Model
wake=Model(str(root/'vosk-model-small-en-us-0.15'))
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-version'],check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),capture_output=True)
if len(sys.argv)>1 and sys.argv[1]=='full':
    import torch,diffusers,transformers,accelerate
    for item in ('sdxl/model_index.json','wan/model_index.json'):
        if not (root/item).is_file():raise RuntimeError('Missing media model: '+item)
    print('CUDA detected:',torch.cuda.is_available(),flush=True)
print('Freddy install self-check passed: GUI imports, speech synthesis, media encoder and local assets.',flush=True)
