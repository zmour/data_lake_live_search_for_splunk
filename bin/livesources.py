#!/usr/bin/env python
"""| livesources [provider=<type>] [account=<name>] [test=<bool>] [shown=<bool>] [addons=<bool>]
Every storage this search head can read: connections found in the installed add-ons (AWS, Microsoft Cloud
Services, Google Cloud Platform, DB Connect) and those configured in Sources. Secrets are never shown.
shown=true keeps what is ticked in Sources; addons=true reports each add-on (installed, enabled, readable)."""
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import live, sources, splunk  # noqa: E402


@Configuration(type="reporting")
class LiveSources(GeneratingCommand):
    provider = Option(require=False, default="*")
    account = Option(require=False, default=None)
    test = Option(require=False, default=False, validate=validators.Boolean())
    shown = Option(require=False, default=False, validate=validators.Boolean())
    addons = Option(require=False, default=False, validate=validators.Boolean())

    def generate(self):
        rest = splunk.rest_fn(self.service)
        if self.addons:
            for a in sources.addons(rest):
                yield dict(a, _time=time.time())
            return
        try:
            conns = sources.connections(rest, None if splunk.blank(self.provider) else self.provider, shown=self.shown)
        except Exception as e:
            splunk.logger(self.service).error("livesources: %s", e)
            self.write_error(str(e))
            return
        if self.account:
            conns = [c for c in conns if c["name"] == self.account]
        if not conns and not self.account:
            self.write_warning("No storage found. Configure the Splunk Add-on for AWS, Microsoft Cloud Services, "
                               "Google Cloud Platform or DB Connect, or add a connection in Sources.")
        status = {}
        if self.test:
            cfg = live.settings(rest)

            def check(c):
                t = time.time()
                try:
                    n = len(sources.client(rest, self.service, c["provider"], c["name"], timeout=15, settings=cfg).list_roots())
                    return f"ok · {n} {c['root_label']}{'' if n == 1 else 's'} · {time.time() - t:.1f}s"
                except Exception as e:
                    code = getattr(e, "status", None)
                    return (f"HTTP {code} · " if code else "error: ") + str(e)[:300]
            with ThreadPoolExecutor(max_workers=8) as ex:
                for c, s in zip(conns, ex.map(check, conns)):
                    status[(c["provider"], c["name"])] = s
        for c in conns:
            st = status.get((c["provider"], c["name"]), "")
            yield {"_time": time.time(), "provider": c["provider"], "type": c["label"], "kind": c["kind"],
                   "account": c["name"], "detected_from": c["source"], "app": c["app"], "origin": c.get("origin", "addon"),
                   "auth": c.get("auth", ""), "root_label": c["root_label"], "detail": c.get("detail", ""),
                   "status": st or "not tested", "hint": sources.hint(st) if st and not st.startswith("ok") else ""}


dispatch(LiveSources, sys.argv, sys.stdin, sys.stdout, __name__)
