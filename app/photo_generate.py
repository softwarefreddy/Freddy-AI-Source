"""Local SDXL still-image generator; no cloud API or inference downloads."""
import os,sys,json
from pathlib import Path
os.environ["HF_HUB_OFFLINE"]="1";os.environ["TRANSFORMERS_OFFLINE"]="1"
import torch
from diffusers import StableDiffusionXLPipeline
if not torch.cuda.is_available():raise SystemExit("CUDA is unavailable.")
free,_=torch.cuda.mem_get_info()
if free<6*1024**3:raise SystemExit("Free at least 6 GiB of GPU memory.")
args=json.loads(Path(sys.argv[1]).read_text())
p=StableDiffusionXLPipeline.from_pretrained(str(Path(os.environ.get("LOCALAI_DATA",str(Path.home()/".localai")))/"sdxl"),torch_dtype=torch.float16,variant="fp16",use_safetensors=True,local_files_only=True)
p.enable_model_cpu_offload()
generator=torch.Generator(device="cpu").manual_seed(args["seed"])
img=p(prompt=args["prompt"],negative_prompt=args["negative"],width=args["width"],height=args["height"],num_inference_steps=args["steps"],generator=generator).images[0]
img.save(sys.argv[2])
