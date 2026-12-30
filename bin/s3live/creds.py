"""Find AWS accounts, IAM roles and proxy: first in the Splunk Add-on for AWS (read only), then in this app's Settings.

`rest(path, app)` returns the JSON `entry` list of a splunkd endpoint read in that app's namespace, or raises.
shortcut: the Splunk Add-on for AWS stores accounts differently across versions; the paths and secret
formats below cover the known ones. If a new version moves them, add its endpoint to the lists."""
import json

APP = "data_lake_live_search_for_splunk"
TA = "Splunk_TA_aws"
TA_ACCOUNT_PATHS = ("splunk_ta_aws/aws_account", "configs/conf-aws_account_ext", "configs/conf-splunk_ta_aws_aws_account")
TA_ROLE_PATHS = ("splunk_ta_aws/aws_iam_role", "configs/conf-splunk_ta_aws_iam_roles")
TA_SETTINGS_PATHS = ("configs/conf-splunk_ta_aws_settings", "configs/conf-aws_settings")
MASK = ("", "******", "********", None)


class CredError(Exception):
    pass


def _entries(rest, paths, app):
    for p in paths:
        try:
            got = rest(p, app)
        except Exception:  # endpoint missing in this version of the add-on
            continue
        if got:
            return got
    return []


def _secrets(rest, app):
    try:
        return [e.get("content", {}) for e in rest("storage/passwords", app)]
    except Exception:
        return []


def _secret(store, name, field, key_id=None):
    """UCC stores {"field": value} as JSON under username=<stanza>; older versions store the raw value
    under realm=<account name>, username=<key id>."""
    for c in store:
        user, realm, clear = c.get("username"), c.get("realm") or "", c.get("clear_password") or ""
        if user == name or (key_id and realm == name and user == key_id):
            if clear.startswith("{"):
                try:
                    v = json.loads(clear).get(field)
                except ValueError:
                    v = None
                if v:
                    return v
            elif field in ("secret_key", "password", "arn"):
                return clear
    return None


def _first(d, *keys):
    for k in keys:
        if d.get(k) not in MASK:
            return d[k]
    return None


def accounts(rest):
    """List accounts from the Splunk Add-on for AWS first, then from this app's Settings."""
    out = []
    for e in _entries(rest, TA_ACCOUNT_PATHS, TA):
        c = e.get("content", {})
        out.append({"name": e["name"], "source": "Splunk Add-on for AWS", "app": TA,
                    "key_id": _first(c, "key_id"), "category": str(c.get("category") or "1"),
                    "iam": str(c.get("iam", "0")) in ("1", "true", "True"), "region": None})
    for e in _entries(rest, ("configs/conf-" + APP + "_account",), APP):
        c = e.get("content", {})
        out.append({"name": e["name"], "source": "Data Lake Live Search Settings", "app": APP,
                    "key_id": _first(c, "key_id"), "category": str(c.get("category") or "1"),
                    "iam": False, "region": c.get("region") or None, "endpoint": c.get("endpoint") or None})
    return out


def roles(rest):
    out = []
    for app, paths, src in ((TA, TA_ROLE_PATHS, "Splunk Add-on for AWS"),
                            (APP, ("configs/conf-" + APP + "_iam_role",), "Data Lake Live Search Settings")):
        store = None
        for e in _entries(rest, paths, app):
            c = e.get("content", {})
            arn = _first(c, "arn")
            if arn is None:
                store = store if store is not None else _secrets(rest, app)
                arn = _secret(store, e["name"], "arn")
            ext = _first(c, "external_id")
            if ext is None and "external_id" in c:
                store = store if store is not None else _secrets(rest, app)
                ext = _secret(store, e["name"], "external_id")
            out.append({"name": e["name"], "source": src, "app": app, "arn": arn, "external_id": ext})
    return out


def keys(rest, account):
    """(key_id, secret_key). Splunk_TA_aws (aws_account_ext.conf) keeps no key_id in the conf: the key id is
    only the username of the secret stored under realm=<account name>."""
    store = _secrets(rest, account["app"])
    kid = account.get("key_id") or next(
        (c.get("username") for c in store
         if c.get("realm") == account["name"] and not (c.get("clear_password") or "{").startswith("{")), None)
    v = _secret(store, account["name"], "secret_key", kid)
    if not (kid and v):
        raise CredError(f"No access key found for account '{account['name']}' ({account['source']}). "
                        f"Check that your role can read the secrets of {account['app']} "
                        "(list_storage_passwords capability and read permission on the stored credentials).")
    return kid, v


def proxy(rest, app):
    """Proxy of the add-on that owns the account. Returns None when disabled."""
    if app == TA:
        for e in _entries(rest, TA_SETTINGS_PATHS, TA):
            if e["name"] not in ("aws_proxy", "proxy"):
                continue
            c = e.get("content", {})
            enabled = str(_first(c, "proxy_enabled", "enabled") or "0").lower() in ("1", "true")
            if not enabled:
                return None
            p = {"type": _first(c, "proxy_type") or "http", "host": _first(c, "host", "proxy_url"),
                 "port": _first(c, "port", "proxy_port"), "username": _first(c, "username", "proxy_username"),
                 "password": _first(c, "password", "proxy_password"), "rdns": str(c.get("proxy_rdns", "0")) in ("1", "true")}
            if p["password"] is None and p["username"]:
                p["password"] = _secret(_secrets(rest, TA), e["name"], "password") or _secret(_secrets(rest, TA), e["name"], "proxy_password")
            return p if p["host"] else None
        for c in _secrets(rest, TA):  # oldest versions: realm _aws_proxy, value user:pass@host:port
            if c.get("realm") == "_aws_proxy" and c.get("clear_password"):
                v = c["clear_password"]
                cred, _, hostport = v.rpartition("@")
                user, _, pwd = cred.partition(":")
                host, _, port = hostport.rpartition(":")
                if host:
                    return {"type": "http", "host": host, "port": port, "username": user or None, "password": pwd or None}
        return None
    for e in _entries(rest, ("configs/conf-" + APP + "_settings",), APP):
        if e["name"] != "proxy":
            continue
        c = e.get("content", {})
        if str(c.get("proxy_enabled", "0")).lower() not in ("1", "true"):
            return None
        pwd = _first(c, "proxy_password")
        if pwd is None and c.get("proxy_username"):
            pwd = _secret(_secrets(rest, APP), "proxy", "proxy_password")
        return {"type": c.get("proxy_type") or "http", "host": c.get("proxy_url"), "port": c.get("proxy_port"),
                "username": c.get("proxy_username") or None, "password": pwd,
                "rdns": str(c.get("proxy_rdns", "0")) in ("1", "true")}
    return None


def pick(items, name, what):
    for i in items:
        if i["name"] == name:
            return i
    names = ", ".join(sorted(i["name"] for i in items)) or "none"
    raise CredError(f"Unknown {what} '{name}'. Available: {names}.")


def client(rest, account_name, role_name=None, timeout=30, endpoint=None):
    """Signed S3 client for an account (and optional IAM role), through the proxy of the add-on that owns it."""
    from .aws import Client, build_opener
    acc = pick(accounts(rest), account_name, "account")
    tok = None
    if acc["iam"]:  # add-on account that uses the EC2 instance role: same credentials, from the metadata service
        from .conns import aws_instance_creds
        kid, sk, tok, _ = aws_instance_creds()
    else:
        kid, sk = keys(rest, acc)
    c = Client(kid, sk, tok, category=acc["category"], region=acc["region"],
               opener=build_opener(proxy(rest, acc["app"])), timeout=timeout, endpoint=endpoint or acc.get("endpoint"))
    if role_name:
        r = pick(roles(rest), role_name, "IAM role")
        if not r["arn"]:
            raise CredError(f"No ARN found for IAM role '{role_name}'.")
        c = c.assume_role(r["arn"], r["external_id"])
    return c
