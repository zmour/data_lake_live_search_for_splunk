"""Minimal read-only AWS client: STS AssumeRole, S3 ListBuckets, ListObjectsV2, HeadObject, GetObject."""
import base64
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlencode

from . import sigv4

SUFFIX = {"1": "amazonaws.com", "2": "amazonaws.com", "4": "amazonaws.com.cn"}
DEFAULT_REGION = {"1": "us-east-1", "2": "us-gov-west-1", "4": "cn-north-1"}


class AwsError(Exception):
    def __init__(self, code, message, status=None):
        super().__init__(f"{code}: {message}")
        self.code, self.status = code, status


class _ProxyAlways(urllib.request.ProxyHandler):
    """ProxyHandler that also proxies hosts listed in NO_PROXY: the configured proxy applies to every AWS call."""

    def proxy_open(self, req, proxy, type):
        proxy_type, user, password, hostport = urllib.request._parse_proxy(proxy)
        if user and password:
            raw = f"{unquote(user)}:{unquote(password)}".encode()
            req.add_header("Proxy-authorization", "Basic " + base64.b64encode(raw).decode("ascii"))
        req.set_proxy(unquote(hostport), proxy_type or req.type)
        return None


def build_opener(proxy=None):
    """proxy: dict(type, host, port, username, password, rdns) or None. Every AWS call goes through it."""
    handlers = [urllib.request.HTTPSHandler(context=ssl.create_default_context()),
                urllib.request.ProxyHandler({})]  # never pick up proxy settings from the environment
    if proxy and proxy.get("host"):
        ptype = (proxy.get("type") or "http").lower()
        if ptype.startswith("socks"):
            import socks
            from sockshandler import SocksiPyHandler
            kind = socks.SOCKS5 if ptype == "socks5" else socks.SOCKS4
            handlers = [SocksiPyHandler(kind, proxy["host"], int(proxy.get("port") or 1080),
                                        rdns=bool(proxy.get("rdns")), username=proxy.get("username") or None,
                                        password=proxy.get("password") or None)]
        else:
            auth = ""
            if proxy.get("username"):
                auth = quote(proxy["username"], safe="") + ":" + quote(proxy.get("password") or "", safe="") + "@"
            url = f"http://{auth}{proxy['host']}:{proxy.get('port') or 8080}"
            handlers.append(_ProxyAlways({"http": url, "https": url}))
    return urllib.request.build_opener(*handlers)


def _strip_ns(root):
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


class Client:
    def __init__(self, access_key, secret_key, token=None, category="1", region=None, opener=None, timeout=30, endpoint=None):
        self.endpoint = endpoint.rstrip("/") if endpoint else None  # path-style test or S3-compatible endpoint
        self.ak, self.sk, self.token = access_key, secret_key, token
        self.category = str(category or "1")
        self.suffix = SUFFIX.get(self.category, "amazonaws.com")
        self.region = region or DEFAULT_REGION.get(self.category, "us-east-1")
        self.opener = opener or build_opener()
        self.timeout = timeout
        self._regions = {}
        self.path_style = True  # S3-compatible stores: bucket in the path unless the connection says otherwise

    # -- transport ---------------------------------------------------------
    def _call(self, method, url, region, service, headers=None):
        h = sigv4.sign(method, url, region, service, self.ak, self.sk, self.token, headers)
        req = urllib.request.Request(url, method=method, headers=h)
        try:
            with self.opener.open(req, timeout=self.timeout) as r:
                return r.status, dict(r.headers), (r.read() if method != "HEAD" else b"")
        except urllib.error.HTTPError as e:
            body = e.read() if method != "HEAD" else b""
            code, msg = f"HTTP{e.code}", e.reason
            if body:
                try:
                    root = _strip_ns(ET.fromstring(body))
                    code = root.findtext(".//Code") or code
                    msg = root.findtext(".//Message") or msg
                except ET.ParseError:
                    pass
            err = AwsError(code, msg, e.code)
            err.headers = dict(e.headers or {})
            raise err
        except urllib.error.URLError as e:
            raise AwsError("ConnectionError", str(e.reason))

    # -- STS -----------------------------------------------------------------
    def assume_role(self, arn, external_id=None, session="s3_live_search"):
        q = {"Action": "AssumeRole", "Version": "2011-06-15", "RoleArn": arn, "RoleSessionName": session,
             "DurationSeconds": "900"}
        if external_id:
            q["ExternalId"] = external_id
        base = self.endpoint or f"https://sts.{self.region}.{self.suffix}"
        _, _, body = self._call("GET", f"{base}/?{urlencode(q, quote_via=quote)}", self.region, "sts")
        c = _strip_ns(ET.fromstring(body)).find(".//Credentials")
        if c is None:
            raise AwsError("AssumeRoleFailed", "no credentials in STS response")
        return Client(c.findtext("AccessKeyId"), c.findtext("SecretAccessKey"), c.findtext("SessionToken"),
                      self.category, self.region, self.opener, self.timeout, self.endpoint)

    # -- S3 ------------------------------------------------------------------
    def _url(self, bucket, region, key="", query=None):
        q = ("?" + urlencode(query, quote_via=quote)) if query else ""
        path = quote(key, safe="/~")
        if self.endpoint:
            if not self.path_style:
                scheme, _, host = self.endpoint.partition("://")
                return f"{scheme}://{bucket}.{host}/{path}{q}"
            return f"{self.endpoint}/{bucket}/{path}{q}"
        if "." in bucket:  # dotted names break the TLS wildcard of virtual-hosted URLs
            return f"https://s3.{region}.{self.suffix}/{bucket}/{path}{q}"
        return f"https://{bucket}.s3.{region}.{self.suffix}/{path}{q}"

    def list_buckets(self):
        _, _, body = self._call("GET", (self.endpoint or f"https://s3.{self.region}.{self.suffix}") + "/", self.region, "s3")
        root = _strip_ns(ET.fromstring(body))
        return [{"bucket": b.findtext("Name"), "created": b.findtext("CreationDate")} for b in root.iter("Bucket")]

    def bucket_region(self, bucket):
        if self.endpoint:  # S3-compatible stores answer in the account region
            return self.region
        if bucket not in self._regions:
            try:
                _, h, _ = self._call("HEAD", self._url(bucket, self.region), self.region, "s3")
            except AwsError as e:  # S3 sends the bucket region even on 301/403
                h = getattr(e, "headers", {}) or {}
                if e.status not in (301, 400, 403):
                    raise
            hl = {k.lower(): v for k, v in h.items()}
            self._regions[bucket] = hl.get("x-amz-bucket-region") or self.region
        return self._regions[bucket]

    def list_objects(self, bucket, prefix="", delimiter=None, limit=5000):
        """Yield folders ({'folder': ...}) and files ({'key', 'size', 'last_modified', 'storage_class'})."""
        region = self.bucket_region(bucket)
        token, n = None, 0
        while True:
            q = {"list-type": "2", "max-keys": str(min(1000, max(1, limit - n)))}
            if prefix:
                q["prefix"] = prefix
            if delimiter:
                q["delimiter"] = delimiter
            if token:
                q["continuation-token"] = token
            _, _, body = self._call("GET", self._url(bucket, region, query=q), region, "s3")
            root = _strip_ns(ET.fromstring(body))
            for p in root.iter("CommonPrefixes"):
                yield {"folder": p.findtext("Prefix")}
            for c in root.iter("Contents"):
                n += 1
                yield {"key": c.findtext("Key"), "size": int(c.findtext("Size") or 0),
                       "last_modified": c.findtext("LastModified"), "storage_class": c.findtext("StorageClass") or "STANDARD"}
                if n >= limit:
                    return
            token = root.findtext("NextContinuationToken")
            if root.findtext("IsTruncated") != "true" or not token:
                return

    def head_object(self, bucket, key):
        region = self.bucket_region(bucket)
        _, h, _ = self._call("HEAD", self._url(bucket, region, key), region, "s3")
        hl = {k.lower(): v for k, v in h.items()}
        return {"size": int(hl.get("content-length", 0)), "storage_class": hl.get("x-amz-storage-class", "STANDARD"),
                "last_modified": hl.get("last-modified")}

    def get_object(self, bucket, key, max_bytes):
        meta = self.head_object(bucket, key)
        if meta["storage_class"] in ("GLACIER", "DEEP_ARCHIVE"):
            raise AwsError("NeedsRestore", f"{key} is in {meta['storage_class']}; restore it first")
        if meta["size"] > max_bytes:
            raise AwsError("FileTooLarge", f"{key} is {meta['size']} bytes, limit is {max_bytes}")
        region = self.bucket_region(bucket)
        _, _, body = self._call("GET", self._url(bucket, region, key), region, "s3")
        return body, meta
