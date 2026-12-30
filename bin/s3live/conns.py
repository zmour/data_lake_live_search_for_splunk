"""Connections configured in this app (Sources > Add connection), one client per authentication method.

Stanzas live in data_lake_live_search_for_splunk_connection.conf; secrets are kept by the UCC handler in
storage/passwords (realm __REST_CREDENTIAL__#<app>#configs/conf-data_lake_live_search_for_splunk_connection).
Metadata services (AWS IMDS, Azure IMDS, Google metadata server) are called without any proxy."""
import base64
import hashlib
import json
import os
import time
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlencode

from . import creds, rsasign
from .net import HttpError, post_form, request

APP = creds.APP
CONF = f"{APP}_connection"
LABELS = {
    "access_key": "Access key", "assume_role": "Assume IAM role", "instance_profile": "Instance profile",
    "web_identity": "Web identity (EKS IRSA)", "account_key": "Storage account key", "sas": "SAS token",
    "sp_secret": "Service principal (client secret)", "sp_cert": "Service principal (certificate)",
    "managed_identity": "Managed identity", "connection_string": "Connection string",
    "service_account": "Service account key", "hmac": "HMAC keys", "metadata": "Attached service account",
    "aws_connection": "AWS connection", "gcp_connection": "Google Cloud connection",
    "dbconnect": "DB Connect connection", "keypair": "Key pair (JWT)", "oauth": "OAuth token",
}
CLOUD = {"public": "public", "usgov": "gov", "gov": "gov", "china": "china"}
SECRETS = ("secret", "session_token", "account_key", "sas_token", "client_secret", "certificate", "connection_string",
           "service_account_json", "token", "private_key")


def _direct():
    """Opener for link-local metadata services: never through a proxy."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


def entries(rest):
    return creds._entries(rest, (f"configs/conf-{CONF}",), APP)


def find(rest, name, provider=None):
    for e in entries(rest):
        c = e.get("content", {})
        if e["name"] == name and provider in (None, c.get("provider")):
            return e["name"], dict(c)
    return None


def with_secrets(rest, name, c):
    """Content plus decrypted secrets (UCC stores them as one JSON per stanza)."""
    store = creds._secrets(rest, APP)
    realm = f"__REST_CREDENTIAL__#{APP}#configs/conf-{CONF}"
    for s in store:
        if s.get("username") == name and s.get("realm") == realm:
            try:
                c.update({k: v for k, v in json.loads(s.get("clear_password") or "{}").items() if v})
            except ValueError:
                pass
    for k in SECRETS:
        if c.get(k) in ("******", "********"):
            raise creds.CredError(f"Secret '{k}' of connection '{name}' could not be read. Check that your role has "
                                  "list_storage_passwords, or save the connection again.")
    return c


def need(c, *keys):
    miss = [k for k in keys if not c.get(k)]
    if miss:
        raise creds.CredError("Missing " + ", ".join(miss) + " in this connection.")


# ---------------------------------------------------------------- AWS
def aws_instance_creds(timeout=5, opener=None):
    """(key, secret, token, region) from ECS task role or EC2 IMDSv2."""
    op = opener or _direct()
    rel = os.environ.get("AWS_CONTAINER_CREDENTIALS_RELATIVE_URI")
    if rel:
        _, _, b = request(op, "GET", "http://169.254.170.2" + rel, timeout=timeout)
        j = json.loads(b)
        return j["AccessKeyId"], j["SecretAccessKey"], j.get("Token"), os.environ.get("AWS_REGION")
    base = "http://169.254.169.254/latest"
    try:
        _, _, tok = request(op, "PUT", base + "/api/token", {"X-aws-ec2-metadata-token-ttl-seconds": "21600"}, b"", timeout)
    except Exception as e:
        raise creds.CredError("No AWS instance metadata service here: the instance profile only works on Splunk "
                              f"Enterprise running on EC2 or ECS ({e}).")
    h = {"X-aws-ec2-metadata-token": tok.decode()}
    _, _, role = request(op, "GET", base + "/meta-data/iam/security-credentials/", h, timeout=timeout)
    role = role.decode().split()[0]
    _, _, b = request(op, "GET", base + "/meta-data/iam/security-credentials/" + role, h, timeout=timeout)
    j = json.loads(b)
    try:
        _, _, reg = request(op, "GET", base + "/meta-data/placement/region", h, timeout=timeout)
        reg = reg.decode()
    except Exception:
        reg = None
    return j["AccessKeyId"], j["SecretAccessKey"], j.get("Token"), reg


def aws_web_identity(role_arn, token_file, region, opener, timeout=30, session="data-lake-live-search"):
    token_file = token_file or os.environ.get("AWS_WEB_IDENTITY_TOKEN_FILE")
    role_arn = role_arn or os.environ.get("AWS_ROLE_ARN")
    if not token_file or not role_arn:
        raise creds.CredError("Web identity needs a role ARN and a token file (AWS_WEB_IDENTITY_TOKEN_FILE on EKS).")
    with open(token_file) as f:
        wt = f.read().strip()
    q = {"Action": "AssumeRoleWithWebIdentity", "Version": "2011-06-15", "RoleArn": role_arn,
         "RoleSessionName": session, "WebIdentityToken": wt, "DurationSeconds": "3600"}
    _, _, b = request(opener, "GET", f"https://sts.{region}.amazonaws.com/?{urlencode(q, quote_via=quote)}", timeout=timeout)
    root = ET.fromstring(b)
    for el in root.iter():
        el.tag = el.tag.split("}")[-1]
    c = root.find(".//Credentials")
    return c.findtext("AccessKeyId"), c.findtext("SecretAccessKey"), c.findtext("SessionToken")


def aws_client(rest, name, c, timeout=30):
    """S3 client (aws.Client) for an app AWS / S3-compatible connection."""
    from .aws import Client, build_opener
    opener = build_opener(creds.proxy(rest, APP))
    region, endpoint, t = c.get("region") or "us-east-1", c.get("endpoint") or None, c.get("auth_type")
    if t == "access_key":
        need(c, "key_id", "secret")
        cl = Client(c["key_id"], c["secret"], c.get("session_token") or None, region=region, opener=opener,
                    timeout=timeout, endpoint=endpoint)
    elif t == "instance_profile":
        k, s, tok, reg = aws_instance_creds()
        cl = Client(k, s, tok, region=c.get("region") or reg or "us-east-1", opener=opener, timeout=timeout, endpoint=endpoint)
    elif t == "web_identity":
        k, s, tok = aws_web_identity(c.get("role_arn"), c.get("token_file"), region, opener, timeout)
        cl = Client(k, s, tok, region=region, opener=opener, timeout=timeout, endpoint=endpoint)
    elif t == "assume_role":
        need(c, "role_arn", "base")
        cl = base_aws(rest, c["base"], timeout).assume_role(c["role_arn"], c.get("external_id") or None,
                                                           c.get("session_name") or "data-lake-live-search")
        cl.region, cl.endpoint = region, endpoint or cl.endpoint
    else:
        raise creds.CredError(f"Unknown AWS authentication '{t}'.")
    if c.get("path_style") == "0" and endpoint:
        cl.path_style = False
    return cl


def base_aws(rest, base, timeout=30):
    """Base credential of an assumed role: 'instance profile', a connection of this app, or an add-on account[:role]."""
    if base == "instance profile":
        from .aws import Client
        k, s, tok, reg = aws_instance_creds()
        return Client(k, s, tok, region=reg or "us-east-1", timeout=timeout)
    f = find(rest, base, "aws")
    if f:
        return aws_client(rest, f[0], with_secrets(rest, *f), timeout)
    acc, _, role = base.partition(":")
    return creds.client(rest, acc, role or None, timeout)


# ---------------------------------------------------------------- Azure
class CertToken:
    """Entra ID client-credentials token signed with a certificate (client assertion)."""

    def __init__(self, opener, tenant, client_id, pem, cloud="public", timeout=30):
        from .azure import CLOUDS
        self.opener, self.tenant, self.cid, self.timeout = opener, tenant, client_id, timeout
        self.login = CLOUDS[cloud][1]
        der = _pem_block(pem, "CERTIFICATE")
        if not der:
            raise creds.CredError("The PEM must contain the certificate (BEGIN CERTIFICATE) and its private key.")
        self.x5t = base64.urlsafe_b64encode(hashlib.sha1(der).digest()).rstrip(b"=").decode()
        self.key = rsasign.load_key(pem)
        self._cache = {}

    def get(self, scope):
        tok, exp = self._cache.get(scope, (None, 0))
        if tok and exp - 60 > time.time():
            return tok
        aud = f"https://{self.login}/{self.tenant}/oauth2/v2.0/token"
        now = int(time.time())
        jwt = _jwt({"alg": "RS256", "typ": "JWT", "x5t": self.x5t},
                   {"aud": aud, "iss": self.cid, "sub": self.cid, "jti": str(uuid.uuid4()), "nbf": now, "exp": now + 600},
                   self.key)
        j = post_form(self.opener, aud, {"grant_type": "client_credentials", "client_id": self.cid, "scope": scope,
                                         "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
                                         "client_assertion": jwt}, self.timeout)
        if "access_token" not in j:
            raise HttpError("TokenError", j.get("error_description") or "no token returned")
        self._cache[scope] = (j["access_token"], time.time() + int(j.get("expires_in", 3600)))
        return j["access_token"]


class ManagedIdentityToken:
    """Token from the Azure instance metadata service (VM, VMSS, AKS pod identity)."""

    def __init__(self, client_id=None, timeout=5, opener=None):
        self.cid, self.timeout, self.op = client_id, timeout, opener or _direct()
        self._cache = {}

    def get(self, scope):
        res = scope[: -len(".default")] if scope.endswith("/.default") else scope
        tok, exp = self._cache.get(res, (None, 0))
        if tok and exp - 60 > time.time():
            return tok
        q = {"api-version": "2018-02-01", "resource": res}
        if self.cid:
            q["client_id"] = self.cid
        try:
            _, _, b = request(self.op, "GET", "http://169.254.169.254/metadata/identity/oauth2/token?" + urlencode(q),
                              {"Metadata": "true"}, timeout=self.timeout)
        except Exception as e:
            raise creds.CredError("No Azure managed identity here: it only works on Splunk Enterprise running on an "
                                  f"Azure VM or AKS ({e}).")
        j = json.loads(b)
        self._cache[res] = (j["access_token"], time.time() + int(j.get("expires_in", 3600)))
        return j["access_token"]


def parse_conn_string(s):
    d = dict(p.split("=", 1) for p in s.split(";") if "=" in p)
    suffix = d.get("EndpointSuffix", "core.windows.net")
    cloud = "gov" if "usgov" in suffix else "china" if "chinacloud" in suffix else "public"
    if d.get("AccountKey"):
        return d.get("AccountName"), ("key", d["AccountKey"]), cloud
    if d.get("SharedAccessSignature"):
        acc = d.get("AccountName") or (d.get("BlobEndpoint", "").split("//")[-1].split(".")[0])
        return acc, ("sas", d["SharedAccessSignature"]), cloud
    raise creds.CredError("The connection string has neither AccountKey nor SharedAccessSignature.")


def azure_client(rest, name, c, timeout=30):
    from .azure import BlobClient, EntraClient, EntraToken
    from .aws import build_opener
    opener = build_opener(creds.proxy(rest, APP))
    cloud, t, acc = CLOUD.get(c.get("cloud") or "public", "public"), c.get("auth_type"), c.get("account_name")
    if t == "account_key":
        need(c, "account_name", "account_key")
        return BlobClient(acc, ("key", c["account_key"]), opener, cloud, timeout)
    if t == "sas":
        need(c, "account_name", "sas_token")
        return BlobClient(acc, ("sas", c["sas_token"].lstrip("?")), opener, cloud, timeout)
    if t == "connection_string":
        need(c, "connection_string")
        acc, auth, cl = parse_conn_string(c["connection_string"])
        return BlobClient(acc, auth, opener, cl, timeout)
    if t == "sp_secret":
        need(c, "tenant_id", "client_id", "client_secret")
        tok = EntraToken(opener, c["tenant_id"], c["client_id"], c["client_secret"], cloud, timeout)
    elif t == "sp_cert":
        need(c, "tenant_id", "client_id", "certificate")
        tok = CertToken(opener, c["tenant_id"], c["client_id"], c["certificate"], cloud, timeout)
    elif t == "managed_identity":
        tok = ManagedIdentityToken(c.get("client_id") or None)
    else:
        raise creds.CredError(f"Unknown Azure authentication '{t}'.")
    if acc:  # one storage account
        return BlobClient(acc, ("entra", tok), opener, cloud, timeout)
    return EntraClient(tok, opener, cloud, timeout)


# ---------------------------------------------------------------- Google
class MetadataToken:
    """Token of the service account attached to the GCE VM / GKE workload."""
    URL = "http://metadata.google.internal/computeMetadata/v1/"

    def __init__(self, project=None, timeout=5, opener=None):
        self.op, self.timeout, self._project = opener or _direct(), timeout, project
        self.tok, self.exp = None, 0

    def _get(self, path):
        try:
            return request(self.op, "GET", self.URL + path, {"Metadata-Flavor": "Google"}, timeout=self.timeout)[2]
        except Exception as e:
            raise creds.CredError("No Google metadata server here: it only works on Splunk Enterprise running on "
                                  f"Compute Engine or GKE ({e}).")

    @property
    def project(self):
        if not self._project:
            self._project = self._get("project/project-id").decode()
        return self._project

    def get(self):
        if self.tok and self.exp - 60 > time.time():
            return self.tok
        j = json.loads(self._get("instance/service-accounts/default/token"))
        self.tok, self.exp = j["access_token"], time.time() + int(j.get("expires_in", 3600))
        return self.tok

    def h(self):
        return {"Authorization": "Bearer " + self.get()}


def google_token(rest, name, c, opener, timeout=30):
    from .gcp import Token
    t = c.get("auth_type")
    if t == "service_account":
        need(c, "service_account_json")
        return Token(c["service_account_json"], opener, timeout)
    if t == "metadata":
        return MetadataToken(c.get("project") or None)
    if t == "gcp_connection":
        need(c, "base")
        f = find(rest, c["base"], "gcs")
        if f:
            return google_token(rest, f[0], with_secrets(rest, *f), opener, timeout)
        from . import sources
        return sources.google_sa_token(rest, c["base"], opener, timeout)
    raise creds.CredError(f"Unknown Google authentication '{t}'.")


# ---------------------------------------------------------------- Snowflake SQL API
def _der_len(n):
    if n < 128:
        return bytes([n])
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([0x80 | len(b)]) + b


def _der(tag, body):
    return bytes([tag]) + _der_len(len(body)) + body


def _der_int(v):
    b = v.to_bytes((v.bit_length() + 7) // 8 or 1, "big")
    return _der(0x02, (b"\x00" + b) if b[0] & 0x80 else b)


def spki_der(n, e):
    """SubjectPublicKeyInfo of an RSA public key, as Snowflake fingerprints it."""
    alg = _der(0x30, bytes.fromhex("06092a864886f70d0101010500"))
    pub = _der(0x30, _der_int(n) + _der_int(e))
    return _der(0x30, alg + _der(0x03, b"\x00" + pub))


def _pem_block(pem, kind):
    head, tail = f"-----BEGIN {kind}-----", f"-----END {kind}-----"
    if head not in pem:
        return None
    return base64.b64decode("".join(pem.split(head, 1)[1].split(tail, 1)[0].split()))


def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _jwt(head, claims, key):
    signing = _b64u(json.dumps(head).encode()) + "." + _b64u(json.dumps(claims).encode())
    return signing + "." + _b64u(rsasign.sign(signing.encode(), key))


def snowflake_jwt(account, user, pem, now=None):
    if "ENCRYPTED PRIVATE KEY" in pem:
        raise creds.CredError("Encrypted private keys are not supported: give the unencrypted PKCS#8 key "
                              "(openssl pkcs8 -topk8 -nocrypt).")
    key = rsasign.load_key(pem)
    fp = "SHA256:" + base64.b64encode(hashlib.sha256(spki_der(key[0], key[1])).digest()).decode()
    acct = account.split(".")[0].upper()
    qual = f"{acct}.{user.upper()}"
    now = int(now or time.time())
    return _jwt({"alg": "RS256", "typ": "JWT"}, {"iss": f"{qual}.{fp}", "sub": qual, "iat": now, "exp": now + 3540}, key)


def _snow_base():
    from .snow import SnowClient
    return SnowClient


class SnowApi(_snow_base()):
    """Same interface as SnowClient (list_roots / tables / select), through the Snowflake SQL API v2."""

    def __init__(self, account, opener, jwt=None, oauth=None, warehouse=None, role=None, timeout=120):
        self.account, self.opener, self.timeout = account, opener, timeout
        self.wh, self.role = warehouse, role
        self.auth = ("Bearer " + jwt, "KEYPAIR_JWT") if jwt else ("Bearer " + oauth, "OAUTH")
        self.base = f"https://{account.lower()}.snowflakecomputing.com/api/v2/statements"

    def _h(self):
        return {"Authorization": self.auth[0], "X-Snowflake-Authorization-Token-Type": self.auth[1],
                "Accept": "application/json", "User-Agent": "DataLakeLiveSearchForSplunk/1.1"}

    def query(self, sql, max_rows=10000):
        body = {"statement": sql, "timeout": min(self.timeout, 600)}
        if self.wh:
            body["warehouse"] = self.wh
        if self.role:
            body["role"] = self.role
        st, _, b = request(self.opener, "POST", self.base, self._h(), body, self.timeout)
        j = json.loads(b or b"{}")
        deadline = time.time() + self.timeout
        while st == 202 and time.time() < deadline:
            time.sleep(1)
            st, _, b = request(self.opener, "GET", self.base + "/" + j["statementHandle"], self._h(), timeout=self.timeout)
            j = json.loads(b or b"{}")
        if "resultSetMetaData" not in j:
            raise HttpError("Snowflake", j.get("message") or "no result")
        cols = [c["name"] for c in j["resultSetMetaData"]["rowType"]]
        rows = list(j.get("data") or [])
        for i in range(1, len(j["resultSetMetaData"].get("partitionInfo") or [])):
            if len(rows) >= max_rows:
                break
            _, _, pb = request(self.opener, "GET", f"{self.base}/{j['statementHandle']}?partition={i}", self._h(),
                               timeout=self.timeout)
            rows += json.loads(pb).get("data") or []
        return [dict(zip(cols, r)) for r in rows[:max_rows]]


def snowflake_client(rest, service, name, c, timeout=120):
    from .aws import build_opener
    from .snow import SnowClient
    t = c.get("auth_type")
    if t == "dbconnect":
        need(c, "connection")
        return SnowClient(service, c["connection"])
    opener = build_opener(creds.proxy(rest, APP))
    if t == "keypair":
        need(c, "account", "user", "private_key")
        return SnowApi(c["account"], opener, jwt=snowflake_jwt(c["account"], c["user"], c["private_key"]),
                       warehouse=c.get("warehouse"), role=c.get("role"), timeout=timeout)
    if t == "oauth":
        need(c, "account", "token")
        return SnowApi(c["account"], opener, oauth=c["token"], warehouse=c.get("warehouse"), role=c.get("role"), timeout=timeout)
    raise creds.CredError(f"Unknown Snowflake authentication '{t}'.")


# ---------------------------------------------------------------- dispatcher
def client(rest, service, provider, name, c, timeout=30, settings=None):
    """Client for one app connection; same interfaces as sources.client."""
    from . import sources
    from .aws import build_opener
    settings = settings or {}
    if provider in ("aws", "s3compat"):
        return sources._S3Roots(aws_client(rest, name, c, timeout))
    if provider == "athena":
        from .athena import AthenaClient
        need(c, "base")
        s3 = base_aws(rest, c["base"], timeout)
        return AthenaClient(s3, region=c.get("region") or None, workgroup=c.get("workgroup") or settings.get("athena_workgroup"),
                            output=c.get("output") or settings.get("athena_output") or None)
    if provider == "azure":
        return sources._OneAccount(azure_client(rest, name, c, timeout))
    if provider == "gcs":
        if c.get("auth_type") == "hmac":
            from .aws import Client
            need(c, "access_id", "secret") if c.get("access_id") else need(c, "key_id", "secret")
            return sources._S3Roots(Client(c.get("access_id") or c.get("key_id"), c["secret"], region="auto",
                                           opener=build_opener(creds.proxy(rest, APP)), timeout=timeout,
                                           endpoint="https://storage.googleapis.com"))
        from .gcp import GcsClient
        opener = build_opener(creds.proxy(rest, APP))
        return GcsClient(google_token(rest, name, c, opener, timeout), opener, timeout, project=c.get("project") or None)
    if provider == "bigquery":
        from .gcp import BigQueryClient
        opener = build_opener(creds.proxy(rest, APP))
        return BigQueryClient(google_token(rest, name, c, opener, timeout), opener, max(timeout, 60),
                              project=c.get("project") or None)
    if provider == "snowflake":
        return snowflake_client(rest, service, name, c, max(timeout, 60))
    raise creds.CredError(f"Unknown source type '{provider}'.")
