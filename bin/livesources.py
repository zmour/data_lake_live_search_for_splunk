#!/usr/bin/env python
"""| livesources [provider=<type>] [test=<bool>]
Every storage this search head can already read, found in the installed add-ons (AWS, Microsoft Cloud
Services, Google Cloud Platform, DB Connect) and in this app's Settings. Secrets are never shown."""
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
    test = Option(require=False, default=False, validate=validators.Boolean())

    def generate(self):
        rest = splunk.rest_fn(self.service)
        try:
            conns = sources.connections(rest, None if splunk.blank(self.provider) else self.provider)
        except Exception as e:
            splunk.logger(self.service).error("livesources: %s", e)
            self.write_error(str(e))
            return
        if not conns:
            self.write_warning("No storage found. Configure the Splunk Add-on for AWS, Microsoft Cloud Services, "
                               "Google Cloud Platform or DB Connect on this search head, or add an account in Settings.")
        status = {}
        if self.test:
            cfg = live.settings(rest)

            def check(c):
                t = time.time()
                try:
                    n = len(sources.client(rest, self.service, c["provider"], c["name"], timeout=15, settings=cfg).list_roots())
                    return f"ok · {n} {c['root_label']}s · {time.time() - t:.1f}s"
                except Exception as e:
                    return f"error: {str(e)[:160]}"
            with ThreadPoolExecutor(max_workers=8) as ex:
                for c, s in zip(conns, ex.map(check, conns)):
                    status[(c["provider"], c["name"])] = s
        for c in conns:
            yield {"_time": time.time(), "provider": c["provider"], "type": c["label"], "kind": c["kind"],
                   "account": c["name"], "detected_from": c["source"], "app": c["app"], "root_label": c["root_label"],
                   "detail": c.get("detail", ""), "status": status.get((c["provider"], c["name"]), "not tested")}


dispatch(LiveSources, sys.argv, sys.stdin, sys.stdout, __name__)
