"""Local vowel-only PCM processing. No TTS or speech recognition."""
from array import array
import math
import subprocess


def correct_vowel(pcm, sr, a, b, duration_factor, gain_db, pitch_semitones):
    if not (0 <= a < b <= len(pcm)//2 and sr*.06 <= b-a <= sr*1.5):
        raise ValueError('invalid_vowel_bounds')
    if not (0.65 <= duration_factor <= 1.8 and -6 <= gain_db <= 6 and -3 <= pitch_semitones <= 3):
        raise ValueError('invalid_prosody_parameters')
    original = array('h', pcm[a*2:b*2])
    if duration_factor != 1 or pitch_semitones != 0:
        pitch = 2 ** (pitch_semitones/12)
        af = (f'rubberband=tempo={1/duration_factor:.8f}:pitch={pitch:.8f}'
              ':formant=preserved:window=short:transients=smooth:pitchq=quality')
        try:
            p = subprocess.run(['ffmpeg','-hide_banner','-v','error','-f','s16le','-ar',str(sr),'-ac','1',
                '-i','pipe:0','-af',af,'-f','s16le','pipe:1'],input=original.tobytes(),capture_output=True,timeout=20)
        except (OSError,subprocess.TimeoutExpired) as e:
            raise ValueError('prosody_ffmpeg_unavailable') from e
        if p.returncode:
            print('PROSODY FFMPEG:',p.stderr.decode(errors='replace')[-1000:],flush=True)
            raise ValueError('prosody_rubberband_failed')
        if len(p.stdout)%2:
            raise ValueError('prosody_invalid_output')
        changed = array('h',p.stdout)
    else:
        changed = array('h',original)
    expected = round(len(original)*duration_factor)
    if not changed or abs(len(changed)-expected)>max(round(sr*.015),round(expected*.08)):
        raise ValueError('prosody_duration_mismatch')
    peak = max(abs(v) for v in changed)
    gain = min(10**(gain_db/20),32760/max(1,peak))
    for i,v in enumerate(changed):
        changed[i]=max(-32768,min(32767,round(v*gain)))
    fade = min(round(sr*.005),len(original)//4,len(changed)//4)
    for i in range(fade):
        w=(i+1)/(fade+1)
        changed[i]=round(original[i]*(1-w)+changed[i]*w)
        changed[-1-i]=round(original[-1-i]*(1-w)+changed[-1-i]*w)
    output=pcm[:a*2]+changed.tobytes()+pcm[b*2:]
    if output==pcm:
        raise ValueError('prosody_audio_identical')
    if output[:a*2]!=pcm[:a*2] or output[(a+len(changed))*2:]!=pcm[b*2:]:
        raise ValueError('outside_vowel_changed')
    return output, {'vowel_start_sample':a,'vowel_end_sample':b,'new_vowel_end_sample':a+len(changed),
        'duration_factor':duration_factor,'actual_duration_factor':len(changed)/len(original),
        'gain_db':gain_db,'actual_gain_db':20*math.log10(gain),'pitch_semitones':pitch_semitones,
        'outside_vowel_unchanged':True}
