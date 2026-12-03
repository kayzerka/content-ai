"""Print local render diagnostics; --plan includes selected spoken phrases and AI direction."""
import sys
import json
import os
from pathlib import Path
from dotenv import load_dotenv

HERE=Path(__file__).resolve().parent
load_dotenv(HERE/".env")
root=Path(os.getenv("MOBILE_VIDEO_DATA_DIR",str(HERE/"data"/"mobile-video"))).resolve()
if not (root/"current.json").is_file():
    raise SystemExit("No mobile project")
key=json.loads((root/"current.json").read_text())["id"]
folder=root/key
state=json.loads((folder/"state.json").read_text())
qa=state.get("preview_qa") or {}
look=state.get("look") or {}
preview=state.get("preview")
audit=(folder/preview).with_suffix(".remotion.json") if preview else None
props=json.loads(audit.read_text()) if audit and audit.is_file() else {}
events=props.get("events",[])
print(json.dumps({
    "stage":state.get("stage"),"style":(state.get("settings") or {}).get("style_id"),
    "render_version":state.get("preview_render_version"),
    "graphics_enabled":look.get("graphics"),"preview":preview,
    "word_count":len(state.get("words",[])),
    "plan_key":state.get("director_plan_key"),
    "selected_techniques":look.get("techniques"),
    "event_counts":{"kinetic_text":sum(bool(e.get("jsx")) and e.get("text_mode")=="kinetic_text" for e in events),
                    "infographics":sum(bool(e.get("jsx")) and e.get("text_mode")=="semantic_graphic" for e in events),
                    "standalone_jsx":sum(bool(e.get("jsx")) and e.get("text_mode")!="caption_accent" for e in events),
                    "caption_jsx":sum(bool(e.get("jsx")) and e.get("text_mode")=="caption_accent" for e in events)},
    "layout":qa.get("scene_layout"),"skipped":qa.get("skipped_scenes"),
    "warning":qa.get("graphics_warning"),"director_warning":state.get("director_warning"),
    "events":[{k:e.get(k) for k in ("scene_id","technique","text_mode","start_frame","end_frame","design_origin") + (("text","concept","animation_plan","jsx") if "--plan" in sys.argv else ())} for e in events],
},ensure_ascii=False,indent=2))
