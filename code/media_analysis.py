"""Local measurements only. Do not infer depicted objects or causal lift from color."""
from functools import lru_cache
from io import BytesIO
import subprocess
from PIL import Image,ImageOps,ImageStat
import imageio_ffmpeg

@lru_cache(maxsize=512)
def measure(path,ms):
    if path.suffix.lower()=='.mp4':
        result=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-loglevel','error','-ss',str(ms/1000),
            '-i',str(path),'-frames:v','1','-f','image2pipe','-vcodec','png','-'],
            capture_output=True,timeout=20)
        if not result.stdout: return None
        source=BytesIO(result.stdout)
    else:
        source=path
    with Image.open(source) as im:
        width,height=im.size
        thumb=ImageOps.grayscale(im.resize((96,96)))
        zones=[ImageStat.Stat(thumb.crop((0,y,96,y+32))).mean[0] for y in (0,32,64)]
        return dict(width=width,height=height,frame_ms=ms,gray_levels=[round(i,1) for i in zones])
