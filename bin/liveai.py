#!/usr/bin/env python
"""| liveai question="<text>" [context_b64=<base64 events>] [read="<the read command>"] [provider=<override>]
Asks the AI assistant about log events. Uses the Splunk AI Toolkit's default LLM when it is installed,
otherwise the model set in Settings › AI assistant (OpenAI-compatible, Azure OpenAI, Anthropic, Bedrock).
IPs, e-mails and account IDs are masked before sending unless masking is turned off."""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from splunklib.searchcommands import Configuration, GeneratingCommand, Option, dispatch  # noqa: E402
from s3live import ai, splunk  # noqa: E402


@Configuration(type="reporting")
class LiveAI(GeneratingCommand):
    question = Option(require=True)
    context_b64 = Option(require=False, default="")
    read = Option(require=False, default="")
    provider = Option(require=False, default="")

    def generate(self):
        rest = splunk.rest_fn(self.service)
        try:
            ctx = base64.b64decode(self.context_b64).decode("utf-8", "replace") if self.context_b64 else ""
            t = time.time()
            text, model = ai.answer(self.service, rest, splunk.APP, self.question, ctx, self.read, self.provider or None)
            yield {"_time": time.time(), "answer": text, "model": model, "seconds": round(time.time() - t, 1)}
        except Exception as e:
            splunk.logger(self.service).error("liveai: %s", e)
            self.write_error(str(e))


dispatch(LiveAI, sys.argv, sys.stdin, sys.stdout, __name__)
