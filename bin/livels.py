#!/usr/bin/env python
"""| livels provider=<type> account=<name> [root=<bucket|container|dataset|schema>] [prefix=<folder/>] [match=<text>]
Without root: the roots of the account. With root: one level of folders and files (object storage) or the
tables (SQL sources). The search time range hides date folders and files outside the period."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import live, sources, splunk  # noqa: E402


@Configuration(type="reporting")
class LiveLs(GeneratingCommand):
    provider = Option(require=True)
    account = Option(require=True)
    root = Option(require=False, default="")
    prefix = Option(require=False, default="")
    match = Option(require=False, default="")
    use_time = Option(require=False, default=True, validate=validators.Boolean())
    max_objects = Option(require=False, default=2000, validate=validators.Integer(1, 100000))

    def generate(self):
        rest = splunk.rest_fn(self.service)
        log = splunk.logger(self.service)
        match = (self.match or "").strip("*").lower()
        try:
            et, lt = splunk.search_range(self) if self.use_time else (None, None)
            cl = sources.client(rest, self.service, self.provider, self.account, settings=live.settings(rest))
            if splunk.blank(self.root):
                for r in cl.list_roots():
                    if not match or match in r.lower():
                        yield {"type": "root", "key": r, "name": r, "provider": self.provider, "account": self.account}
                return
            done = splunk.indexed_sources(self.service)
            n = 0
            for row in live.level(cl, self.provider, self.root, "" if splunk.blank(self.prefix) else self.prefix,
                                  et, lt, self.max_objects, done):
                if match and match not in row["key"].lower():
                    continue
                n += 1
                yield dict(row, provider=self.provider, account=self.account, root=self.root)
            if n >= self.max_objects:
                self.write_warning(f"Listing stopped at {self.max_objects} entries. Pick a folder to narrow it.")
        except Exception as e:
            log.error("livels %s/%s/%s: %s", self.provider, self.account, self.root, e)
            self.write_error(str(e))


dispatch(LiveLs, sys.argv, sys.stdin, sys.stdout, __name__)
