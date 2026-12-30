#!/usr/bin/env python
"""| s3accounts : AWS accounts usable by Data Lake Live Search, from the Splunk Add-on for AWS first, then from Settings."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, dispatch  # noqa: E402
from s3live import creds, splunk  # noqa: E402


def mask(v):
    return (v[:4] + "…" + v[-4:]) if v and len(v) > 8 else ("…" if v else "")


@Configuration(type="reporting")
class S3Accounts(GeneratingCommand):
    def generate(self):
        rest = splunk.rest_fn(self.service)
        try:
            accounts, roles = creds.accounts(rest), creds.roles(rest)
        except Exception as e:
            splunk.logger(self.service).error("s3accounts failed: %s", e)
            self.write_error(str(e))
            return
        if not accounts:
            self.write_warning("No AWS account found. Configure the Splunk Add-on for AWS on this search head, "
                               "or add an account in this app's Settings.")
        names = [a["name"] for a in accounts]
        dup = sorted({n for n in names if names.count(n) > 1})
        if dup:  # creds.pick() uses the first match, so the Settings copy is never used
            self.write_warning("Account name(s) %s exist both in the Splunk Add-on for AWS and in this app's Settings; "
                               "the Splunk Add-on for AWS account is used. Rename or delete the copy in Settings."
                               % ", ".join(dup))
        for a in accounts:
            yield {"_time": time.time(), "account": a["name"], "source": a["source"], "key_id": mask(a["key_id"]),
                   "region_category": splunk.CATEGORY.get(a["category"], a["category"]),
                   "instance_role": "yes" if a["iam"] else "no",
                   "iam_roles": [r["name"] for r in roles if r["app"] == a["app"]] or ["none"]}


dispatch(S3Accounts, sys.argv, sys.stdin, sys.stdout, __name__)
