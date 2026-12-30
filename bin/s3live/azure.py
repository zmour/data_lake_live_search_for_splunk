"""Read-only Azure Blob Storage client (works for ADLS Gen2 accounts too: they answer the Blob API).

Auth: Shared Key (account key), SAS token, anonymous, or a service principal (Microsoft Entra ID token),
the same options the Splunk Add-on for Microsoft Cloud Services stores."""
import base64
import email.utils
import hashlib
import hmac
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlencode, parse_qsl

from .net import HttpError, request, post_form, get_json

VERSION = "2021-08-06"
CLOUDS = {  # account_class_type of the add-on -> (blob suffix, login host, ARM host)
    "public": ("core.windows.net", "login.microsoftonline.com", "management.azure.com"),
    "gov": ("core.usgovcloudapi.net", "login.microsoftonline.us", "management.usgovcloudapi.net"),
    "china": ("core.chinacloudapi.cn", "login.chinacloudapi.cn", "management.chinacloudapi.cn"),
}


def cloud_of(class_type):
    return {"2": "gov", "3": "china", "4": "china"}.get(str(class_type or "1"), "public")


def _iso(rfc1123):
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(email.utils.parsedate_to_datetime(rfc1123).timestamp()))
    except (TypeError, ValueError):
        return None


class EntraToken:
    """Client-credentials token of a service principal, cached until a minute before expiry."""

    def __init__(self, opener, tenant, client_id, secret, cloud="public", timeout=30):
        self.opener, self.tenant, self.cid, self.secret, self.timeout = opener, tenant, client_id, secret, timeout
        self.login = CLOUDS[cloud][1]
        self._cache = {}

    def get(self, scope):
        tok, exp = self._cache.get(scope, (None, 0))
        if tok and exp - 60 > time.time():
            return tok
        j = post_form(self.opener, f"https://{self.login}/{self.tenant}/oauth2/v2.0/token",
                      {"grant_type": "client_credentials", "client_id": self.cid, "client_secret": self.secret,
                       "scope": scope}, self.timeout)
        if "access_token" not in j:
            raise HttpError("TokenError", j.get("error_description") or "no token returned")
        self._cache[scope] = (j["access_token"], time.time() + int(j.get("expires_in", 3600)))
        return j["access_token"]


class BlobClient:
    """One storage account. auth: ('key', b64key) | ('sas', token) | ('none', None) | ('entra', EntraToken)."""

    def __init__(self, account, auth, opener, cloud="public", timeout=30):
        self.account, self.kind, self.secret = account, auth[0], auth[1]
        self.opener, self.timeout = opener, timeout
        self.base = f"https://{account}.blob.{CLOUDS[cloud][0]}"

    def _send(self, method, path, query=None, headers=None):
        q = dict(query or {})
        if self.kind == "sas":
            q.update(dict(parse_qsl(self.secret.lstrip("?"), keep_blank_values=True)))
        url = self.base + quote(path, safe="/~") + ("?" + urlencode(q, quote_via=quote) if q else "")
        h = {"x-ms-version": VERSION, "x-ms-date": email.utils.formatdate(usegmt=True)}
        h.update(headers or {})
        if self.kind == "key":
            h["Authorization"] = "SharedKey %s:%s" % (self.account, self._shared_key(method, quote(path, safe="/~"), query or {}, h))
        elif self.kind == "entra":
            h["Authorization"] = "Bearer " + self.secret.get("https://storage.azure.com/.default")
        return request(self.opener, method, url, h, timeout=self.timeout)

    def _shared_key(self, method, path, query, h):
        xms = "".join(f"{k.lower()}:{v}\n" for k, v in sorted(h.items(), key=lambda kv: kv[0].lower())
                      if k.lower().startswith("x-ms-"))
        res = f"/{self.account}{path}" + "".join(f"\n{k.lower()}:{v}" for k, v in sorted(query.items(), key=lambda kv: kv[0].lower()))
        std = [h.get(n, "") for n in ("Content-Encoding", "Content-Language", "Content-Length", "Content-MD5",
                                      "Content-Type", "Date", "If-Modified-Since", "If-Match", "If-None-Match",
                                      "If-Unmodified-Since", "Range")]
        to_sign = method + "\n" + "\n".join(std) + "\n" + xms + res
        key = base64.b64decode(self.secret)
        return base64.b64encode(hmac.new(key, to_sign.encode("utf-8"), hashlib.sha256).digest()).decode()

    @staticmethod
    def _xml(body):
        return ET.fromstring(body)

    def list_roots(self):
        """Containers of the account."""
        out, marker = [], None
        while True:
            q = {"comp": "list", "maxresults": "5000"}
            if marker:
                q["marker"] = marker
            root = self._xml(self._send("GET", "/", q)[2])
            out += [c.findtext("Name") for c in root.iter("Container")]
            marker = root.findtext("NextMarker")
            if not marker:
                return out

    def list_objects(self, container, prefix="", delimiter=None, limit=5000):
        marker, n = None, 0
        while True:
            q = {"restype": "container", "comp": "list", "maxresults": str(min(5000, max(1, limit - n)))}
            if prefix:
                q["prefix"] = prefix
            if delimiter:
                q["delimiter"] = delimiter
            if marker:
                q["marker"] = marker
            root = self._xml(self._send("GET", "/" + container, q)[2])
            for p in root.iter("BlobPrefix"):
                yield {"folder": p.findtext("Name")}
            for b in root.iter("Blob"):
                pr = b.find("Properties")
                n += 1
                yield {"key": b.findtext("Name"), "size": int((pr.findtext("Content-Length") if pr is not None else 0) or 0),
                       "last_modified": _iso(pr.findtext("Last-Modified")) if pr is not None else None,
                       "storage_class": (pr.findtext("AccessTier") if pr is not None else None) or "Hot"}
                if n >= limit:
                    return
            marker = root.findtext("NextMarker")
            if not marker:
                return

    def get_object(self, container, key, max_bytes):
        st, h, _ = self._send("HEAD", f"/{container}/{key}")
        hl = {k.lower(): v for k, v in h.items()}
        size = int(hl.get("content-length", 0))
        tier = hl.get("x-ms-access-tier", "Hot")
        if tier == "Archive":
            raise HttpError("NeedsRehydrate", f"{key} is in the Archive tier; rehydrate it first")
        if size > max_bytes:
            raise HttpError("FileTooLarge", f"{key} is {size} bytes, limit is {max_bytes}")
        body = self._send("GET", f"/{container}/{key}")[2]
        return body, {"size": size, "last_modified": hl.get("last-modified"), "storage_class": tier}


class EntraClient:
    """A service principal of the add-on: every storage account it can see through Azure Resource Manager.
    Roots are 'storageaccount/container'."""

    def __init__(self, token, opener, cloud="public", timeout=30):
        self.token, self.opener, self.cloud, self.timeout = token, opener, cloud, timeout
        self.arm = "https://" + CLOUDS[cloud][2]
        self._acc = {}

    def _arm(self, path):
        url, out = self.arm + path, []
        while url:
            j = get_json(self.opener, url, {"Authorization": "Bearer " + self.token.get(self.arm + "/.default")}, self.timeout)
            out += j.get("value", [])
            url = j.get("nextLink")
        return out

    def storage_accounts(self):
        names = []
        for s in self._arm("/subscriptions?api-version=2020-01-01"):
            for a in self._arm(f"/subscriptions/{s['subscriptionId']}/providers/Microsoft.Storage/storageAccounts?api-version=2023-01-01"):
                names.append(a["name"])
        return sorted(set(names))

    def _blob(self, account):
        if account not in self._acc:
            self._acc[account] = BlobClient(account, ("entra", self.token), self.opener, self.cloud, self.timeout)
        return self._acc[account]

    def list_roots(self):
        out = []
        for a in self.storage_accounts():
            try:
                out += [f"{a}/{c}" for c in self._blob(a).list_roots()]
            except HttpError:
                continue  # no data-plane role on this account
        return out

    @staticmethod
    def _split(root):
        a, _, c = root.partition("/")
        if not c:
            raise HttpError("BadRoot", "use storageaccount/container")
        return a, c

    def list_objects(self, root, prefix="", delimiter=None, limit=5000):
        a, c = self._split(root)
        return self._blob(a).list_objects(c, prefix, delimiter, limit)

    def get_object(self, root, key, max_bytes):
        a, c = self._split(root)
        return self._blob(a).get_object(c, key, max_bytes)
