import numpy as np,glob,os,sys,wave
from faster_whisper import WhisperModel
m=WhisperModel('base.en',device='cpu',compute_type='int8',cpu_threads=2,download_root='@WORKSPACE@/gex/asr/models')
with open('@WORKSPACE@/gex/voices.txt','w') as f:
    for p in sorted(glob.glob('@WORKSPACE@/gex/voices/*.wav')):
        w=wave.open(p);d=w.getnframes()/w.getframerate()
        s,_=m.transcribe(np.interp(np.arange(int(d*16000))/16000,np.arange(w.getnframes())/w.getframerate(),np.frombuffer(w.readframes(w.getnframes()),'<i2')/32768).astype('f4'),beam_size=1,language='en',condition_on_previous_text=False)
        s=list(s)
        f.write('%s %.2f %.2f %s\n'%(os.path.basename(p)[:-4],d,s[0].no_speech_prob if s else 1,' '.join(x.text.strip() for x in s)));f.flush()
