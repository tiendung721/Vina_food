"""Managed runner: browser scheduling never waits for a network timeout."""
import logging
import json
import queue
import signal
import threading
import time
import httpx
from .database import connect
from .runtime import Runtime
from .spool import ingest_once
from .uploader import sync_once
from .heartbeat import send
from . import deletions
from .pad_launcher import PadLauncher


def run(db, config):
    runtime=Runtime(db,config)
    launcher=PadLauncher(config)
    stop=threading.Event()
    incoming=queue.SimpleQueue()
    deletion_snapshots=queue.SimpleQueue()
    reports=queue.Queue(maxsize=1)
    stop_path=config.root/'data/agent.stop'
    stop_path.unlink(missing_ok=True)
    def halt(*unused): stop.set()
    signal.signal(signal.SIGINT,halt); signal.signal(signal.SIGTERM,halt)

    def network():
        connection=connect(config.root)
        headers={'Authorization':'Bearer '+config.token}
        last_config=last_report=last_heartbeat=0
        deletion_scope=None
        error=None
        try:
            with httpx.Client(timeout=config.request_timeout_seconds,follow_redirects=False) as client:
                while not stop.is_set():
                    now=time.monotonic()
                    try:
                        if now-last_config>=config.config_sync_seconds:
                            response=client.get(config.api_base_url+'/api/v1/collector/config',headers=headers)
                            response.raise_for_status();configuration=response.json();incoming.put(configuration);last_config=now
                            row=connection.execute("SELECT value FROM runtime_meta WHERE key='deletions_version'").fetchone()
                            known=json.loads(row[0]) if row and deletion_scope==configuration['revision'] else ''
                            snapshot=deletions.fetch_snapshot(client,config,known)
                            if snapshot is not None:deletion_snapshots.put(snapshot)
                            deletion_scope=configuration['revision']
                        deletions.send_ack(connection,config,client)
                        if now-last_report>=config.runtime_report_seconds:
                            try: latest=reports.get_nowait()
                            except queue.Empty: latest=[]
                            for report in latest:
                                response=client.post(config.api_base_url+'/api/v1/collector/runtime-status',json=report,headers=headers)
                                response.raise_for_status()
                            last_report=now
                        result=sync_once(connection,config,client)
                        error=result.get('error')
                        if now-last_heartbeat>=config.heartbeat_seconds:
                            send(connection,config,error,client); last_heartbeat=now
                    except (httpx.HTTPError,ValueError):
                        error='NETWORK_ERROR'
                        stop.wait(1)
                    except Exception:
                        logging.error('MANAGED_NETWORK_CYCLE_FAILED')
                        stop.wait(1)
                    stop.wait(.2)
                try:
                    latest=reports.get_nowait()
                    for report in latest:
                        client.post(config.api_base_url+'/api/v1/collector/runtime-status',json=report,headers=headers)
                except (queue.Empty,httpx.HTTPError): pass
        finally: connection.close()

    worker=threading.Thread(target=network,name='collector-network',daemon=True)
    worker.start()
    print('Scheduled Agent running. PAD is started for each due round; the default interval is 120 seconds.')
    last_fingerprint=None
    try:
        while not stop.is_set() and not stop_path.exists():
            try:
                candidate=None
                while True:
                    try: candidate=incoming.get_nowait()
                    except queue.Empty: break
                if candidate is not None and candidate.get('revision')!=last_fingerprint:
                    runtime.apply_config(candidate); last_fingerprint=candidate['revision']
                snapshot=None
                while True:
                    try:snapshot=deletion_snapshots.get_nowait()
                    except queue.Empty:break
                if snapshot is not None:
                    deletions.apply_snapshot(db,snapshot);runtime.publish_command()
                deletions.cleanup(db,config)
                runtime.tick()
                launcher.tick(runtime)
                ingest_once(db,config)
                try: reports.get_nowait()
                except queue.Empty: pass
                reports.put_nowait(runtime.report())
            except OSError:
                logging.error('MANAGED_LOCAL_IO_ERROR')
            except Exception:
                # Exception messages may contain invalid payloads; log metadata only.
                logging.error('MANAGED_CYCLE_ERROR')
            stop.wait(.15)
    finally:
        runtime.stop()
        try: reports.get_nowait()
        except queue.Empty: pass
        reports.put_nowait(runtime.report())
        stop.set(); worker.join(timeout=config.request_timeout_seconds+2)
