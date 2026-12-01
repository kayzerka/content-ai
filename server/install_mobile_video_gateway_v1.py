"""Install/restart only the private mobile video gateway as a macOS LaunchAgent."""
import argparse
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import time
import urllib.request

from dotenv import load_dotenv
from mobile_video_standalone_v1 import create_app

HERE = Path(__file__).resolve().parent
LABEL = "local.content-ai.mobile-video-editor"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--owner", required=True)
    parser.add_argument("--host", required=True)
    args = parser.parse_args()
    load_dotenv(HERE / ".env")
    # Validate settings before touching any existing agent.
    create_app(args.owner, args.host)
    agents = Path.home() / "Library" / "LaunchAgents"
    logs = Path.home() / "Library" / "Logs"
    agents.mkdir(parents=True, exist_ok=True)
    logs.mkdir(parents=True, exist_ok=True)
    plist = agents / (LABEL + ".plist")
    domain = f"gui/{os.getuid()}"
    service = domain + "/" + LABEL
    launchctl = "/bin/launchctl"
    if subprocess.run([launchctl, "print", service], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        subprocess.run([launchctl, "bootout", service], check=True)
    settings = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, str(HERE / "mobile_video_standalone_v1.py"),
                             "--owner", args.owner, "--host", args.host],
        "WorkingDirectory": str(HERE),
        "EnvironmentVariables": {"PATH": os.environ.get("PATH", "/usr/bin:/bin") + ":/usr/local/bin:/opt/homebrew/bin"},
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "StandardOutPath": str(logs / (LABEL + ".log")),
        "StandardErrorPath": str(logs / (LABEL + ".err.log")),
    }
    with plist.open("wb") as stream:
        plistlib.dump(settings, stream)
    os.chmod(plist, 0o600)
    subprocess.run([launchctl, "bootstrap", domain, str(plist)], check=True)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request("http://127.0.0.1:8001/",
                                     headers={"Tailscale-User-Login": args.owner})
    for _ in range(20):
        try:
            with opener.open(request, timeout=1) as response:
                if b'data-mobile-video="1"' in response.read():
                    print("Private video editor ready on 127.0.0.1:8001")
                    return
        except OSError:
            pass
        time.sleep(0.5)
    raise SystemExit("Gateway startup not verified. See " + settings["StandardErrorPath"])


if __name__ == "__main__":
    main()
