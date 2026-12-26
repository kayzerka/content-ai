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

def maintenance(connect,stop):
    from marketing_instagram_insights_v1 import collect
    from marketing_meta_bridge_v1 import replay
    while not stop.is_set():
        try:
            collect(connect)
        except Exception as exc:
            log.warning("Marketing insights cycle: %s",type(exc).__name__)
        if os.getenv("MARKETING_META_BRIDGE_ENABLED","0")=="1":
            db=None
            try:
                db=connect()
                replay(db)
            except Exception as exc:
                log.warning("Marketing webhook cycle: %s",type(exc).__name__)
            finally:
                if db is not None:
                    db.close()
        try:
            from marketing_campaign_events_v1 import reconcile_unmatched
            db=connect()
            try:
                reconcile_unmatched(db)
            finally:
                db.close()
        except Exception as exc:
            log.warning("Marketing event attribution cycle: %s",type(exc).__name__)
        try:
            from marketing_funnel_bridge_v1 import collect_automatic
            collect_automatic(connect)
        except Exception as exc:
            log.warning("Marketing funnel cycle: %s",type(exc).__name__)
        stop.wait(60)

def start(app,connect):
    from marketing_integration_status_v1 import apply_saved_flags
    apply_saved_flags()
    from telegram_polling_runtime_v1 import start as start_polling
    start_polling(app)
    # Graph delivery is independent from public marketing publication flags.
    if os.getenv("CRM_GRAPH_AUTO_DELIVERY_ENABLED") == "1" and not getattr(app.state,"crm_graph_worker_v1",None):
        from routes.crm_api_v1 import graph_delivery_worker_tick
        from crm_graph_delivery_scheduler_v1 import run_forever as run_graph
        graph_stop=threading.Event()
        graph_worker=threading.Thread(target=run_graph,args=(graph_delivery_worker_tick,graph_stop),
            daemon=True,name="crm-graph-delivery-v1")
        app.state.crm_graph_worker_v1=(graph_stop,graph_worker)
        graph_worker.start()
    if not any(os.getenv(k,"0")=="1" for k in ("MARKETING_WORKER_ENABLED","MARKETING_META_BRIDGE_ENABLED","MARKETING_FUNNEL_AUTO_PREPARE_ENABLED")):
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
    monitor=threading.Thread(target=maintenance,args=(connect,stop),daemon=True,name="marketing-maintenance-v1")
    app.state.marketing_worker_v1=(stop,worker,monitor)
    if os.getenv("MARKETING_WORKER_ENABLED","0")=="1":
        worker.start()
    monitor.start()

def shutdown(app):
    from telegram_polling_runtime_v1 import shutdown as stop_polling
    stop_polling(app)
    graph_runtime=getattr(app.state,"crm_graph_worker_v1",None)
    if graph_runtime:
        graph_stop,graph_worker=graph_runtime
        graph_stop.set()
        graph_worker.join(timeout=2)
        if not graph_worker.is_alive():
            app.state.crm_graph_worker_v1=None
    runtime=getattr(app.state,"marketing_worker_v1",None)
    if runtime:
        stop,worker,monitor=runtime
        stop.set()
        if worker.ident is not None:
            worker.join(timeout=2)
        monitor.join(timeout=2)
        if not worker.is_alive() and not monitor.is_alive():
            app.state.marketing_worker_v1=None
