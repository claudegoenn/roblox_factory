#!/usr/bin/env python3
"""Always-on scheduler for the server. Runs the daily cycle forever; safe to kill and restart at any time.

  python scheduler.py                 run forever (Docker / systemd keep it alive)
  python scheduler.py --once          one cycle and exit (cron alternative)
Optional: DASHBOARD_PORT=8080 DASHBOARD_TOKEN=some-secret  ->  http://server:8080/?token=some-secret
"""
import argparse
import http.server
import os
import sys
import threading
import time
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from run import load_cfg, load_env  # noqa: E402


def serve_dashboard(port, token):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if token and f"token={token}" not in self.path:
                self.send_response(403); self.end_headers(); self.wfile.write(b"forbidden"); return
            p = os.path.join(ROOT, "data", "dashboard.html")
            body = open(p, "rb").read() if os.path.exists(p) else b"dashboard not generated yet"
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    print(f"dashboard on port {port}", flush=True)


def main():
    load_env()
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--interval", type=int, default=120, help="seconds between idle cycles")
    args = ap.parse_args()
    from factory import daily, notify
    if os.environ.get("DASHBOARD_PORT"):
        serve_dashboard(int(os.environ["DASHBOARD_PORT"]), os.environ.get("DASHBOARD_TOKEN", ""))
    crashes = 0
    while True:
        try:
            cfg = load_cfg()  # re-read every cycle so config edits apply without a restart
            res = daily.run_cycle(ROOT, cfg)
            crashes = 0
            with open(os.path.join(ROOT, "data", "heartbeat"), "w") as f:
                f.write(str(time.time()))
            if args.once:
                return
            time.sleep(5 if res.get("pending_jobs") else args.interval)
        except KeyboardInterrupt:
            return
        except Exception as e:
            crashes += 1
            print(traceback.format_exc(), flush=True)
            if crashes in (3, 20):
                notify.send("Factory scheduler keeps crashing", f"{crashes} cycles in a row failed: {e}")
            if args.once:
                raise
            time.sleep(min(600, 30 * crashes))


if __name__ == "__main__":
    main()
