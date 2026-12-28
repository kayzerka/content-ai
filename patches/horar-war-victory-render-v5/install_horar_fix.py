#!/usr/bin/env python3
"""Guarded display-only installer. No engine/data/database changes."""
import argparse,datetime,hashlib,json,os,shutil,subprocess,tempfile
from pathlib import Path
from patch_renderer import transform
HERE=Path(__file__).resolve().parent
def sha(data):return hashlib.sha256(data).hexdigest()
def replace(src,dest):
    tmp=dest.with_name(dest.name+".war_victory_v5.tmp")
    if tmp.exists():raise RuntimeError("Unexpected temporary file "+str(tmp))
    shutil.copy2(src,tmp);shutil.copymode(dest,tmp);os.replace(tmp,dest)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--project",default="/Volumes/B/Regresolog/content_ai")
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args();root=Path(args.project).resolve()
    if not (root/"server/horar_runtime_pin_v1.py").is_file():raise SystemExit("Incorrect project directory")
    manifest=json.loads((HERE/"manifest.json").read_text())
    js="server/static/js/horary.js";renderer="server/static/js/horary-render.js"
    names=(js,renderer)
    before={}
    for f in names:
        p=root/f
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):raise SystemExit("Unsafe or missing: "+f)
        before[f]=p.read_bytes()
    if sha(before[js]) not in (manifest[js]["before"],manifest[js]["after"]):
        raise SystemExit("STOP: local horary.js differs from V4/V5; no files modified.")
    with tempfile.TemporaryDirectory(prefix="horar_v5_stage_") as tmp:
        stage=Path(tmp)
        for f in names:
            p=stage/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(before[f])
        if sha(before[js])==manifest[js]["before"]:
            subprocess.run(["git","apply","--check",str(HERE/"horar_fix_v5.patch")],cwd=stage,check=True)
            subprocess.run(["git","apply",str(HERE/"horar_fix_v5.patch")],cwd=stage,check=True)
        if sha((stage/js).read_bytes())!=manifest[js]["after"]:raise RuntimeError("V5 entry fingerprint mismatch")
        try:
            # Preserve local unrelated modifications. Critical renderer edits
            # require unique exact anchors, then node-check the staged source.
            original=before[renderer].decode("utf-8")
            (stage/renderer).write_bytes(transform(original).encode("utf-8"))
        except (ValueError,UnicodeError) as e:
            raise SystemExit("STOP: "+str(e)+"; no files modified.")
        node=shutil.which("node")
        if not node:raise SystemExit("STOP: Node is required for renderer verification; no files modified.")
        for f in names:
            subprocess.run([node,"--input-type=module","--check"],input=(stage/f).read_bytes(),check=True)
        subprocess.run([node,str(HERE/"test_renderer.cjs"),str(stage/renderer)],check=True)
        print("PASS staged V5 render regression",flush=True)
        if args.check:return
        changed=[f for f in names if (stage/f).read_bytes()!=before[f]]
        if not changed:print("Already installed: V5 renderer verified.");return
        backup=root/("backup_horar_war_victory_v5_"+datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        backup.mkdir(mode=0o700)
        for f in changed:
            dest=backup/f;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(before[f])
        (backup/"manifest.json").write_text(json.dumps({f:{"before":sha(before[f]),"after":sha((stage/f).read_bytes())} for f in changed},indent=2))
        done=[]
        try:
            for f in changed:
                if (root/f).read_bytes()!=before[f]:raise RuntimeError("Concurrent edit: "+f)
                replace(stage/f,root/f);done.append(f)
        except BaseException:
            for f in reversed(done):
                if (root/f).read_bytes()==(stage/f).read_bytes():replace(backup/f,root/f)
                else:print("Concurrent edit; manual recovery required:",f)
            print("Backup:",backup);raise
        print("INSTALL PASS. Backup:",backup,flush=True)
        print("Restart/reload your usual UI. Existing V4 analysis can be opened as-is.")
if __name__=="__main__":main()
