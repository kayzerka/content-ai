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


def register_agent(plist, domain, service, *, timeout=25):
    """Allow launchd to release the old registration before reloading it."""
    launchctl = "/bin/launchctl"
    def call(*args):
        return subprocess.run([launchctl, *args], capture_output=True, text=True)
    def loaded():
        return call("print", service).returncode == 0

    subprocess.run(["/usr/bin/plutil", "-lint", str(plist)], check=True)
    if loaded():
        result = call("bootout", service)
        if result.returncode and loaded():
            raise RuntimeError("Cannot unload mobile editor: " + result.stderr.strip())
        deadline = time.monotonic() + timeout
        while loaded() and time.monotonic() < deadline:
            time.sleep(.5)
        if loaded():
            raise RuntimeError("Previous mobile editor is still registered: " + service)
    result = call("enable", service)
    if result.returncode:
        raise RuntimeError("Cannot enable mobile editor: " + result.stderr.strip())
    deadline = time.monotonic() + timeout
    while True:
        result = call("bootstrap", domain, str(plist))
        if result.returncode == 0:
            return
        if loaded():
            # A registration may complete despite the transient bootstrap error.
            return
        if time.monotonic() >= deadline:
            details = call("print-disabled", domain)
            matching = "\n".join(line for line in details.stdout.splitlines() if LABEL in line)
            raise RuntimeError(
                "Cannot register mobile editor: " + result.stderr.strip() +
                "\nService: " + service + "\n" + matching +
                "\nCheck launchctl print " + service + " and macOS launchd logs."
            )
        time.sleep(1)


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
    temp = plist.with_suffix(".plist.tmp")
    with temp.open("wb") as stream:
        plistlib.dump(settings, stream)
    os.chmod(temp, 0o600)
    os.replace(temp, plist)
    register_agent(plist, domain, service)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request("http://127.0.0.1:8001/",
                                     headers={"Tailscale-User-Login": args.owner})
    for _ in range(60):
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
