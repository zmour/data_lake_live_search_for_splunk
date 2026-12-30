#!/usr/bin/env python
"""| s3cat account=<name> bucket=<b> key=<key>                       read one file
   | s3cat account=<name> bucket=<b> scope=all prefix=<p> match=<t>   read the files a listing shows
Returns one event per line (or per CloudTrail record). Nothing is indexed unless the search pipes into collect.

When the dashboard uses it to index (for_index=true), it only emits events if run_id carries a fresh click
for exactly these settings, so changing a filter never sends data to an index on its own."""
import email.utils
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import creds, parse, splunk, timekeys  # noqa: E402
from s3live.aws import AwsError  # noqa: E402

RUN_TTL = 300  # seconds a click on Run stays valid


def run_signature(*parts):
    """Same value as md5(...) in the dashboard's Run search."""
    return hashlib.md5("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()


def run_ok(run_id, signature, now):
    try:
        clicked, sig = run_id.split("|", 1)
        return sig == signature and 0 <= now - float(clicked) <= RUN_TTL
    except (AttributeError, ValueError):
        return False


@Configuration()
class S3Cat(GeneratingCommand):
    account = Option(require=True)
    role = Option(require=False, default="none")
    bucket = Option(require=True)
    key = Option(require=False, default="none")
    scope = Option(require=False, default="file", validate=validators.Set("file", "all"))
    prefix = Option(require=False, default="")
    match = Option(require=False, default="")
    max_events = Option(require=False, default=10000, validate=validators.Integer(1, 1000000))
    max_files = Option(require=False, default=100, validate=validators.Integer(1, 10000))
    max_mb = Option(require=False, default=50, validate=validators.Integer(1, 2048))
    skip_indexed = Option(require=False, default=False, validate=validators.Boolean())
    for_index = Option(require=False, default=False, validate=validators.Boolean())
    run_id = Option(require=False, default="")
    target_index = Option(require=False, default="")
    target_sourcetype = Option(require=False, default="")
    testmode = Option(require=False, default="true")
    use_time = Option(require=False, default=True, validate=validators.Boolean())
    period = Option(require=False, default="")
    from_utc = Option(require=False, default="")
    to_utc = Option(require=False, default="")  # time picker values, part of the Run signature

    def generate(self):
        log = splunk.logger(self.service)
        if self.for_index:
            sig = run_signature(self.account, self.role, self.bucket, self.key, self.scope, self.prefix, self.match,
                                self.target_index, self.target_sourcetype, self.testmode, self.period)
            if not run_ok(self.run_id, sig, time.time()):
                self.write_warning("Nothing sent. Settings changed or the click is too old: click Run to confirm.")
                return
        if self.scope == "file" and splunk.blank(self.key):
            self.write_warning("Pick a file in the list.")
            return
        try:
            et, lt = splunk.search_range(self) if self.use_time else (None, None)
        except ValueError as e:
            self.write_error(str(e))
            return
        try:
            c = creds.client(splunk.rest_fn(self.service), self.account, None if splunk.blank(self.role) else self.role)
            if self.scope == "file":
                keys = [self.key]
            else:
                prefix = "" if splunk.blank(self.prefix) else self.prefix
                match = "" if splunk.blank(self.match) else self.match.strip("*").lower()
                listing = (timekeys.scan(c, self.bucket, prefix, et, lt, 100000) if et is not None or lt is not None
                           else c.list_objects(self.bucket, prefix, None, 100000))
                keys = [o["key"] for o in listing
                        if "key" in o and not o["key"].endswith("/") and (not match or match in o["key"].lower())]
        except (creds.CredError, AwsError) as e:
            log.error("s3cat bucket=%s: %s", self.bucket, e)
            self.write_error(str(e))
            return
        if len(keys) > self.max_files:
            self.write_warning(f"{len(keys)} files match; reading the first {self.max_files} (max_files).")
            keys = keys[: self.max_files]
        if self.skip_indexed:
            done = splunk.indexed_sources(self.service)
            before = len(keys)
            keys = [k for k in keys if f"s3://{self.bucket}/{k}" not in done]
            if before - len(keys):
                self.write_warning(f"{before - len(keys)} file(s) already indexed were skipped.")
        left = self.max_events
        for k in keys:
            if left <= 0:
                self.write_warning(f"Stopped at {self.max_events} events (max_events).")
                return
            try:
                body, meta = c.get_object(self.bucket, k, self.max_mb * 1024 * 1024)
            except AwsError as e:
                log.error("s3cat %s/%s: %s", self.bucket, k, e)
                self.write_warning(f"{k}: {e}")
                continue
            try:
                fallback = email.utils.parsedate_to_datetime(meta["last_modified"]).timestamp()
            except (TypeError, ValueError):
                fallback = time.time()
            src, st = f"s3://{self.bucket}/{k}", parse.sourcetype_for(k)
            kept = 0
            try:
                for t, raw in parse.events(body, fallback, 10 ** 9):
                    if (et is not None and t < et) or (lt is not None and t >= lt):
                        continue
                    if left <= 0:
                        break
                    left -= 1
                    kept += 1
                    yield {"_time": t, "_raw": raw, "source": src, "sourcetype": st, "host": self.bucket,
                           "s3_account": self.account, "s3_bucket": self.bucket, "s3_key": k}
            except ValueError as e:
                self.write_warning(f"{k}: {e}")
            if not kept and self.scope == "file":
                self.write_warning("No event of this file falls in the selected period.")


dispatch(S3Cat, sys.argv, sys.stdin, sys.stdout, __name__)
