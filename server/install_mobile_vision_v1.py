"""Install the dedicated vision service without touching text AI or the editor."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import time
import urllib.request

from install_mobile_video_gateway_v1 import register_agent

LABEL="local.content-ai.mobile-vision"
PORT=8089


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--binary",required=True,type=Path)
    parser.add_argument("--model",required=True,type=Path)
    parser.add_argument("--mmproj",required=True,type=Path)
    args=parser.parse_args()
    binary,model,mmproj=(p.resolve(strict=True) for p in (args.binary,args.model,args.mmproj))
    agents=Path.home()/"Library"/"LaunchAgents"
    logs=Path.home()/"Library"/"Logs"
    agents.mkdir(parents=True,exist_ok=True);logs.mkdir(parents=True,exist_ok=True)
    plist=agents/(LABEL+".plist")
    domain=f"gui/{os.getuid()}";service=domain+"/"+LABEL
    loaded=subprocess.run(["/bin/launchctl","print",service],capture_output=True).returncode==0
    busy=subprocess.run(["/usr/sbin/lsof","-nP",f"-iTCP:{PORT}","-sTCP:LISTEN"],capture_output=True)
    if busy.returncode==0 and not loaded:
        raise SystemExit("Port 8089 is occupied by a different service; not touching it.")
    settings={"Label":LABEL,"ProgramArguments":["/usr/bin/nice","-n","19",str(binary),
              "-m",str(model),"--mmproj",str(mmproj),"--no-mmproj-offload","--alias","qwen2.5-vl",
              "--host","127.0.0.1","--port",str(PORT),"-c","4096","-t","4","-ngl","0","-np","1"],
              "WorkingDirectory":str(model.parent),"RunAtLoad":True,"KeepAlive":True,
              "ThrottleInterval":20,
              "StandardOutPath":str(logs/(LABEL+".log")),
              "StandardErrorPath":str(logs/(LABEL+".err.log"))}
    tmp=plist.with_suffix(".plist.tmp")
    tmp.write_bytes(plistlib.dumps(settings));os.chmod(tmp,0o600);os.replace(tmp,plist)
    register_agent(plist,domain,service,timeout=40)
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for _ in range(120):
        try:
            with opener.open(f"http://127.0.0.1:{PORT}/health",timeout=2) as r:
                if r.status==200:
                    print("Vision server ready on 127.0.0.1:8089")
                    return
        except OSError:pass
        time.sleep(2)
    raise SystemExit("Vision readiness not verified. See "+settings["StandardErrorPath"])


if __name__=="__main__":
    main()
