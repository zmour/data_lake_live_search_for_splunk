"""Engine behind | livels and | livesearch: list any level of any source, and read the files of a period
from many sources at once, in parallel."""
import calendar
import fnmatch
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

from . import parse, sources, timekeys

SCHEME = {"aws": "s3://", "s3compat": "s3://", "azure": "azblob://", "gcs": "gs://"}
DEFAULTS = {"delay": 5, "max_files": 100, "max_events": 10000, "max_mb": 50, "workers": 8, "max_roots": 25,
            "max_objects": 5000, "athena_workgroup": "primary", "athena_output": ""}


def settings(rest):
    out = dict(DEFAULTS)
    try:
        for e in rest(f"configs/conf-{sources.APP}_settings", sources.APP):
            if e["name"] in ("general", "ai"):
                for k, v in (e.get("content") or {}).items():
                    if not k.startswith("eai:") and v not in (None, ""):
                        out[(e["name"] + "_" + k) if e["name"] == "ai" else k] = v
    except Exception:
        pass
    for k in ("delay", "max_files", "max_events", "max_mb", "workers", "max_roots", "max_objects"):
        try:
            out[k] = int(out[k])
        except (TypeError, ValueError):
            out[k] = DEFAULTS[k]
    out["workers"] = max(1, min(32, out["workers"]))
    return out


def matches(pattern, value):
    return pattern in (None, "", "*") or fnmatch.fnmatchcase(value, pattern) or value == pattern


def source_of(provider, root, key):
    return f"{SCHEME.get(provider, provider + '://')}{root}/{key}"


def _lm_epoch(item):
    try:
        return calendar.timegm(datetime.strptime((item.get("last_modified") or "")[:19], "%Y-%m-%dT%H:%M:%S").timetuple())
    except ValueError:
        return None


def level(client, provider, root, prefix, et, lt, limit, indexed=()):
    """One level of a root: folders and files (object stores) or tables (SQL)."""
    kind = sources.PROVIDERS[provider][1]
    if kind == "sql":
        for t in client.tables(root):
            yield dict(t, type="table", key=t["table"], name=t["table"].rsplit(".", 1)[-1])
        return
    for i in client.list_objects(root, prefix, "/", limit):
        if "folder" in i:
            w = timekeys.folder_window(i["folder"])
            if w is None or (et is None and lt is None) or timekeys.overlaps(w, et, lt):
                yield {"type": "folder", "key": i["folder"], "name": i["folder"].rstrip("/").rsplit("/", 1)[-1] + "/"}
            continue
        k = i["key"]
        if k.endswith("/"):
            continue
        w = timekeys.key_window(k)
        if w is None:
            t = _lm_epoch(i)
            w = (t - 86400, t + 1) if t else None
        if (et is not None or lt is not None) and w is not None and not timekeys.overlaps(w, et, lt):
            continue
        kt = timekeys.key_time(k) or _lm_epoch(i)
        src = source_of(provider, root, k)
        yield {"type": "file", "key": k, "name": k.rsplit("/", 1)[-1], "folder": k.rsplit("/", 1)[0] + "/" if "/" in k else "",
               "size_kb": round(i.get("size", 0) / 1024, 1), "last_modified": i.get("last_modified") or "",
               "file_time": parse.iso(kt) if kt else "", "storage_class": i.get("storage_class") or "",
               "sourcetype": parse.sourcetype_for(k), "indexed": "yes" if src in indexed else "no", "source": src}


def plan(rest, service, provider, account, root, prefix, match, et, lt, cfg, warn):
    """Files of the period across every matching connection and root, newest first."""
    wild = account in (None, "", "*") or "*" in (account or "")  # a named connection is read even if unticked in Sources
    conns = [c for c in sources.connections(rest, None if provider in (None, "", "*") else provider, shown=wild)
             if c["kind"] == "object" and matches(account, c["name"])]
    if not conns:
        warn("No object storage connection matches. Run | livesources to see what was detected.")
        return []
    match = (match or "").strip("*").lower()

    def per_conn(c):
        found = []
        cl = sources.client(rest, service, c["provider"], c["name"], settings=cfg)
        roots = [root] if root not in (None, "", "*") and "*" not in (root or "") else \
            [r for r in cl.list_roots() if matches(root, r)][: cfg["max_roots"]]
        for r in roots:
            for item in timekeys.scan(cl, r, prefix or "", et, lt, cfg["max_objects"]):
                k = item["key"]
                if k.endswith("/") or (match and match not in k.lower()):
                    continue
                w = item.get("window") or (None, None)
                found.append((w[1] or _lm_epoch(item) or 0, c, cl, r, item))
        return found

    out = []
    with ThreadPoolExecutor(max_workers=min(cfg["workers"], max(1, len(conns)))) as ex:
        futs = {ex.submit(per_conn, c): c for c in conns}
        for f in as_completed(futs):
            c = futs[f]
            try:
                out += f.result()
            except Exception as e:  # one source failing must not hide the others
                warn(f"{sources.PROVIDERS[c['provider']][0]} › {c['name']}: {e}")
    out.sort(key=lambda x: x[0], reverse=True)
    return out


def read(files, et, lt, cfg, warn, log):
    """Download and parse files in parallel; returns events sorted newest first."""
    max_bytes, budget = cfg["max_mb"] * 1024 * 1024, cfg["max_events"]
    events = []

    def one(entry):
        _, c, cl, r, item = entry
        body, meta = cl.get_object(r, item["key"], max_bytes)
        fb = _lm_epoch(item) or time.time()
        src, st = source_of(c["provider"], r, item["key"]), parse.sourcetype_for(item["key"])
        rows = []
        for t, raw in parse.events(body, fb, budget):
            if (et is not None and t < et) or (lt is not None and t >= lt):
                continue
            rows.append({"_time": t, "_raw": raw, "source": src, "sourcetype": st, "host": r,
                         "live_provider": c["provider"], "live_account": c["name"], "live_root": r, "live_key": item["key"]})
        return rows

    with ThreadPoolExecutor(max_workers=cfg["workers"]) as ex:
        futs = {ex.submit(one, f): f for f in files}
        for f in as_completed(futs):
            try:
                events += f.result()
            except Exception as e:
                k = futs[f][4]["key"]
                log.error("read %s: %s", k, e)
                warn(f"{k.rsplit('/', 1)[-1]}: {e}")
    events.sort(key=lambda e: e["_time"], reverse=True)
    if len(events) > budget:
        warn(f"Stopped at {budget} events (max_events).")
    return events[:budget]


def shift(et, lt, delay_min):
    """Latest bound moved back by the delivery delay (files land in storage after their events)."""
    if not delay_min:
        return et, lt
    cap = time.time() - delay_min * 60
    return et, (min(lt, cap) if lt else cap)
