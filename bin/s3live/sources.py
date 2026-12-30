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
import fnmatch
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
def connections(rest, provider=None, shown=False):
    """[{provider, name, source, app, auth, origin, ...}] without secrets. provider filters by key;
    shown=True drops what the user unticked in Sources (whole source types or single connections)."""
    want = lambda k: provider in (None, "", "*", k)
    out = []
    if want("aws") or want("athena") or want("s3compat"):
        accs = creds.accounts(rest)
        roles = creds.roles(rest) if (want("aws") or want("athena")) else []
        for a in accs:
            auth = "Instance role (EC2)" if a.get("iam") else "Access key"
            if a.get("endpoint"):
                if want("s3compat"):
                    out.append({"provider": "s3compat", "name": a["name"], "source": a["source"], "app": a["app"], "auth": auth})
                continue
            for k in ("aws", "athena"):
                if want(k):
                    out.append({"provider": k, "name": a["name"], "source": a["source"], "app": a["app"], "auth": auth})
                    for r in roles[:20]:
                        out.append({"provider": k, "name": f"{a['name']}:{r['name']}", "source": a["source"] + " + IAM role",
                                    "app": a["app"], "auth": "Assume IAM role"})
    if want("azure"):
        for e in _entries(rest, MSCS, "configs/conf-mscs_storage_accounts"):
            c = e.get("content", {})
            out.append({"provider": "azure", "name": e["name"], "source": "Splunk Add-on for Microsoft Cloud Services",
                        "app": MSCS, "detail": "storage account " + str(c.get("account_name", "")),
                        "auth": {"0": "Public access", "2": "SAS token"}.get(str(c.get("account_secret_type", "1")), "Storage account key")})
        for e in _entries(rest, MSCS, "configs/conf-mscs_azure_accounts"):
            out.append({"provider": "azure", "name": e["name"], "source": "Splunk Add-on for Microsoft Cloud Services",
                        "app": MSCS, "detail": "service principal (Microsoft Entra ID)", "auth": "Service principal (client secret)"})
        for e in _entries(rest, APP, f"configs/conf-{APP}_azure"):
            out.append({"provider": "azure", "name": e["name"], "source": "Data Lake Live Search Settings", "app": APP,
                        "detail": "storage account " + str(e.get("content", {}).get("account_name", "")),
                        "auth": {"sas": "SAS token", "none": "Public access"}.get(e.get("content", {}).get("auth_type"), "Storage account key")})
    if want("gcs") or want("bigquery"):
        found = [(e["name"], "Splunk Add-on for Google Cloud Platform", GCP) for e in _entries(rest, GCP, "configs/conf-google_cloud_credentials")]
        found += [(e["name"], "Data Lake Live Search Settings", APP) for e in _entries(rest, APP, f"configs/conf-{APP}_gcp")]
        for name, src, app in found:
            for k in ("gcs", "bigquery"):
                if want(k):
                    out.append({"provider": k, "name": name, "source": src, "app": app, "auth": "Service account key"})
    if want("snowflake"):
        for e in _entries(rest, DBX, "configs/conf-db_connections"):
            c = e.get("content", {})
            if "snowflake" in (str(c.get("connection_type", "")) + str(c.get("jdbcUrlFormat", ""))).lower():
                out.append({"provider": "snowflake", "name": e["name"], "source": "Splunk DB Connect", "app": DBX,
                            "detail": str(c.get("database") or ""), "auth": "DB Connect connection"})
    from . import conns
    mine = []
    for e in conns.entries(rest):
        c = e.get("content", {})
        if c.get("provider") in PROVIDERS and want(c["provider"]):
            mine.append({"provider": c["provider"], "name": e["name"], "source": "Configured here", "app": APP, "origin": "app",
                         "auth": conns.LABELS.get(c.get("auth_type"), c.get("auth_type") or ""), "detail": c.get("account_name") or c.get("endpoint") or ""})
    keys = {(m["provider"], m["name"]) for m in mine}
    out = [c for c in out if (c["provider"], c["name"]) not in keys] + mine  # a connection made here wins over a same-named one
    if shown:
        sel = selection(rest)
        out = [c for c in out if c["provider"] not in sel["off"] and f"{c['provider']}:{c['name']}" not in sel["hidden"]]
    for c in out:
        c.setdefault("origin", "addon")
        c["label"], c["kind"], c["root_label"] = PROVIDERS[c["provider"]]
    return out


# ---------------------------------------------------------------- clients
def client(rest, service, provider, name, timeout=30, settings=None):
    """Object clients expose list_roots / list_objects / get_object; SQL clients list_roots / tables / select / query."""
    settings = settings or {}
    from . import conns
    f = conns.find(rest, name, provider)
    if f:
        c = conns.with_secrets(rest, *f)
        return _Allow(conns.client(rest, service, provider, name, c, timeout, settings), c.get("roots"))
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
        from .gcp import GcsClient, BigQueryClient
        from .aws import build_opener
        tok, app = google_sa_token(rest, name, None, timeout, with_app=True)
        opener = build_opener(_proxy(rest, app, ("google_cloud_global_settings", f"{APP}_settings")))
        tok.opener = opener
        return GcsClient(tok, opener, timeout) if provider == "gcs" else BigQueryClient(tok, opener, max(timeout, 60))
    if provider == "snowflake":
        from .snow import SnowClient
        return SnowClient(service, name)
    raise creds.CredError(f"Unknown source type '{provider}'. Use one of: {', '.join(PROVIDERS)}.")


def google_sa_token(rest, name, opener, timeout=30, with_app=False):
    """Token of a Google service account saved in the GCP add-on or in this app's Google tab."""
    from .gcp import Token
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
    tok = Token(sa, opener or build_opener(_proxy(rest, app, ("google_cloud_global_settings", f"{APP}_settings"))), timeout)
    return (tok, app) if with_app else tok


class _Allow:
    """Roots allow-list of a connection ("org-logs, *cloudtrail*"). Plain names are used as given, so a
    connection can read buckets it is not allowed to list."""

    def __init__(self, cl, roots):
        self.cl = cl
        self.pats = [p.strip() for p in (roots or "").split(",") if p.strip()]

    def list_roots(self):
        if self.pats and not any(ch in p for p in self.pats for ch in "*?["):
            return list(self.pats)
        rs = self.cl.list_roots()
        return [r for r in rs if not self.pats or any(fnmatch.fnmatch(r, p) for p in self.pats)]

    def __getattr__(self, n):
        return getattr(self.cl, n)


def selection(rest):
    for e in _entries(rest, APP, f"configs/conf-{APP}_settings"):
        if e["name"] == "sources":
            c = e.get("content", {})
            sp = lambda v: [x for x in str(v or "").split(",") if x]
            return {"off": sp(c.get("providers_off")), "hidden": sp(c.get("hidden"))}
    return {"off": [], "hidden": []}


ADDONS = [("Splunk_TA_aws", "Splunk Add-on for AWS"), (MSCS, "Splunk Add-on for Microsoft Cloud Services"),
          (GCP, "Splunk Add-on for Google Cloud Platform"), (DBX, "Splunk DB Connect"), ("Splunk_ML_Toolkit", "Splunk AI Toolkit")]


def addons(rest):
    """What each add-on brings: installed / enabled, connections found, how many have readable secrets."""
    found = connections(rest)
    try:
        rest("storage/passwords", APP)
        can_read = True
    except Exception:
        can_read = False
    out = []
    for app, label in ADDONS:
        try:
            info = rest(f"apps/local/{app}", APP)
            c = (info[0] if isinstance(info, list) else info).get("content", {})
            state = "disabled" if str(c.get("disabled", "0")).lower() in ("1", "true") else "enabled"
            version = c.get("version", "")
        except Exception:
            state, version = "absent", ""
        mine = [x for x in found if x.get("app") == app and x.get("origin") != "app"]
        unread = 0
        if state == "enabled" and app != DBX and app != "Splunk_ML_Toolkit":
            seen = {}
            for x in mine:  # one account can appear as S3 and Athena, or GCS and BigQuery: count it once
                seen.setdefault(x["name"].partition(":")[0], x)
            unread = sum(1 for x in seen.values() if not readable(rest, x))
        if state == "absent":
            note = "Not installed. Add a connection in Sources if you use this source."
        elif state == "disabled":
            note = "Installed but disabled: its accounts are not used. Enable it, or add a connection in Sources."
        elif unread and not can_read:
            note = (f"{unread} credential(s) could not be read: your role lacks the list_storage_passwords capability. "
                    "Ask an admin, or add the connection in Sources.")
        elif unread:
            note = f"{unread} credential(s) have no secret saved in the add-on. Re-enter them there, or add the connection here."
        else:
            note = f"{len(mine)} connection(s) reused." if mine else "Installed, no account configured."
        out.append({"app": app, "label": label, "version": version, "state": state,
                    "found": len({x['name'].partition(':')[0] for x in mine}) if app != "Splunk_ML_Toolkit" else "—",
                    "unreadable": unread, "note": note})
    return out


def readable(rest, c):
    """True when the secret of an add-on connection can be read (no network call)."""
    try:
        if c["provider"] in ("aws", "athena", "s3compat"):
            acc = creds.pick(creds.accounts(rest), c["name"].partition(":")[0], "account")
            return acc["iam"] or all(creds.keys(rest, acc))
        if c["provider"] == "azure":
            for conf, field in (("mscs_storage_accounts", "account_secret"), ("mscs_azure_accounts", "client_secret")):
                if any(e["name"] == c["name"] for e in _entries(rest, MSCS, "configs/conf-" + conf)):
                    if conf == "mscs_storage_accounts" and "Public" in (c.get("auth") or ""):
                        return True
                    return bool(_ucc_secret(_store(rest, MSCS), MSCS, conf, c["name"], field))
            return True
        if c["provider"] in ("gcs", "bigquery") and c.get("app") == GCP:
            return bool(_ucc_secret(_store(rest, GCP), GCP, "google_cloud_credentials", c["name"], "google_credentials"))
    except Exception:
        return False
    return True


HINTS = [
    (("AuthorizationHeaderMalformed", "PermanentRedirect", "IllegalLocationConstraint"), "The bucket is in another region. Leave the region to auto-detection or set the bucket's region on the connection."),
    (("InvalidAccessKeyId", "SignatureDoesNotMatch"), "The access key or secret is wrong, or was copied with a space."),
    (("ExpiredToken", "InvalidToken", "TokenRefreshRequired"), "The session token has expired. Save a fresh one, or use an IAM role instead of temporary keys."),
    (("AccessDenied", "Forbidden", "AuthorizationPermissionMismatch", "AuthorizationFailure"), "The identity can connect but lacks a permission (list or read). For buckets you may not list, name them in 'Buckets to show'."),
    (("AuthenticationFailed",), "Azure refused the key or SAS: check it, its expiry and its permissions (read + list), and the server clock."),
    (("invalid_grant", "invalid_client", "unauthorized_client", "AADSTS"), "The identity provider refused the credential: check the client ID, secret or certificate, the tenant, and the server clock."),
    (("InvalidRequest", "InvalidArgument", "HTTP400"), "The storage refused the request (HTTP 400). For S3-compatible stores, try ticking or unticking Path-style addressing, and check the endpoint and region."),
    (("ConnectionError", "timed out", "Name or service not known", "nodename", "CERTIFICATE_VERIFY_FAILED"), "The search head could not reach the service: check the proxy in Settings, DNS and outbound firewall rules (on Splunk Cloud, the outbound allow list)."),
    (("list_storage_passwords",), "Your role cannot read stored secrets. Ask an admin for list_storage_passwords."),
    (("metadata",), "This method only works when Splunk itself runs in that cloud (VM, ECS/EKS, AKS, GKE)."),
]


def hint(err):
    for keys, text in HINTS:
        if any(k.lower() in err.lower() for k in keys):
            return text
    return ""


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
