#!/usr/bin/env python3
"""Install only the files verified against user's exact diagnostic archive."""
import argparse, datetime, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
def replace(src,dest):
    temp=dest.with_name(dest.name+".war_victory_v4.tmp")
    if temp.exists(): raise RuntimeError(f"Unexpected temporary file: {temp}")
    shutil.copy2(src,temp)
    if dest.exists(): shutil.copymode(dest,temp)
    os.replace(temp,dest)
def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--project",default="/Volumes/B/Regresolog/content_ai")
    parser.add_argument("--check",action="store_true",help="verify exact source hashes only")
    args=parser.parse_args()
    root=Path(args.project).resolve()
    if not (root/"server/horar_runtime_pin_v1.py").is_file(): raise SystemExit("Incorrect project directory")
    manifest=json.loads((HERE/"manifest.json").read_text())
    for f, m in manifest.items():
        path=root/f
        if path.is_symlink() or not path.resolve().is_relative_to(root): raise SystemExit("Unsafe path: "+f)
        current=sha(path)
        if current not in (m["before"],m["after"]): raise SystemExit("STOP: local file changed after diagnostic archive: "+f)
    if all(sha(root/f)==m["after"] for f,m in manifest.items()):
        print("Already installed: all file hashes match.");return
    if any(sha(root/f)==m["after"] and m["before"]!=m["after"] for f,m in manifest.items()):
        raise SystemExit("STOP: partially installed; no files modified.")
    print("PASS source fingerprint check:",len(manifest),"files",flush=True)
    if args.check:return
    # Reconstruct replacement bytes from the verified local working tree.
    stage_tmp=tempfile.TemporaryDirectory(prefix="horar_patch_stage_")
    files=Path(stage_tmp.name)
    for f,m in manifest.items():
        if m["before"] is not None:
            dest=files/f;dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/f,dest)
    subprocess.run(["git","apply","--check",str(HERE/"horar_fix_v4.patch")],cwd=files,check=True)
    subprocess.run(["git","apply",str(HERE/"horar_fix_v4.patch")],cwd=files,check=True)
    for f,m in manifest.items():
        if sha(files/f)!=m["after"]:raise SystemExit("Patched file fingerprint mismatch: "+f)
    # Compile source without importing it, and check JS if Node is available.
    for f in manifest:
        if f.endswith(".py"): compile((files/f).read_bytes(),f,"exec")
    subprocess.run([sys.executable,"-B",str(HERE/"test_symbolic.py"),str(files/"server/services/horary/war_victory_judgment_v4.py")],check=True)
    node=shutil.which("node")
    if node:
        subprocess.run([node,"--input-type=module","--check"],input=(files/"server/static/js/horary.js").read_bytes(),check=True)
        subprocess.run([node,str(HERE/"test_frontend.cjs"),str(files/"server/static/js/horary.js")],check=True)
    else:print("Node unavailable; installer skips frontend test (passed during packaging).")
    backup=root/("backup_horar_war_victory_v4_"+datetime.datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    backup.mkdir(mode=0o700)
    for f,m in manifest.items():
        if m["before"] is not None:
            dest=backup/f;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(root/f,dest)
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    changed=[]
    try:
        for f,m in manifest.items():
            dest=root/f
            if sha(dest)!=m["before"]:raise RuntimeError("Concurrent change: "+f)
            replace(files/f,dest);changed.append(f)
        env=dict(os.environ,PYTHONPATH=str(root/"server"),PYTHONDONTWRITEBYTECODE="1")
        # Disposable test DB only; no production DB access, no service restart.
        subprocess.run([sys.executable,"-B",str(HERE/"test_native.py")],cwd=root,env=env,check=True)
    except BaseException:
        print("TEST/INSTALL FAILED; restoring changed files.",flush=True)
        for f in reversed(changed):
            if sha(root/f)!=manifest[f]["after"]:
                print("Concurrent edit, manual recovery required:",f);continue
            if manifest[f]["before"] is None:(root/f).unlink()
            else:replace(backup/f,root/f)
        print("Backup:",backup);raise
    print("INSTALL PASS. Backup:",backup)
    print("Restart Content AI with your normal launcher; then reload /horary.")
if __name__=="__main__":main()
