#!/usr/bin/env python
"""| s3buckets account=<name> [role=<iam role>] : buckets the account can list."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch  # noqa: E402
from s3live import creds, splunk  # noqa: E402
from s3live.aws import AwsError  # noqa: E402


@Configuration(type="reporting")
class S3Buckets(GeneratingCommand):
    account = Option(require=True)
    role = Option(require=False, default="none")

    def generate(self):
        try:
            c = creds.client(splunk.rest_fn(self.service), self.account, None if splunk.blank(self.role) else self.role)
            buckets = c.list_buckets()
        except (creds.CredError, AwsError) as e:
            splunk.logger(self.service).error("s3buckets account=%s: %s", self.account, e)
            self.write_error(str(e))
            return
        for b in sorted(buckets, key=lambda x: x["bucket"]):
            yield {"bucket": b["bucket"], "created": b["created"], "account": self.account}


dispatch(S3Buckets, sys.argv, sys.stdin, sys.stdout, __name__)
