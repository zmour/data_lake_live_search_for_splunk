#!/usr/bin/env python
"""| livequery provider=snowflake|bigquery|athena account=<name> (table=<db.schema.table> | query="<SQL>") [limit=<n>]
Reads a lakehouse table (rows of the search period when it has a timestamp column) or runs a read-only SQL
query, and returns the rows as events. Snowflake goes through the Splunk DB Connect connection."""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import live, parse, sources, splunk  # noqa: E402

READ_ONLY = re.compile(r"^\s*(select|with|show|describe|desc)\b", re.I)


def epoch(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return parse._to_epoch(v) if v else None
    except Exception:
        return None


@Configuration()
class LiveQuery(GeneratingCommand):
    provider = Option(require=True, validate=validators.Set("snowflake", "bigquery", "athena"))
    account = Option(require=True)
    table = Option(require=False, default="")
    query = Option(require=False, default="")
    time_field = Option(require=False, default="")
    limit = Option(require=False, default=1000, validate=validators.Integer(1, 100000))

    def generate(self):
        rest = splunk.rest_fn(self.service)
        try:
            et, lt = splunk.search_range(self)
            cl = sources.client(rest, self.service, self.provider, self.account, settings=live.settings(rest))
            if not splunk.blank(self.query):
                if not READ_ONLY.match(self.query):
                    self.write_error("Only read-only SQL (SELECT, WITH, SHOW, DESCRIBE) is allowed.")
                    return
                rows, col = cl.query(self.query, self.limit), (None if splunk.blank(self.time_field) else self.time_field)
                src = f"{self.provider}://query"
            elif not splunk.blank(self.table):
                rows, col = cl.select(self.table, et, lt, self.limit)
                col = col if splunk.blank(self.time_field) else self.time_field
                src = f"{self.provider}://{self.table}"
            else:
                self.write_error("Give table=<name> or query=\"<SQL>\".")
                return
        except Exception as e:
            splunk.logger(self.service).error("livequery %s/%s: %s", self.provider, self.account, e)
            self.write_error(str(e))
            return
        now = time.time()
        for r in rows:
            t = epoch(r.get(col)) if col else None
            yield {"_time": t or now, "_raw": json.dumps(r, default=str, separators=(",", ":")), "source": src,
                   "sourcetype": f"{self.provider}:table", "host": self.account,
                   "live_provider": self.provider, "live_account": self.account, "live_root": self.table or "query"}


dispatch(LiveQuery, sys.argv, sys.stdin, sys.stdout, __name__)
