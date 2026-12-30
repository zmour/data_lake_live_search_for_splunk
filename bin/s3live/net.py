"""Small HTTP layer shared by the Azure, Google, Athena and AI clients (same proxy rules as the AWS client)."""
import json
import urllib.error
import urllib.request
from urllib.parse import urlencode

from .aws import build_opener  # noqa: F401  re-exported for the other clients


class HttpError(Exception):
    def __init__(self, code, message, status=None):
        super().__init__(f"{code}: {message}")
        self.code, self.status = code, status


def request(opener, method, url, headers=None, body=None, timeout=30):
    """Returns (status, headers, bytes). Raises HttpError with the service's own error text when it sends one."""
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
        headers = dict(headers or {}, **{"Content-Type": "application/json"})
    elif isinstance(body, str):
        body = body.encode()
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        raw = e.read() or b""
        msg = e.reason
        try:
            j = json.loads(raw)
            err = j.get("error", j)
            if isinstance(err, dict):
                msg = err.get("message") or err.get("error_description") or err.get("Message") or msg
            elif isinstance(err, str):
                msg = j.get("error_description") or err
            msg = j.get("Message", msg) if isinstance(j, dict) and "Message" in j else msg
        except ValueError:
            text = raw.decode("utf-8", "replace")
            if "<Message>" in text:
                msg = text.split("<Message>", 1)[1].split("</Message>", 1)[0]
        raise HttpError(f"HTTP{e.code}", str(msg)[:400], e.code)
    except urllib.error.URLError as e:
        raise HttpError("ConnectionError", str(e.reason))


def get_json(opener, url, headers=None, timeout=30):
    return json.loads(request(opener, "GET", url, headers, timeout=timeout)[2] or b"{}")


def post_form(opener, url, fields, timeout=30):
    body = urlencode(fields).encode()
    st, h, b = request(opener, "POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, body, timeout)
    return json.loads(b or b"{}")
