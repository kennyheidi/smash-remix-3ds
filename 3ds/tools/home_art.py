"""Prepare the HOME Menu icon and banner for the 3DS package.

Uses the original cartridge label and logo when tools/fetch_home_art.py could
fetch them, and generated artwork otherwise. The unlocked profile's icon
carries an "ALL" badge so the two titles are easy to tell apart.

HOME Menu banner: 256x128 RGB PNG. Banner audio: 16-bit PCM WAV, stereo,
32000 Hz, at most 3 seconds (bannertool encodes DSP ADPCM)."""
import array
import hashlib
import wave
from PIL import Image,ImageDraw,ImageFont,ImageOps,ImageFilter
from build import ROOT
from fetch_home_art import ART
BANNER_IMAGE=ROOT/'art/home-menu/smash-remix-banner.jpg'
ICON_IMAGE=ROOT/'art/home-menu/smash-remix-sr-icon.png'
COVER_ICON=ROOT/'art/home-menu/smash-remix-icon.jpg'
BANNER_WAV=ROOT/'art/home-menu/smash-hit.wav'
BANNER_SIZE=(256,128)
BANNER_RATE=32000
BANNER_MAX_SEC=3.0
def available(name):
    path=ROOT/'art/home-menu'/name
    digest=next(d for n,_,d in ART if n==name)
    return path if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()==digest else None
def font(size):
    for name in ('arialbd.ttf','DejaVuSans-Bold.ttf'):
        try:return ImageFont.truetype(name,size)
        except OSError:pass
    return ImageFont.load_default()
def generated_icon():
    icon=Image.new('RGB',(48,48),(200,32,32));d=ImageDraw.Draw(icon)
    d.ellipse((6,6,41,41),outline=(255,255,255),width=4);d.line((24,4,24,44),fill=(255,255,255),width=4)
    d.line((4,26,44,26),fill=(200,32,32),width=5)
    return icon
def _fit_banner_wav(src,dst):
    """Write a HOME-Menu-safe WAV: 16-bit stereo 32000 Hz, 3 seconds max."""
    max_frames=int(BANNER_RATE*BANNER_MAX_SEC)
    if src.exists():
        with wave.open(str(src),'rb') as inp:
            nch,sw,fr,n=inp.getnchannels(),inp.getsampwidth(),inp.getframerate(),inp.getnframes()
            raw=inp.readframes(n)
        samples=array.array('h')
        if sw==2:
            samples.frombytes(raw)
            if nch==1:
                samples=array.array('h',[s for s in samples for _ in (0,1)])
            elif nch>2:
                samples=array.array('h',[s for i,s in enumerate(samples) if i%nch<2])
            if fr!=BANNER_RATE and len(samples)>=2:
                n_in=len(samples)//2
                n_out=max(1,int(round(n_in*BANNER_RATE/fr)))
                out=array.array('h')
                last=max(1,n_in-1)
                for i in range(n_out):
                    x=i*last/max(1,n_out-1)
                    j=int(x);t=x-j;j2=min(j+1,n_in-1)
                    for c in range(2):
                        a=samples[j*2+c];b=samples[j2*2+c]
                        out.append(int(a+(b-a)*t))
                samples=out
            samples=samples[:max_frames*2]
            with wave.open(str(dst),'wb') as out:
                out.setparams((2,2,BANNER_RATE,len(samples)//2,'NONE','not compressed'))
                out.writeframes(samples.tobytes())
            return
    with wave.open(str(dst),'wb') as wav:
        wav.setparams((2,2,BANNER_RATE,0,'NONE','not compressed'))
        wav.writeframes(bytes(BANNER_RATE*4))
def badge(icon):
    d=ImageDraw.Draw(icon)
    d.rounded_rectangle((20,34,47,47),radius=3,fill=(250,196,30),outline=(60,40,0))
    d.text((33.5,41),'ALL',fill=(40,24,0),font=font(10),anchor='mm')
    return icon
def sr_icon():
    """Fit the SR starburst into the 48x48 HOME icon, keeping its white field."""
    src=Image.open(ICON_IMAGE).convert('RGBA')
    px=src.load(); w,h=src.size
    minx,miny,maxx,maxy=w,h,0,0
    for y in range(h):
        for x in range(w):
            r,g,b,a=px[x,y]
            if a>8 and not (r>245 and g>245 and b>245):
                minx=min(minx,x); miny=min(miny,y); maxx=max(maxx,x); maxy=max(maxy,y)
    pad=8
    crop=src.crop((max(0,minx-pad),max(0,miny-pad),min(w,maxx+1+pad),min(h,maxy+1+pad)))
    side=max(crop.size)
    canvas=Image.new('RGB',(side,side),(255,255,255))
    canvas.paste(crop.convert('RGB'),((side-crop.size[0])//2,(side-crop.size[1])//2))
    icon=canvas.resize((48,48),Image.Resampling.LANCZOS)
    return icon.filter(ImageFilter.UnsharpMask(radius=.4,percent=80,threshold=2))
def prepare(dst,profile='fresh'):
    # Prefer the SR starburst. Fall back to the cover art, then the cartridge label.
    if ICON_IMAGE.exists():
        icon=sr_icon()
    elif COVER_ICON.exists() or BANNER_IMAGE.exists():
        art=COVER_ICON if COVER_ICON.exists() else BANNER_IMAGE
        icon=ImageOps.fit(Image.open(art).convert('RGB'),(48,48),Image.Resampling.LANCZOS,centering=(.5,.5))
        icon=icon.filter(ImageFilter.UnsharpMask(radius=.55,percent=110,threshold=3))
    else:
        cartridge=available('cartridge.jpg')
        if cartridge:
            # Isolate the printed label from the photographed gray cartridge shell.
            label=Image.open(cartridge).convert('RGB').crop((307,83,883,741))
            icon=ImageOps.fit(label,(48,48),Image.Resampling.LANCZOS,centering=(.5,.20))
            icon=icon.filter(ImageFilter.UnsharpMask(radius=.55,percent=110,threshold=3))
        else:icon=generated_icon()
    if profile=='unlocked':icon=badge(icon)
    icon.save(dst/'icon.png')
    if BANNER_IMAGE.exists():
        # Pin the crop to the top of the square label so SUPER SMASH BROS. is not
        # clipped; y=0.45 / 0.12 still took a window too far down.
        banner=ImageOps.fit(Image.open(BANNER_IMAGE).convert('RGB'),BANNER_SIZE,Image.Resampling.LANCZOS,centering=(.5,.0))
    else:
        # Title on a quiet warm paper background.
        banner=Image.new('RGB',BANNER_SIZE);px=banner.load()
        for y in range(128):
            for x in range(256):
                shade=int(12*((x-128)**2/16384+(y-64)**2/4096))
                px[x,y]=(max(0,238-shade),max(0,227-shade),max(0,203-shade))
        d=ImageDraw.Draw(banner)
        d.text((128,38),'SMASH',fill=(160,24,24),font=font(36),anchor='mm')
        d.text((128,80),'REMIX',fill=(32,32,48),font=font(36),anchor='mm')
    if profile=='unlocked':
        ImageDraw.Draw(banner).text((128,118),'ALL UNLOCKED',fill=(120,80,0),font=font(12),anchor='mm')
    banner.save(dst/'banner.png')
    _fit_banner_wav(BANNER_WAV,dst/'banner.wav')
if __name__=='__main__':
    from build import OUT
    prepare(OUT/'package')
