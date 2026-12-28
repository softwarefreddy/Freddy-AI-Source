"""Local narrated MP4 renderer. No external media or online services."""
import base64,json,subprocess,tempfile,textwrap,os,sys
from pathlib import Path

def render_narrated(scenes, audio_fn, target):
    from PIL import Image, ImageDraw, ImageFont
    font="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    normal="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    if sys.platform=="win32":
        font=str(Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/"arialbd.ttf")
        normal=str(Path(os.environ.get("WINDIR","C:/Windows"))/"Fonts"/"arial.ttf")
    ffmpeg=os.environ.get("FREDDY_FFMPEG","ffmpeg")
    def run(args):subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-y"]+args,check=True,capture_output=True,timeout=300,**({"creationflags":subprocess.CREATE_NO_WINDOW} if sys.platform=="win32" else {}))
    with tempfile.TemporaryDirectory(dir=target.parent) as d:
        d=Path(d);parts=[]
        for i,scene in enumerate(scenes):
            pic=d/f"{i}.png";wav=d/f"{i}.wav";clip=d/f"{i}.mp4"
            title=scene["title"][:90];narration=scene["narration"][:300]
            im=Image.new("RGB",(1280,720),(7,15,32));draw=ImageDraw.Draw(im)
            for y in range(720):
                draw.line((0,y,1280,y),fill=(7+int(y/40),15+int(y/20),32+int(y/16)))
            for x in range(0,1280,64):draw.line((x,0,x,720),fill=(22,40,64),width=1)
            for y in range(0,720,64):draw.line((0,y,1280,y),fill=(22,40,64),width=1)
            draw.rounded_rectangle((65,70,1215,650),radius=35,fill=(12,27,48),outline=(66,180,212),width=3)
            draw.rectangle((110,130,1160,140),fill=(80,232,210));draw.text((110,165),f"FREDDY  /  SCENE {i+1:02d}",font=ImageFont.truetype(normal,23),fill=(98,216,248))
            draw.multiline_text((110,228),textwrap.fill(title,31),font=ImageFont.truetype(font,53),fill=(240,250,255),spacing=10)
            draw.multiline_text((112,490),textwrap.fill(narration,72)[:240],font=ImageFont.truetype(normal,23),fill=(178,205,224),spacing=7)
            im.save(pic)
            wav.write_bytes(base64.b64decode(audio_fn(narration)))
            run(["-loop","1","-framerate","24","-i",str(pic),"-i",str(wav),"-vf","zoompan=z='min(zoom+0.0004,1.08)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s=1280x720:fps=24","-c:v","libx264","-preset","fast","-pix_fmt","yuv420p","-c:a","aac","-ar","44100","-ac","1","-shortest",str(clip)])
            parts.append(clip.name)
        listing=d/"list.txt";listing.write_text("".join("file '"+x+"'\n" for x in parts))
        run(["-f","concat","-safe","1","-i",str(listing),"-c","copy","-movflags","+faststart",str(target)])
