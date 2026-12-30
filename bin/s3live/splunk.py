"""Helpers shared by the search commands: REST reads in an app namespace, logging, indexed-file registry."""
import json
import logging
import os

APP = "data_lake_live_search_for_splunk"
CATEGORY = {"1": "Global", "2": "GovCloud", "4": "China"}


def rest_fn(service):
    def rest(path, app):
        r = service.get(path, owner="nobody", app=app, output_mode="json", count=0)
        return json.loads(r.body.read())["entry"]
    return rest


def logger(service):
    log = logging.getLogger(APP)
    if not log.handlers:
        home = os.environ.get("SPLUNK_HOME", "")
        path = os.path.join(home, "var", "log", "splunk", APP + ".log") if home else os.devnull
        h = logging.FileHandler(path)
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(h)
        log.propagate = False
        level = "ERROR"
        try:
            for e in rest_fn(service)(f"configs/conf-{APP}_settings", APP):
                if e["name"] == "logging":
                    level = e["content"].get("loglevel") or level
        except Exception:
            pass
        log.setLevel(getattr(logging, str(level).upper(), logging.ERROR))
    return log


def indexed_sources(service):
    """Sources (s3://bucket/key) already sent to an index by this app."""
    try:
        r = service.get("storage/collections/data/s3_indexed_files", owner="nobody", app=APP, output_mode="json")
        return {row.get("source") for row in json.loads(r.body.read())}
    except Exception:
        return set()


def blank(v):
    """Dashboard inputs send '*' or 'none' for 'no filter'."""
    return v in (None, "", "*", "none")


def search_range(cmd):
    """(earliest, latest) epoch of the search time range; None for an open bound (All time)."""
    try:
        info = cmd.metadata.searchinfo
        et, lt = float(info.earliest_time or 0), float(info.latest_time or 0)
    except (AttributeError, TypeError, ValueError):
        et, lt = 0, 0
    # From (UTC) / To (UTC) inputs of the Browse page win over the time picker
    f, t = utc_epoch(getattr(cmd, "from_utc", "")), utc_epoch(getattr(cmd, "to_utc", ""))
    return (f or et or None), (t or lt or None)


def utc_epoch(v):
    """'2026-12-17', '2026-12-17 09:30' or '2026-12-17T09:30:00' read as UTC; None when blank.
    Raises ValueError on any other text, so a typo is reported instead of ignored."""
    import calendar
    import time as _t
    v = (v or "").strip().replace("T", " ").rstrip("Z")
    if blank(v):
        return None
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return calendar.timegm(_t.strptime(v, fmt))
        except ValueError:
            continue
    raise ValueError(f"Date '{v}' not understood. Use YYYY-MM-DD or YYYY-MM-DD HH:MM (UTC).")
