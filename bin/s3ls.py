#!/usr/bin/env python
"""| s3ls account=<name> bucket=<b> [prefix=<p>] [match=<text>] [recursive=true] [folders_only=false]
Lists folders and files without reading them."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch, validators  # noqa: E402
from s3live import creds, parse, splunk, timekeys  # noqa: E402
from s3live.aws import AwsError  # noqa: E402


@Configuration(type="reporting")
class S3Ls(GeneratingCommand):
    account = Option(require=True)
    role = Option(require=False, default="none")
    bucket = Option(require=True)
    prefix = Option(require=False, default="")
    match = Option(require=False, default="")
    recursive = Option(require=False, default=True, validate=validators.Boolean())
    folders_only = Option(require=False, default=False, validate=validators.Boolean())
    max_objects = Option(require=False, default=5000, validate=validators.Integer(1, 100000))
    use_time = Option(require=False, default=True, validate=validators.Boolean())
    from_utc = Option(require=False, default="")
    to_utc = Option(require=False, default="")

    def generate(self):
        prefix = "" if splunk.blank(self.prefix) else self.prefix
        match = "" if splunk.blank(self.match) else self.match.strip("*").lower()
        try:
            et, lt = splunk.search_range(self) if self.use_time else (None, None)
        except ValueError as e:
            self.write_error(str(e))
            return
        timed = et is not None or lt is not None
        try:
            c = creds.client(splunk.rest_fn(self.service), self.account, None if splunk.blank(self.role) else self.role)
            if timed and (self.recursive or self.folders_only):
                items = list(timekeys.scan(c, self.bucket, prefix, et, lt, self.max_objects))
            else:
                items = list(c.list_objects(self.bucket, prefix, None if self.recursive or self.folders_only else "/",
                                            self.max_objects))
                if timed:  # one level only: keep what can hold events of the period
                    items = [i for i in items if (timekeys.folder_window(i["folder"]) if "folder" in i
                             else timekeys.key_window(i["key"])) is None
                             or timekeys.overlaps(timekeys.folder_window(i["folder"]) if "folder" in i
                                                  else timekeys.key_window(i["key"]), et, lt)]
        except (creds.CredError, AwsError) as e:
            splunk.logger(self.service).error("s3ls bucket=%s: %s", self.bucket, e)
            self.write_error(str(e))
            return
        if len([i for i in items if "key" in i]) >= self.max_objects:
            self.write_warning(f"Listing stopped at {self.max_objects} objects. Pick a folder to narrow it.")
        if self.folders_only:
            counts = {}
            for i in items:
                if "key" in i and "/" in i["key"]:
                    f = i["key"].rsplit("/", 1)[0] + "/"
                    counts[f] = counts.get(f, 0) + 1
            for f in sorted(counts):
                if not match or match in f.lower():
                    yield {"folder": f, "files": counts[f]}
            return
        done = splunk.indexed_sources(self.service)
        for i in items:
            if "folder" in i:
                if not match or match in i["folder"].lower():
                    yield {"key": i["folder"], "type": "folder"}
                continue
            k = i["key"]
            if match and match not in k.lower() or k.endswith("/"):
                continue
            src = f"s3://{self.bucket}/{k}"
            w = i.get("window") or timekeys.key_window(k)
            kt = timekeys.key_time(k)
            day = parse.iso(kt) if kt else i["last_modified"][:19] + "Z"
            yield {"key": k, "type": "file",
                   "file_time": day, "time_from": i.get("time_from", "key" if w else ""), "name": k.rsplit("/", 1)[-1], "folder": k.rsplit("/", 1)[0] + "/" if "/" in k else "",
                   "date_utc": day,
                   "size_kb": round(i["size"] / 1024, 1), "last_modified": i["last_modified"], "storage_class": i["storage_class"],
                   "sourcetype": parse.sourcetype_for(k), "indexed": "yes" if src in done else "no", "source": src}


dispatch(S3Ls, sys.argv, sys.stdin, sys.stdout, __name__)
