"""Explicitly enabled background runtime; no outbound delivery by default."""
import os
import threading
import logging
from marketing_publication_runner_v1 import run_forever
from marketing_verified_assets_v1 import resolver
from marketing_instagram_transport_v1 import transports as instagram
from marketing_facebook_transport_v1 import transports as facebook
from marketing_telegram_transport_v1 import transports as telegram

log=logging.getLogger(__name__)

def start(app,connect):
    if os.getenv("MARKETING_WORKER_ENABLED","0")!="1":
        return
    if getattr(app.state,"marketing_worker_v1",None):
        return
    adapters={}
    for factory in (lambda:instagram(resolver(connect)),facebook,telegram):
        try:
            adapters.update(factory())
        except Exception:
            log.warning("Marketing adapter unavailable")
    stop=threading.Event()
    worker=threading.Thread(target=run_forever,args=(connect,adapters,stop),daemon=True,name="marketing-publication-v1")
    app.state.marketing_worker_v1=(stop,worker)
    worker.start()

def shutdown(app):
    runtime=getattr(app.state,"marketing_worker_v1",None)
    if runtime:
        stop,worker=runtime
        stop.set()
        worker.join(timeout=2)
        if not worker.is_alive():
            app.state.marketing_worker_v1=None
