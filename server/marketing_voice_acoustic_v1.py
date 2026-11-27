"""Deterministic local acoustic matching and duration-only vowel DSP.
No transcription, network or neural model. Boundaries are acoustic estimates,
not linguistic guarantees; ambiguous matches must not silently overwrite audio.
"""
import math
import numpy as np

SR=44100
HOP=441
VOWELS="аеєиіїоуюя"


def frames(pcm):
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float64)/32768
    if len(x)<882:
        raise ValueError("acoustic_audio_too_short")
    # 30 ms window, 10 ms hop, zero-padding retains edge coordinates.
    w=1323
    x=np.pad(x,(w//2,w//2))
    blocks=np.lib.stride_tricks.sliding_window_view(x,w)[::HOP]
    rms=np.sqrt(np.mean(blocks**2,axis=1))
    power=np.abs(np.fft.rfft(blocks*np.hanning(w),2048,axis=1))**2
    freq=np.fft.rfftfreq(2048,1/SR)
    edges=700*(np.exp(np.linspace(np.log1p(80/700),np.log1p(8000/700),27))-1)
    bands=[]
    for a,b,c in zip(edges,edges[1:],edges[2:]):
        weights=np.maximum(0,np.minimum((freq-a)/(b-a),(c-freq)/(c-b)))
        bands.append(power@weights)
    bands=np.array(bands).T
    log=np.log(np.maximum(bands,1e-10))
    # Frame-centred log-mel spectral shape plus relative dynamics.
    spec=log-log.mean(axis=1,keepdims=True)
    spec/=np.maximum(np.linalg.norm(spec,axis=1,keepdims=True),1e-8)
    energy=np.clip(np.log(np.maximum(rms,1e-6)/max(rms.max(),1e-6))/5,-1,0)
    feat=np.column_stack([spec,energy*.45])
    feat/=np.maximum(np.linalg.norm(feat,axis=1,keepdims=True),1e-8)
    return feat,rms,power,freq,blocks


def locate_word(original,take,occurrence,total_occurrences,relative_position,repeated=False,allow_estimate=False):
    """Match the isolated, unprocessed word to original PCM by spectral
    template correlation over a range of speaking rates. No ASR.
    """
    src,srms,*_=frames(original)
    ref,rrms,*_=frames(take)
    voiced=np.flatnonzero(rrms>=max(rrms.max()*.08,.001))
    if len(voiced)<6:
        raise ValueError("word_acoustic_alignment_uncertain")
    lo,hi=int(voiced[0]),int(voiced[-1])+1
    ref=ref[lo:hi]
    if len(ref)<6:
        raise ValueError("word_acoustic_alignment_uncertain")
    candidates=[]
    for factor in (.48,.60,.72,.84,1.,1.16,1.35,1.55,1.8):
        n=max(6,round(len(ref)*factor))
        if n>len(src):
            continue
        ix=np.linspace(0,len(ref)-1,n)
        q=np.stack([np.interp(ix,np.arange(len(ref)),ref[:,k]) for k in range(ref.shape[1])],axis=1)
        q/=np.maximum(np.linalg.norm(q,axis=1,keepdims=True),1e-8)
        sim=sum(np.correlate(src[:,k],q[:,k],"valid") for k in range(q.shape[1]))/n
        # Reject matches on near-silent windows.
        energy=np.convolve(srms,np.ones(n)/n,"valid")
        sim=np.where(energy>=max(srms.max()*.035,.0005),sim,-1)
        pos=np.arange(len(sim))
        # Position is only a weak tie-breaker, not a substitute for matching.
        prior=np.abs((pos+n/2)/max(len(src),1)-relative_position)
        score=sim-prior*(.16 if repeated else .035)
        for i in np.argsort(score)[-min(12,len(score)):]:
            candidates.append((float(score[i]),float(sim[i]),int(i),int(i+n)))
    if not candidates:
        raise ValueError("word_acoustic_alignment_uncertain")
    candidates.sort(reverse=True)
    score,sim,a,b=candidates[0]
    alternate=next((c for c in candidates[1:] if c[2]>=b or c[3]<=a),None)
    uncertain=sim<.48 or (alternate is not None and score-alternate[0]<.025)
    if uncertain:
        if not allow_estimate:
            raise ValueError("word_acoustic_alignment_uncertain")
        # Prefer plausible acoustic candidates near the selected text occurrence
        # rather than jumping to a distant near-identical sound.
        near=[c for c in candidates if abs((c[2]+c[3])/2/max(len(src),1)-relative_position)<=.25 and c[1]>=.25]
        if not near:
            raise ValueError("word_acoustic_alignment_uncertain")
        score,sim,a,b=max(near,key=lambda c:c[1]-.65*abs((c[2]+c[3])/2/max(len(src),1)-relative_position))
    start=max(0,a*HOP-HOP//2)
    end=min(len(original)//2,b*HOP)
    if end-start<1985:
        raise ValueError("word_acoustic_alignment_uncertain")
    return {"a":start,"b":end,"similarity":round(sim,4),"source":"local_spectral_estimate_v2" if uncertain else "local_spectral_template_v1",
            "estimated":bool(uncertain),"template_trim":[lo*HOP,hi*HOP],"occurrence":occurrence,"word_count":total_occurrences}


def vowel_bounds(pcm,word,index):
    """Find a vowel nucleus using harmonicity, formant-band energy, and
    ordered syllable segmentation. Weak nuclei are allowed; silence is not.
    """
    indices=[i for i,c in enumerate(word) if c.casefold() in VOWELS]
    if index not in indices:
        raise ValueError("stress_select_ukrainian_vowel")
    _,rms,power,freq,blocks=frames(pcm)
    peak=float(rms.max())
    if peak<.002:
        raise ValueError("vowel_alignment_uncertain")
    # Normalized autocorrelation at speech-pitch lags.
    dec=blocks[:,::5]
    dec=dec-dec.mean(axis=1,keepdims=True)
    periodic=np.zeros(len(dec))
    for lag in range(22,136,2):
        a,b=dec[:,:-lag],dec[:,lag:]
        corr=(a*b).sum(axis=1)/np.maximum(np.sqrt((a*a).sum(axis=1)*(b*b).sum(axis=1)),1e-12)
        periodic=np.maximum(periodic,corr)
    mid=power[:,(freq>=300)&(freq<=3200)].sum(axis=1)
    high=power[:,(freq>=3500)&(freq<=8000)].sum(axis=1)
    formant=mid/np.maximum(mid+high,1e-12)
    strength=np.sqrt(np.clip(rms/peak,0,1))*np.clip((periodic-.20)/.65,0,1)*formant
    strength=np.convolve(strength,[.15,.25,.20,.25,.15],"same")
    # Locate ordered maxima; a valley separates syllables even if a voiced
    # consonant keeps both nuclei connected in a binary voicing detector.
    peaks=[i for i in range(1,len(strength)-1)
           if strength[i]>=strength[i-1] and strength[i]>=strength[i+1]
           and strength[i]>=max(.07,float(strength.max())*.14)]
    peaks.sort(key=lambda i:float(strength[i]),reverse=True)
    chosen=[]
    for i in peaks:
        if all(abs(i-j)>=8 and float(strength[min(i,j):max(i,j)+1].min())<=.80*min(strength[i],strength[j]) for j in chosen):
            chosen.append(i)
        if len(chosen)==len(indices):
            break
    if len(chosen)!=len(indices):
        raise ValueError("vowel_alignment_uncertain")
    chosen.sort()
    k=indices.index(index)
    center=chosen[k]
    left=0 if k==0 else chosen[k-1]+int(np.argmin(strength[chosen[k-1]:center+1]))
    right=len(strength)-1 if k==len(chosen)-1 else center+int(np.argmin(strength[center:chosen[k+1]+1]))
    threshold=max(.045,float(strength[center])*.32)
    a=b=center
    while a>left and strength[a-1]>=threshold:
        a-=1
    while b<right and strength[b+1]>=threshold:
        b+=1
    # Keep only periodic voiced material at the boundaries.
    while a<center and (periodic[a]<.35 or rms[a]<peak*.025):
        a+=1
    while b>center and (periodic[b]<.35 or rms[b]<peak*.025):
        b-=1
    start=max(0,a*HOP)
    end=min(len(pcm)//2,(b+1)*HOP)
    if not 0<=start<end or end-start<round(SR*.04) or end-start>SR*1.5:
        raise ValueError("vowel_alignment_uncertain")
    return start,end


def stretch_vowel(pcm,a,b,factor):
    """Pitch-preserving waveform similarity overlap-add, exact sample count.
    The PCM outside the selected interval is byte-identical.
    """
    if not .65<=factor<=1.8 or not 0<=a<b<=len(pcm)//2:
        raise ValueError("invalid_prosody_parameters")
    x=np.frombuffer(pcm[a*2:b*2],dtype="<i2").astype(np.float64)
    target=round(len(x)*factor)
    if target==len(x):
        return pcm,1.
    win=min(round(SR*.025),len(x)//2,target//2)
    if win<128:
        raise ValueError("invalid_vowel_bounds")
    hop=win//2
    search=round(SR*.008)
    out=np.zeros(target+win)
    weights=np.zeros(target+win)
    window=np.hanning(win+2)[1:-1]
    out[:win]=x[:win]*window
    weights[:win]=window
    for pos in range(hop,target,hop):
        expect=min(len(x)-win,round(pos/factor))
        low=max(0,expect-search)
        high=min(len(x)-win,expect+search)
        overlap=min(hop,target-pos)
        previous=out[pos:pos+overlap]/np.maximum(weights[pos:pos+overlap],1e-9)
        # Compare overlapping waveform, retaining the original pitch period.
        best=expect
        best_score=-float("inf")
        for q in range(low,high+1,4):
            chunk=x[q:q+overlap]
            den=np.linalg.norm(previous)*np.linalg.norm(chunk)
            score=float(np.dot(previous,chunk)/max(den,1e-9))-.025*abs(q-expect)/max(search,1)
            if score>best_score:
                best,best_score=q,score
        out[pos:pos+win]+=x[best:best+win]*window
        weights[pos:pos+win]+=window
    changed=out[:target]/np.maximum(weights[:target],1e-9)
    fade=min(round(SR*.004),target//4,len(x)//4)
    if fade:
        ramp=np.linspace(0,1,fade)
        changed[:fade]=x[:fade]*(1-ramp)+changed[:fade]*ramp
        changed[-fade:]=changed[-fade:]*(1-ramp)+x[-fade:]*ramp
    data=np.clip(np.rint(changed),-32768,32767).astype("<i2").tobytes()
    result=pcm[:a*2]+data+pcm[b*2:]
    assert result[:a*2]==pcm[:a*2] and result[(a+target)*2:]==pcm[b*2:]
    return result,target/len(x)


def stress_prominence(pcm, intervals, selected, duration_factor=1.0):
    """Increase selected vowel prominence relative to other vowel nuclei.
    Duration factor is independent; no change to consonant samples. The result
    is acoustic emphasis, not proof of correct lexical stress perception.
    """
    if not .65<=duration_factor<=1.8 or selected not in intervals:
        raise ValueError("invalid_prosody_parameters")
    x=np.frombuffer(pcm,dtype="<i2").astype(np.float64)
    ordered=sorted((int(lo),int(hi),i) for i,(lo,hi) in intervals.items())
    last=0
    levels={}
    for lo,hi,i in ordered:
        if not last<=lo<hi<=len(x) or hi-lo<round(SR*.04):
            raise ValueError("vowel_alignment_uncertain")
        last=hi
        levels[i]=float(np.sqrt(np.mean(x[lo:hi]**2)))
        if levels[i]<20:
            raise ValueError("vowel_alignment_uncertain")
    lo,hi=intervals[selected]
    peak=float(np.max(np.abs(x[lo:hi])))
    target_gain=min(10**(4/20),32760/max(1,peak))
    other=[v for i,v in levels.items() if i!=selected]
    # At least 4 dB relative RMS prominence if attainable with bounded gain.
    wanted=levels[selected]*target_gain/(10**(4/20))
    gains={selected:target_gain}
    for i,rms in levels.items():
        if i!=selected:
            gains[i]=max(10**(-9/20),min(10**(-2/20),wanted/rms))
    y=x.copy()
    for lo,hi,i in ordered:
        gain=gains[i]
        envelope=np.full(hi-lo,gain)
        fade=min(round(SR*.006),(hi-lo)//5)
        if fade:
            envelope[:fade]=np.linspace(1,gain,fade)
            envelope[-fade:]=np.linspace(gain,1,fade)
        y[lo:hi]*=envelope
    gained=np.clip(np.rint(y),-32768,32767).astype("<i2").tobytes()
    if gained==pcm and duration_factor==1:
        raise ValueError("stress_audio_identical")
    lo,hi=intervals[selected]
    result,actual=stretch_vowel(gained,lo,hi,duration_factor)
    # Measure output vowel RMS in the actual shifted intervals.
    out=np.frombuffer(result,dtype="<i2").astype(np.float64)
    delta=round((hi-lo)*actual)-(hi-lo)
    after={}
    for l,r,i in ordered:
        if i==selected:
            r+=delta
        elif l>=hi:
            l+=delta;r+=delta
        after[i]=float(np.sqrt(np.mean(out[l:r]**2)))
    before_ratio=20*math.log10(levels[selected]/max(other)) if other else None
    after_other=[v for i,v in after.items() if i!=selected]
    after_ratio=20*math.log10(after[selected]/max(after_other)) if after_other else None
    if after_ratio is not None and after_ratio<=before_ratio+.25:
        raise ValueError("stress_prominence_not_improved")
    return result,{"selected_index":selected,"intervals":{str(i):list(v) for i,v in intervals.items()},
                   "gain_db":{str(i):round(20*math.log10(g),3) for i,g in gains.items()},
                   "relative_rms_db_before":before_ratio,"relative_rms_db_after":after_ratio,
                   "actual_duration_factor":actual,"processing":"relative_vowel_prominence_wsola_v1"}
