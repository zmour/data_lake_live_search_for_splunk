"""AWS Signature Version 4 (GET/HEAD with an empty body, POST with a JSON body)."""
import datetime
import hashlib
import hmac
from urllib.parse import parse_qsl, quote, urlsplit

EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()


def _hmac(key, msg):
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def signing_key(secret, date, region, service):
    k = _hmac(("AWS4" + secret).encode("utf-8"), date)
    for part in (region, service, "aws4_request"):
        k = _hmac(k, part)
    return k


def sign(method, url, region, service, access_key, secret_key, token=None, headers=None, now=None, payload=b""):
    """Return the headers to send. `url` must already be URI-encoded (S3 keys are encoded once)."""
    u = urlsplit(url)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date = amz_date[:8]
    h = {k.lower(): str(v).strip() for k, v in (headers or {}).items()}
    h["host"] = u.netloc
    h["x-amz-date"] = amz_date
    body_hash = hashlib.sha256(payload).hexdigest() if payload else EMPTY_SHA256
    if service == "s3":
        h["x-amz-content-sha256"] = body_hash
    if token:
        h["x-amz-security-token"] = token
    query = "&".join(
        quote(k, safe="-_.~") + "=" + quote(v, safe="-_.~")
        for k, v in sorted(parse_qsl(u.query, keep_blank_values=True))
    )
    names = sorted(h)
    canonical = "\n".join([
        method, u.path or "/", query,
        "".join(f"{n}:{h[n]}\n" for n in names), ";".join(names), body_hash,
    ])
    scope = f"{date}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    sig = hmac.new(signing_key(secret_key, date, region, service), to_sign.encode(), hashlib.sha256).hexdigest()
    h["authorization"] = (f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
                          f"SignedHeaders={';'.join(names)}, Signature={sig}")
    return h
