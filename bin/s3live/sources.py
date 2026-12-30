"""Every storage the search head can already reach, found in the add-ons installed on it (read only):

  aws       Splunk_TA_aws accounts (and IAM roles)                       S3 buckets
  athena    the same AWS accounts                                        Glue databases -> tables (SQL)
  s3compat  accounts of this app with an endpoint (MinIO, Wasabi, R2...)  buckets
  azure     Splunk_TA_microsoft-cloudservices storage accounts           containers (Blob and ADLS Gen2)
            and its Azure app accounts (service principals)              storageaccount/container
  gcs       Splunk_TA_google-cloudplatform credentials                   buckets of the project
  bigquery  the same Google credentials                                  datasets -> tables (SQL)
  snowflake Splunk DB Connect connections of type Snowflake              database.schema -> tables (SQL)

shortcut: the conf names below are those of the current add-on versions; when an add-on renames one,
add the new name to the tuple and detection keeps working."""
import json

from . import creds

MSCS = "Splunk_TA_microsoft-cloudservices"
GCP = "Splunk_TA_google-cloudplatform"
DBX = "splunk_app_db_connect"
APP = creds.APP

PROVIDERS = {  # key: (label, kind, root label)
    "aws": ("AWS S3", "object", "bucket"),
    "s3compat": ("S3-compatible", "object", "bucket"),
    "azure": ("Azure Blob / ADLS Gen2", "object", "container"),
    "gcs": ("Google Cloud Storage", "object", "bucket"),
    "athena": ("AWS Athena (Glue catalog)", "sql", "database"),
    "bigquery": ("Google BigQuery", "sql", "dataset"),
    "snowflake": ("Snowflake", "sql", "schema"),
}
OBJECT = [k for k, v in PROVIDERS.items() if v[1] == "object"]
SQL = [k for k, v in PROVIDERS.items() if v[1] == "sql"]


def _entries(rest, app, *paths):
    return creds._entries(rest, paths, app)


def _store(rest, app):
    return creds._secrets(rest, app)


def _ucc_secret(store, app, conf, name, field):
    """UCC add-ons keep {"field": value} under realm __REST_CREDENTIAL__#<app>#configs/conf-<conf>."""
    realm = f"__REST_CREDENTIAL__#{app}#configs/conf-{conf}"
    for c in store:
        if c.get("username") == name and (c.get("realm") or "") in (realm, ""):
            try:
                v = json.loads(c.get("clear_password") or "{}").get(field)
            except ValueError:
                v = None
            if v:
                return v
    return creds._secret(store, name, field)


def _proxy(rest, app, confs):
    for e in _entries(rest, app, *("configs/conf-" + c for c in confs)):
        if e["name"] not in ("proxy", "proxy_settings", "aws_proxy"):
            continue
        c = e.get("content", {})
        if str(creds._first(c, "proxy_enabled", "enabled") or "0").lower() not in ("1", "true"):
            return None
        p = {"type": creds._first(c, "proxy_type") or "http", "host": creds._first(c, "proxy_url", "host"),
             "port": creds._first(c, "proxy_port", "port"), "username": creds._first(c, "proxy_username", "username"),
             "password": creds._first(c, "proxy_password", "password"), "rdns": str(c.get("proxy_rdns", "0")) in ("1", "true")}
        if p["password"] is None and p["username"]:
            store = _store(rest, app)
            for conf in confs:
                p["password"] = p["password"] or _ucc_secret(store, app, conf, e["name"], "proxy_password")
        return p if p["host"] else None
    return None


# ---------------------------------------------------------------- discovery
def connections(rest, provider=None):
    """[{provider, name, source, app, ...}] without secrets. provider filters by key."""
    want = lambda k: provider in (None, "", "*", k)
    out = []
    if want("aws") or want("athena") or want("s3compat"):
        accs = creds.accounts(rest)
        roles = creds.roles(rest) if (want("aws") or want("athena")) else []
        for a in accs:
            if a.get("iam"):
                continue
            if a.get("endpoint"):
                if want("s3compat"):
                    out.append({"provider": "s3compat", "name": a["name"], "source": a["source"], "app": a["app"]})
                continue
            for k in ("aws", "athena"):
                if want(k):
                    out.append({"provider": k, "name": a["name"], "source": a["source"], "app": a["app"]})
                    for r in roles[:20]:
                        out.append({"provider": k, "name": f"{a['name']}:{r['name']}", "source": a["source"] + " + IAM role",
                                    "app": a["app"]})
    if want("azure"):
        for e in _entries(rest, MSCS, "configs/conf-mscs_storage_accounts"):
            c = e.get("content", {})
            out.append({"provider": "azure", "name": e["name"], "source": "Splunk Add-on for Microsoft Cloud Services",
                        "app": MSCS, "detail": "storage account " + str(c.get("account_name", ""))})
        for e in _entries(rest, MSCS, "configs/conf-mscs_azure_accounts"):
            out.append({"provider": "azure", "name": e["name"], "source": "Splunk Add-on for Microsoft Cloud Services",
                        "app": MSCS, "detail": "service principal (Microsoft Entra ID)"})
        for e in _entries(rest, APP, f"configs/conf-{APP}_azure"):
            out.append({"provider": "azure", "name": e["name"], "source": "Data Lake Live Search Settings", "app": APP,
                        "detail": "storage account " + str(e.get("content", {}).get("account_name", ""))})
    if want("gcs") or want("bigquery"):
        found = [(e["name"], "Splunk Add-on for Google Cloud Platform", GCP) for e in _entries(rest, GCP, "configs/conf-google_cloud_credentials")]
        found += [(e["name"], "Data Lake Live Search Settings", APP) for e in _entries(rest, APP, f"configs/conf-{APP}_gcp")]
        for name, src, app in found:
            for k in ("gcs", "bigquery"):
                if want(k):
                    out.append({"provider": k, "name": name, "source": src, "app": app})
    if want("snowflake"):
        for e in _entries(rest, DBX, "configs/conf-db_connections"):
            c = e.get("content", {})
            if "snowflake" in (str(c.get("connection_type", "")) + str(c.get("jdbcUrlFormat", ""))).lower():
                out.append({"provider": "snowflake", "name": e["name"], "source": "Splunk DB Connect", "app": DBX,
                            "detail": str(c.get("database") or "")})
    for c in out:
        c["label"], c["kind"], c["root_label"] = PROVIDERS[c["provider"]]
    return out


# ---------------------------------------------------------------- clients
def client(rest, service, provider, name, timeout=30, settings=None):
    """Object clients expose list_roots / list_objects / get_object; SQL clients list_roots / tables / select / query."""
    settings = settings or {}
    if provider in ("aws", "s3compat", "athena"):
        acc, _, role = name.partition(":")
        c = creds.client(rest, acc, role or None, timeout)
        if provider == "athena":
            from .athena import AthenaClient
            return AthenaClient(c, workgroup=settings.get("athena_workgroup") or "primary",
                                output=settings.get("athena_output") or None)
        return _S3Roots(c)
    if provider == "azure":
        return _azure(rest, name, timeout)
    if provider in ("gcs", "bigquery"):
        from .gcp import Token, GcsClient, BigQueryClient
        from .aws import build_opener
        sa, app = None, GCP
        for e in _entries(rest, GCP, "configs/conf-google_cloud_credentials"):
            if e["name"] == name:
                sa = _ucc_secret(_store(rest, GCP), GCP, "google_cloud_credentials", name, "google_credentials")
        if sa is None:
            app = APP
            for e in _entries(rest, APP, f"configs/conf-{APP}_gcp"):
                if e["name"] == name:
                    sa = _ucc_secret(_store(rest, APP), APP, f"{APP}_gcp", name, "service_account_json")
        if not sa:
            raise creds.CredError(f"No service account key found for Google credential '{name}'. "
                                  "Check that your role can read the secrets of the add-on (list_storage_passwords).")
        opener = build_opener(_proxy(rest, app, ("google_cloud_global_settings", f"{APP}_settings")))
        tok = Token(sa, opener, timeout)
        return GcsClient(tok, opener, timeout) if provider == "gcs" else BigQueryClient(tok, opener, max(timeout, 60))
    if provider == "snowflake":
        from .snow import SnowClient
        return SnowClient(service, name)
    raise creds.CredError(f"Unknown source type '{provider}'. Use one of: {', '.join(PROVIDERS)}.")


class _S3Roots:
    """S3 client with list_roots, like the other object clients."""

    def __init__(self, c):
        self.c = c

    def list_roots(self):
        return [b["bucket"] for b in self.c.list_buckets()]

    def __getattr__(self, n):
        return getattr(self.c, n)


def _azure(rest, name, timeout):
    from .azure import BlobClient, EntraClient, EntraToken, cloud_of
    from .aws import build_opener
    opener = None

    def op(app):
        return build_opener(_proxy(rest, app, ("splunk_ta_mscs_settings", f"{APP}_settings")))

    for e in _entries(rest, MSCS, "configs/conf-mscs_storage_accounts"):
        if e["name"] != name:
            continue
        c = e.get("content", {})
        kind = str(c.get("account_secret_type", "1"))
        secret = _ucc_secret(_store(rest, MSCS), MSCS, "mscs_storage_accounts", name, "account_secret")
        auth = ("none", None) if kind == "0" else ("sas", secret) if kind == "2" else ("key", secret)
        if auth[0] != "none" and not secret:
            raise creds.CredError(f"No secret found for Azure storage account '{name}' (list_storage_passwords needed).")
        return _OneAccount(BlobClient(c.get("account_name") or name, auth, op(MSCS), cloud_of(c.get("account_class_type")), timeout))
    for e in _entries(rest, MSCS, "configs/conf-mscs_azure_accounts"):
        if e["name"] != name:
            continue
        c = e.get("content", {})
        secret = _ucc_secret(_store(rest, MSCS), MSCS, "mscs_azure_accounts", name, "client_secret")
        if not secret:
            raise creds.CredError(f"No client secret found for Azure app account '{name}' (list_storage_passwords needed).")
        cloud = cloud_of(c.get("account_class_type"))
        opener = op(MSCS)
        return EntraClient(EntraToken(opener, c.get("tenant_id"), c.get("client_id"), secret, cloud, timeout), opener, cloud, timeout)
    for e in _entries(rest, APP, f"configs/conf-{APP}_azure"):
        if e["name"] != name:
            continue
        c = e.get("content", {})
        secret = _ucc_secret(_store(rest, APP), APP, f"{APP}_azure", name, "account_secret")
        kind = c.get("auth_type") or "key"
        return _OneAccount(BlobClient(c.get("account_name"), (kind, secret), op(APP), cloud_of(c.get("account_class_type")), timeout))
    raise creds.CredError(f"Unknown Azure connection '{name}'.")


class _OneAccount:
    def __init__(self, b):
        self.b = b

    def list_roots(self):
        return self.b.list_roots()

    def list_objects(self, *a, **k):
        return self.b.list_objects(*a, **k)

    def get_object(self, *a, **k):
        return self.b.get_object(*a, **k)
