"""Optional local Wan 2.1 T2V GPU job. No downloads during inference."""
import os,sys
from pathlib import Path
os.environ["HF_HUB_OFFLINE"]="1";os.environ["TRANSFORMERS_OFFLINE"]="1"
import torch
from diffusers import WanPipeline
from diffusers.utils import export_to_video
if not torch.cuda.is_available():raise SystemExit("CUDA unavailable. Check NVIDIA driver and PyTorch installation.")
free,total=torch.cuda.mem_get_info()
if free<10*1024**3:raise SystemExit("Free at least 10 GiB of GPU memory, then retry.")
model=Path(os.environ.get("LOCALAI_DATA",str(Path.home()/".localai")))/"wan"
prompt=Path(sys.argv[1]).read_text()
pipe=WanPipeline.from_pretrained(str(model),torch_dtype=torch.bfloat16,local_files_only=True)
pipe.enable_model_cpu_offload()
frames=pipe(prompt=prompt,height=480,width=832,num_frames=33,num_inference_steps=25,guidance_scale=5.0).frames[0]
export_to_video(frames,sys.argv[2],fps=16)
