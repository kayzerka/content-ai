"""User-authoritative transcript corrections tied to immutable source ranges.

Timing is derived only from observed ASR units. If a changed cut removes part
of the corrected passage, or mixes another voice over it, retain the correction
in the manifest and report that it needs review rather than inventing timing.
"""
from difflib import SequenceMatcher


def plan_corrections(passages):
    return [{"id":p["id"],"original_text":p["original_text"],"text":" ".join(p["text"].split()),
             "ranges":p.get("text_ranges") or p["ranges"]}
            for p in passages if p.get("keep",True) and p.get("original_text")
            and " ".join(p["original_text"].split())!=" ".join(p["text"].split())]


def output_intervals(ranges,audio_ranges):
    intervals=[]
    for r in ranges:
        start,end=r["start_frame"],r["end_frame"]
        owners=[(i,a) for i,a in enumerate(audio_ranges)
                if a.start_frame<=start<end<=a.end_frame]
        if len(owners)!=1:
            return None
        index,a=owners[0]
        lo=a.position_frame+start-a.start_frame
        hi=lo+end-start
        if intervals and lo<intervals[-1][1]:
            return None
        if any(i!=index and b.position_frame<hi and
               b.position_frame+b.end_frame-b.start_frame>lo
               for i,b in enumerate(audio_ranges)):
            return None
        intervals.append((lo,hi))
    return [(lo/30,hi/30) for lo,hi in intervals] or None


def corrected_units(words,text):
    """Align new spelling to measured units; merge ambiguous many-to-many spans."""
    old=[]
    owners=[]
    for i,w in enumerate(words):
        tokens=w["text"].split()
        old.extend(tokens)
        owners.extend([i]*len(tokens))
    new=text.split()
    if not old or not new:
        return None
    groups=[]
    def add(tokens,a,b):
        if not tokens:
            return
        if groups and a<=groups[-1][2]:
            groups[-1][0].extend(tokens)
            groups[-1][2]=max(b,groups[-1][2])
        else:
            groups.append([list(tokens),a,b])
    for tag,a,b,c,d in SequenceMatcher(None,[s.casefold() for s in old],
                                      [s.casefold() for s in new],autojunk=False).get_opcodes():
        if tag=="delete":
            continue
        if tag=="insert":
            if groups:
                groups[-1][0].extend(new[c:d])
            else:
                i=owners[min(a,len(owners)-1)]
                add(new[c:d],i,i)
        elif b-a==d-c:
            for x,y in zip(range(a,b),range(c,d)):
                add([new[y]],owners[x],owners[x])
        else:
            add(new[c:d],owners[a],owners[b-1])
    result=[]
    for tokens,a,b in groups:
        value=" ".join(tokens)
        if not value or len(value)>100:
            return None
        result.append({"text":value,"start":words[a]["start"],"end":words[b]["end"],
                       "probability":min(w.get("probability",0) for w in words[a:b+1])})
    if " ".join(w["text"] for w in result)!=" ".join(new):
        return None
    return result or None


def apply_corrections(result,corrections,audio_ranges):
    from marketing_ai_video_v1 import words_to_plan
    current=list(result["words"])
    applied=[]
    skipped=[]
    for p in corrections:
        intervals=output_intervals(p["ranges"],audio_ranges)
        if intervals is None:
            skipped.append({"id":p["id"],"reason":"source_ranges_changed_or_overlapped"})
            continue
        indexes=[i for i,w in enumerate(current) if any(
            a<=(w["start"]+w["end"])/2<b for a,b in intervals)]
        if not indexes or indexes!=list(range(indexes[0],indexes[-1]+1)):
            skipped.append({"id":p["id"],"reason":"no_contiguous_observed_words"})
            continue
        replacement=corrected_units(current[indexes[0]:indexes[-1]+1],p["text"])
        if replacement is None:
            skipped.append({"id":p["id"],"reason":"correction_needs_manual_timing"})
            continue
        trial=current[:indexes[0]]+replacement+current[indexes[-1]+1:]
        try:
            plan=words_to_plan([dict(w,word=w["text"]) for w in trial],result["duration"])
        except (ValueError,TypeError):
            skipped.append({"id":p["id"],"reason":"correction_needs_manual_timing"})
            continue
        current=plan["words"]
        applied.append(p["id"])
    if applied:
        result=dict(result,**words_to_plan([dict(w,word=w["text"]) for w in current],result["duration"]))
    return dict(result,correction_report={"applied":applied,"skipped":skipped})
