#!/usr/bin/env python
"""| livesearch [provider=<type|*>] [account=<name|*>] [root=<name|*>] [prefix=<folder/>] [file=<text>]
              [delay=<minutes>] [max_files=<n>] [max_events=<n>] [max_mb=<n>] [workers=<n>]
Reads the log files of the search period from every matching object store (S3, S3-compatible, Azure Blob /
ADLS Gen2, Google Cloud Storage) in parallel and returns their lines as events. Nothing is indexed.
Wildcards work for account and root. delay moves the end of the period back by that many minutes."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import live, splunk  # noqa: E402


@Configuration()
class LiveSearch(GeneratingCommand):
    provider = Option(require=False, default="*")
    account = Option(require=False, default="*")
    root = Option(require=False, default="*")
    prefix = Option(require=False, default="")
    file = Option(require=False, default="")
    delay = Option(require=False, default=None, validate=validators.Integer(0, 1440))
    max_files = Option(require=False, default=None, validate=validators.Integer(1, 10000))
    max_events = Option(require=False, default=None, validate=validators.Integer(1, 1000000))
    max_mb = Option(require=False, default=None, validate=validators.Integer(1, 2048))
    workers = Option(require=False, default=None, validate=validators.Integer(1, 32))
    from_utc = Option(require=False, default="")
    to_utc = Option(require=False, default="")

    def generate(self):
        rest = splunk.rest_fn(self.service)
        log = splunk.logger(self.service)
        cfg = live.settings(rest)
        for k in ("max_files", "max_events", "max_mb", "workers"):
            if getattr(self, k) is not None:
                cfg[k] = getattr(self, k)
        try:
            et, lt = splunk.search_range(self)
        except ValueError as e:
            self.write_error(str(e))
            return
        et, lt = live.shift(et, lt, 0 if self.delay is None else self.delay)
        warns = []
        files = live.plan(rest, self.service, self.provider, self.account, self.root,
                          "" if splunk.blank(self.prefix) else self.prefix, self.file, et, lt, cfg, warns.append)
        if len(files) > cfg["max_files"]:
            warns.append(f"{len(files)} files match; reading the newest {cfg['max_files']} (max_files).")
            files = files[: cfg["max_files"]]
        for e in live.read(files, et, lt, cfg, warns.append, log):
            yield e
        for w in warns[:10]:
            self.write_warning(w)


dispatch(LiveSearch, sys.argv, sys.stdin, sys.stdout, __name__)
