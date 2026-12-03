"""Local Remotion render bridge. The editor never silently falls back to PIL.
All input paths are supplied by the private server; React receives only inert JSON.
"""
import json
import math
import os
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from marketing_director_progress_v1 import report
from marketing_video_renderer_v1 import binary,audio_track_filter

ROOT=Path(__file__).resolve().parent/"mobile_remotion"
READY=ROOT/".remotion"/"verified.json"


def status():
    node=shutil.which("node")
    deps=all((ROOT/"node_modules"/p/"package.json").is_file() for p in ("remotion","@remotion/bundler","@remotion/renderer","react","@babel/parser"))
    try: verified=json.loads(READY.read_text()).get("scene_engine")=="llm_react_jsx"
    except (OSError,ValueError):verified=False
    return {"engine":"remotion","node":bool(node),"installed":bool(node and deps),
            "verified":bool(node and deps and verified),"scene_engine":"llm_react_jsx"}


def sample_frame_layout(source,duration):
    """Measure face rectangles in actual output-frame coordinates, locally."""
    try:
        import cv2
        import numpy as np
        detector=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
        if detector.empty():return []
        w,h=360,640;size=w*h;count=min(1200,max(1,math.ceil(duration*2)))
        result=subprocess.run([binary("ffmpeg"),"-nostdin","-v","error","-i",str(source),
            "-an","-sn","-vf","fps=2:start_time=0,scale=360:640:force_original_aspect_ratio=increase,crop=360:640,format=gray",
            "-frames:v",str(count),"-f","rawvideo","-pix_fmt","gray","pipe:1"],
            capture_output=True,check=True,timeout=max(90,int(duration*4)))
        raw=result.stdout
        if not raw or len(raw)%size:return []
        samples=[]
        for i in range(len(raw)//size):
            gray=np.frombuffer(raw[i*size:(i+1)*size],dtype=np.uint8).reshape((h,w))
            found=detector.detectMultiScale(gray,scaleFactor=1.1,minNeighbors=5,minSize=(30,30))
            face=None
            if len(found):
                left=min(int(b[0]) for b in found);top=min(int(b[1]) for b in found)
                right=max(int(b[0]+b[2]) for b in found);bottom=max(int(b[1]+b[3]) for b in found)
                face=[left/w,top/h,(right-left)/w,(bottom-top)/h]
            samples.append({"frame":i*15,"face":face})
        return samples
    except Exception:
        # Face detection is optional, not evidence that the scene has no face.
        return []


def foreground_layer(image,box):
    """Produce a genuine foreground image with alpha, or reject ambiguous masks."""
    from mobile_video_vision_v1 import cv_module
    from PIL import Image
    import numpy as np
    cv=cv_module()
    w,h=image.size;x,y,bw,bh=box
    a=max(1,round(x*w));b=max(1,round(y*h))
    right=min(w-1,round((x+bw)*w));bottom=min(h-1,round((y+bh)*h))
    if right-a<8 or bottom-b<8:return None
    mask=np.zeros((h,w),np.uint8)
    try:
        cv.grabCut(cv.cvtColor(np.asarray(image),cv.COLOR_RGB2BGR),mask,
                   (a,b,right-a,bottom-b),np.zeros((1,65),np.float64),np.zeros((1,65),np.float64),2,cv.GC_INIT_WITH_RECT)
    except cv.error:return None
    fg=(mask==cv.GC_FGD)|(mask==cv.GC_PR_FGD)
    fraction=float(fg.sum())/((right-a)*(bottom-b))
    if not .12<=fraction<=.97:return None
    result=image.convert("RGBA")
    result.putalpha(Image.fromarray(fg.astype(np.uint8)*255))
    return result


def tracked_frames(source,public,frames,config,mapping,events):
    from PIL import Image
    from mobile_video_vision_v1 import FrameTracker
    if config.mode=="none":return None,None
    if config.mode=="object" and config.start_frame>=frames:
        raise ValueError("Об'єкт вибрано за межами цього прев'ю. Виберіть кадр у перших 15 с або експортуйте повний ролик.")
    tracker=FrameTracker(config,mapping)
    # Match the crop in the phone preview and React's cover composition.
    w,h=360,640;size=w*h*3
    root=public/"foreground"
    root.mkdir(exist_ok=True)
    data={}
    cmd=[binary("ffmpeg"),"-nostdin","-v","error","-i",str(source),"-map","0:v:0","-an",
         "-vf","fps=30,scale=360:640:force_original_aspect_ratio=increase,crop=360:640,setsar=1",
         "-frames:v",str(frames),"-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
    with tempfile.TemporaryFile() as err:
        proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=err)
        try:
            for i in range(frames):
                raw=proc.stdout.read(size)
                if len(raw)!=size:raise RuntimeError("Не вдалося прочитати кадри для трекінгу.")
                picture=Image.frombytes("RGB",(w,h),raw)
                box=tracker.update(picture,i)
                if box is None:continue
                entry={"box":box}
                event=next((e for e in events if e["start_frame"]<=i<e["end_frame"] and e["kind"]!="cut" and e.get("text_mode")!="caption_accent"),None)
                needs_mask=config.placement=="behind" or (event and event.get("technique")=="text_behind_person")
                if needs_mask:
                    fg=foreground_layer(picture,box)
                    if fg is None:tracker.mask_failed+=1
                    else:
                        name=f"foreground/{i:06d}.png";fg.save(public/name);entry["foreground"]=name;tracker.masked+=1
                data[str(i)]=entry
            if proc.wait(timeout=30):raise RuntimeError("FFmpeg tracking decode failed")
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
            proc.stdout.close()
    return {"mode":config.mode,"placement":config.placement,"label":config.label,"frames":data},tracker.report()


def mux_audio(video,output,tracks,duration):
    args=[binary("ffmpeg"),"-nostdin","-v","error","-i",str(video)]
    filters=[]
    for i,track in enumerate(tracks,1):
        args+=["-ss",str(track["start"]),"-i",str(track["path"])]
        filters.append(audio_track_filter(i,track))
    if not tracks:raise ValueError("no_audio_tracks")
    filters.append("".join(f"[a{i}]" for i in range(1,len(tracks)+1))+f"amix=inputs={len(tracks)}:duration=longest:normalize=0,alimiter=limit=0.95:level=0:latency=1[a]")
    args+=["-filter_complex",";".join(filters),"-map","0:v:0","-map","[a]","-t",str(duration),"-c:v","copy","-c:a","aac","-b:a","192k","-movflags","+faststart",str(output)]
    subprocess.run(args,capture_output=True,check=True,timeout=max(120,int(duration*8)))


def render_node(job,public,output):
    if not status()["installed"]:
        raise RuntimeError("Remotion не встановлено. Виконайте bash server/setup_mobile_remotion_v1.sh на Mac.")
    cmd=[shutil.which("node"),str(ROOT/"render.mjs"),str(job),str(public),str(output)]
    log=job.parent/"remotion.log"
    started=time.monotonic()
    report("mobile_phase",phase="prepare_frames")
    with log.open("wb") as writer,log.open("rb") as reader:
        proc=subprocess.Popen(cmd,cwd=ROOT,stdout=writer,stderr=subprocess.STDOUT,start_new_session=True)
        carry=b""
        try:
            while True:
                code=proc.poll()
                buf=carry+reader.read()
                lines=buf.split(b"\n")
                carry=lines.pop()
                for line in lines:
                    try:e=json.loads(line)
                    except (ValueError,TypeError):continue
                    kind=e.get("mobile_remotion") if isinstance(e,dict) else None
                    if kind=="render":report("mobile_phase",phase="render_graphics")
                    elif kind=="frames":report("render_frames",done=e["done"],total=e["total"])
                    elif kind=="encode":report("mobile_phase",phase="encode")
                if code is not None:
                    if code or not output.is_file():
                        tail=log.read_text(encoding="utf-8",errors="replace")[-1400:]
                        raise RuntimeError("Remotion render failed: "+tail)
                    return
                if time.monotonic()-started>7200:raise RuntimeError("Remotion render timeout")
                time.sleep(.5)
        finally:
            if proc.poll() is None:
                try:os.killpg(proc.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                proc.wait()


def recover_artwork_alpha(black,white):
    """Recover straight RGBA from two lossless renders of the same frozen scene.

    For a foreground F and opacity a, B=a*F and W=a*F+(1-a)*255.
    Unlike a transparent Chromium screenshot, both inputs are opaque.
    """
    from PIL import Image
    import numpy as np
    if black.size!=white.size:
        raise ValueError("Artwork matte dimensions differ")
    b=np.asarray(black.convert("RGBA"),dtype=np.int16)
    w=np.asarray(white.convert("RGBA"),dtype=np.int16)
    if np.min(b[:,:,3])!=255 or np.min(w[:,:,3])!=255:
        raise ValueError("Artwork mattes are not opaque")
    b=b[:,:,:3];w=w[:,:,:3]
    # The outer safe margins are never occupied by the artwork.
    for y,x in ((0,0),(0,-1),(-1,0),(-1,-1)):
        if np.max(b[y,x])>2 or np.min(w[y,x])<253:
            raise ValueError("Artwork matte backgrounds are not black/white")
    delta=w-b
    a=np.clip(255-np.median(delta,axis=2),0,255)
    a=np.rint(a).astype(np.uint8)
    a[a<=1]=0
    a[a>=254]=255
    rgb=np.clip(np.rint(b.astype(np.float32)*255/np.maximum(a[:,:,None],1)),0,255).astype(np.uint8)
    rgb[a==0]=0
    if not np.any(a>0):
        raise ValueError("Artwork is absent from both matte renders")
    return Image.fromarray(np.dstack((rgb,a)),mode="RGBA")


def render(source,output,duration,look,cues,words,events,scenes,config,mapping,tracks,*,preview=False,manual_text=None,motion=None,frame_layout=None,signature_layout=None):
    frames=max(1,round(duration*30))
    report("mobile_phase",phase="prepare_frames")
    with tempfile.TemporaryDirectory(prefix="remotion-",dir=output.parent) as temp:
        root=Path(temp);public=root/"public";public.mkdir()
        shutil.copyfile(source,public/"source.mp4")
        tracking,qa=tracked_frames(source,public,frames,config,mapping,events)
        data={"frames":frames,"preview":preview,"look":look.model_dump(),"manual_text":manual_text or {},
              "cues":[c.model_dump() for c in cues],"words":words,"events":events,"scenes":scenes,"tracking":tracking,
              "motion":motion,"frame_layout":frame_layout or [],"signature_layout":signature_layout}
        job=root/"cues.json";job.write_text(json.dumps(data,ensure_ascii=False),encoding="utf-8")
        # Retain exact Remotion input locally after the temporary bundle is gone.
        audit=output.with_suffix(".remotion.json")
        audit.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        audit.chmod(0o600)
        visual=root/"visual.mp4"
        render_node(job,public,visual)
        layout_file=root/"scene-layout.json"
        layout=json.loads(layout_file.read_text()) if layout_file.is_file() else []
        report_file=output.with_suffix(".layout.json")
        report_file.write_text(json.dumps(layout,ensure_ascii=False,indent=2))
        report_file.chmod(0o600)
        independent=[e for e in events if e.get("jsx") and e.get("text_mode")!="caption_accent" and e["kind"]!="cut"]
        thumbnails_file=root/"scene-thumbnails.json"
        thumbnails={r["scene_id"]:r for r in json.loads(thumbnails_file.read_text())} if thumbnails_file.is_file() else {}
        summary=[]
        for e in independent:
            rows=[r for r in layout if r["scene_id"]==e["scene_id"]]
            placed=[r for r in rows if r["status"]=="placed"]
            sample=placed[len(placed)//2] if placed else None
            row={"scene_id":e["scene_id"],"start_frame":e["start_frame"],
                "end_frame":e["end_frame"],"placed_frames":len(placed),
                "observed_frames":len(rows),"reasons":sorted({r["status"] for r in rows if r["status"]!="placed"}),
                "sample_box":sample["box"] if sample else None,
                "sample_frame":sample["frame"] if sample else None}
            if sample and sample.get("transform"):row["sample_transform"]=sample["transform"]
            capture=thumbnails.get(e["scene_id"])
            if capture and capture.get("error"):
                row["thumbnail_warning"]=capture["error"]
            elif capture:
                try:
                    from PIL import Image
                    sid=e["scene_id"]
                    with Image.open(root/(sid+"-black.png")) as black, Image.open(root/(sid+"-white.png")) as white:
                        rgba=recover_artwork_alpha(black,white)
                        if rgba.size!=(540,960):raise ValueError("Unexpected artwork dimensions: "+str(rgba.size))
                        alpha=rgba.getchannel("A")
                        bounds=alpha.getbbox()
                        if bounds and alpha.getextrema()[0]==0:
                            name=output.stem+"-"+e["scene_id"]+".png"
                            rgba.crop(bounds).save(output.parent/name)
                            (output.parent/name).chmod(0o600)
                            row.update(thumbnail=name,
                                thumbnail_box={"x":bounds[0]*2,"y":bounds[1]*2,"w":(bounds[2]-bounds[0])*2,"h":(bounds[3]-bounds[1])*2},
                                sample_frame=capture["frame"],thumbnail_method=capture["method"])
                        else:row["thumbnail_warning"]="Recovered PNG has no transparent artwork: alpha="+str(alpha.getextrema())
                except (OSError,ValueError) as exc:row["thumbnail_warning"]=str(exc)[:200]
            elif preview and placed:
                row["thumbnail_warning"]="Remotion did not return a scene PNG"
            summary.append(row)
        if preview:
            capture_report=output.with_suffix(".capture.json")
            capture_report.write_text(json.dumps({"captures":list(thumbnails.values()),"scenes":summary},ensure_ascii=False,indent=2))
            capture_report.chmod(0o600)
        qa=dict(qa or {})
        qa["scene_layout"]={"observed":bool(layout),"standalone_scenes":len(independent),
            "placed_scenes":sum(row["placed_frames"]>0 for row in summary),"scenes":summary}
        report("mobile_phase",phase="encode")
        mux_audio(visual,output,tracks,frames/30)
    return qa
