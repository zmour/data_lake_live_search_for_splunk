"""Read-only Google Cloud Storage and BigQuery clients, authenticated with the service account JSON
stored by the Splunk Add-on for Google Cloud Platform (or added in this app)."""
import base64
import json
import time
from urllib.parse import quote, urlencode

from . import rsasign
from .net import HttpError, request, get_json, post_form

SCOPES = "https://www.googleapis.com/auth/devstorage.read_only https://www.googleapis.com/auth/bigquery"


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


class Token:
    def __init__(self, sa, opener, timeout=30):
        if isinstance(sa, str):
            sa = json.loads(sa)
        if sa.get("type") not in (None, "service_account"):
            raise HttpError("Unsupported", "only service account keys are supported (not external accounts)")
        self.sa, self.opener, self.timeout = sa, opener, timeout
        self.key = rsasign.load_key(sa["private_key"])
        self.tok, self.exp = None, 0

    @property
    def project(self):
        return self.sa.get("project_id")

    def get(self):
        if self.tok and self.exp - 60 > time.time():
            return self.tok
        now = int(time.time())
        uri = self.sa.get("token_uri") or "https://oauth2.googleapis.com/token"
        head = _b64(json.dumps({"alg": "RS256", "typ": "JWT", "kid": self.sa.get("private_key_id", "")}).encode())
        claims = _b64(json.dumps({"iss": self.sa["client_email"], "scope": SCOPES, "aud": uri,
                                  "iat": now, "exp": now + 3600}).encode())
        signing = f"{head}.{claims}".encode()
        jwt = f"{head}.{claims}.{_b64(rsasign.sign(signing, self.key))}"
        j = post_form(self.opener, uri, {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt}, self.timeout)
        if "access_token" not in j:
            raise HttpError("TokenError", j.get("error_description") or "no token returned")
        self.tok, self.exp = j["access_token"], now + int(j.get("expires_in", 3600))
        return self.tok

    def h(self):
        return {"Authorization": "Bearer " + self.get()}


class GcsClient:
    API = "https://storage.googleapis.com/storage/v1"

    def __init__(self, token, opener, timeout=30, project=None):
        self.t, self.opener, self.timeout = token, opener, timeout
        self.project = project or token.project

    def list_roots(self):
        out, page = [], None
        while True:
            q = {"project": self.project, "maxResults": "1000", "fields": "items(name),nextPageToken"}
            if page:
                q["pageToken"] = page
            j = get_json(self.opener, f"{self.API}/b?{urlencode(q)}", self.t.h(), self.timeout)
            out += [b["name"] for b in j.get("items", [])]
            page = j.get("nextPageToken")
            if not page:
                return out

    def list_objects(self, bucket, prefix="", delimiter=None, limit=5000):
        page, n = None, 0
        while True:
            q = {"maxResults": str(min(1000, max(1, limit - n))),
                 "fields": "items(name,size,updated,storageClass),prefixes,nextPageToken"}
            if prefix:
                q["prefix"] = prefix
            if delimiter:
                q["delimiter"] = delimiter
            if page:
                q["pageToken"] = page
            j = get_json(self.opener, f"{self.API}/b/{quote(bucket, safe='')}/o?{urlencode(q)}", self.t.h(), self.timeout)
            for p in j.get("prefixes", []):
                yield {"folder": p}
            for o in j.get("items", []):
                n += 1
                yield {"key": o["name"], "size": int(o.get("size", 0)), "last_modified": (o.get("updated") or "")[:19] or None,
                       "storage_class": o.get("storageClass", "STANDARD")}
                if n >= limit:
                    return
            page = j.get("nextPageToken")
            if not page:
                return

    def get_object(self, bucket, key, max_bytes):
        base = f"{self.API}/b/{quote(bucket, safe='')}/o/{quote(key, safe='')}"
        meta = get_json(self.opener, base + "?fields=size,updated,storageClass", self.t.h(), self.timeout)
        size = int(meta.get("size", 0))
        if size > max_bytes:
            raise HttpError("FileTooLarge", f"{key} is {size} bytes, limit is {max_bytes}")
        body = request(self.opener, "GET", base + "?alt=media", self.t.h(), timeout=self.timeout)[2]
        return body, {"size": size, "last_modified": meta.get("updated"), "storage_class": meta.get("storageClass")}


def _bq_value(field, v):
    if v is None:
        return None
    if field.get("mode") == "REPEATED":
        return [_bq_value(dict(field, mode="NULLABLE"), x.get("v")) for x in v]
    t = field.get("type")
    if t in ("RECORD", "STRUCT"):
        return {f["name"]: _bq_value(f, c.get("v")) for f, c in zip(field.get("fields", []), v.get("f", []))}
    if t == "TIMESTAMP":
        try:
            return float(v)
        except ValueError:
            return v
    if t in ("INTEGER", "INT64"):
        return int(v)
    if t in ("FLOAT", "FLOAT64", "NUMERIC", "BIGNUMERIC"):
        return float(v)
    if t in ("BOOLEAN", "BOOL"):
        return v == "true"
    return v


class BigQueryClient:
    API = "https://bigquery.googleapis.com/bigquery/v2"

    def __init__(self, token, opener, timeout=60, project=None):
        self.t, self.opener, self.timeout = token, opener, timeout
        self.project = project or token.project

    def list_roots(self):
        j = get_json(self.opener, f"{self.API}/projects/{self.project}/datasets?all=false&maxResults=1000", self.t.h(), self.timeout)
        return [d["datasetReference"]["datasetId"] for d in j.get("datasets", [])]

    def tables(self, dataset):
        j = get_json(self.opener, f"{self.API}/projects/{self.project}/datasets/{dataset}/tables?maxResults=1000", self.t.h(), self.timeout)
        return [{"table": f"{dataset}.{x['tableReference']['tableId']}", "kind": x.get("type", "TABLE"),
                 "rows": "", "last_altered": ""} for x in j.get("tables", [])]

    def time_column(self, table):
        ds, _, tb = table.partition(".")
        j = get_json(self.opener, f"{self.API}/projects/{self.project}/datasets/{ds}/tables/{tb}?fields=schema", self.t.h(), self.timeout)
        for f in j.get("schema", {}).get("fields", []):
            if f.get("type") in ("TIMESTAMP", "DATETIME"):
                return f["name"]
        return None

    def query(self, sql, max_rows=10000):
        body = {"query": sql, "useLegacySql": False, "maxResults": min(max_rows, 10000), "timeoutMs": 30000}
        j = json.loads(request(self.opener, "POST", f"{self.API}/projects/{self.project}/queries", self.t.h(), body, self.timeout)[2])
        job = j.get("jobReference", {})
        deadline = time.time() + 120
        while not j.get("jobComplete"):
            if time.time() > deadline:
                raise HttpError("Timeout", "BigQuery query still running after 120 s")
            q = urlencode({"timeoutMs": 10000, "location": job.get("location", ""), "maxResults": min(max_rows, 10000)})
            j = get_json(self.opener, f"{self.API}/projects/{self.project}/queries/{job['jobId']}?{q}", self.t.h(), self.timeout)
        fields = j.get("schema", {}).get("fields", [])
        rows = [{f["name"]: _bq_value(f, c.get("v")) for f, c in zip(fields, r.get("f", []))} for r in j.get("rows", [])]
        return rows[:max_rows]

    def select(self, table, et, lt, limit):
        col = self.time_column(table)
        where, order = [], ""
        if col:
            if et:
                where.append(f"`{col}` >= TIMESTAMP_SECONDS({int(et)})")
            if lt:
                where.append(f"`{col}` < TIMESTAMP_SECONDS({int(lt)})")
            order = f" ORDER BY `{col}` DESC"
        sql = f"SELECT * FROM `{self.project}.{table}`" + (" WHERE " + " AND ".join(where) if where else "") + order + f" LIMIT {int(limit)}"
        return self.query(sql, limit), col
