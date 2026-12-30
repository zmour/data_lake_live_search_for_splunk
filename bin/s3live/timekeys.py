"""Time windows read from S3 keys, so a period can be scanned without listing the whole bucket.

Recognised (UTC):
- folders  .../2026/ .../2026/12/ .../2026/12/17/ .../2026/12/17/09/
- hive     year=2026/month=12/day=17/hour=09/   dt=2026-12-17/   date=2026-12-17/
- names    ..._20261217T2305Z_...   (CloudTrail, VPC flow, ALB)    ...-2026-12-17-23-05-...   (Firehose)
"""
import calendar
import re

YEAR = r"((?:19|20)\d{2})"
FOLDER = re.compile(rf"(?:^|/){YEAR}/(?:(\d{{2}})/)?(?:(\d{{2}})/)?(?:(\d{{2}})/)?$")
HIVE = re.compile(r"(?:^|/)year=(\d{4})/(?:month=(\d{1,2})/)?(?:day=(\d{1,2})/)?(?:hour=(\d{1,2})/)?$")
DT = re.compile(r"(?:^|/)(?:dt|date)=(\d{4})-(\d{2})-(\d{2})(?:[-T ](\d{2}))?/$")
NAME_COMPACT = re.compile(r"(?<!\d)(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})?Z")
NAME_DASHED = re.compile(r"(?<!\d)((?:19|20)\d{2})-(\d{2})-(\d{2})[-T_](\d{2})[-:](\d{2})")
NAME_DAY = re.compile(r"(?<!\d)((?:19|20)\d{2})-?(\d{2})-?(\d{2})(?![\dT])")  # 20261217_fluentd-x.gz


def _epoch(y, mo=1, d=1, h=0, mi=0, s=0):
    return calendar.timegm((y, mo, d, h, mi, s, 0, 0, 0))


def _partial(y, mo, d, h):
    """Window covered by a date folder of year / month / day / hour precision, or None if not a date."""
    y = int(y)
    if mo is None:
        return _epoch(y), _epoch(y + 1)
    mo = int(mo)
    if not 1 <= mo <= 12:
        return None
    if d is None:
        return _epoch(y, mo), (_epoch(y + 1) if mo == 12 else _epoch(y, mo + 1))
    d = int(d)
    if not 1 <= d <= calendar.monthrange(y, mo)[1]:
        return None
    if h is None:
        start = _epoch(y, mo, d)
        return start, start + 86400
    h = int(h)
    if not 0 <= h <= 23:
        return None
    start = _epoch(y, mo, d, h)
    return start, start + 3600


def folder_window(folder):
    """Window of a folder path ending with '/', or None when the folder is not a date."""
    for rx in (FOLDER, HIVE, DT):
        m = rx.search(folder)
        if m:
            return _partial(*m.groups())
    return None


def key_window(key):
    """Window of the events a file most likely holds, from its name or its folders; None if unknown.
    A delivery timestamp in the name gets an hour of slack before it: files are written after their events."""
    name = key.rsplit("/", 1)[-1]
    for rx, before, after in ((NAME_COMPACT, 3600, 600), (NAME_DASHED, 3600, 900), (NAME_DAY, 3600, 86400 + 3600)):
        m = rx.search(name)
        if m:
            g = ([int(x) if x else 0 for x in m.groups()] + [0] * 6)[:6]
            try:
                t = _epoch(*g)
            except (ValueError, OverflowError):
                continue
            if 1 <= g[1] <= 12 and 1 <= g[2] <= 31 and g[3] <= 23:
                return t - before, t + after
    if "/" in key:
        return folder_window(key.rsplit("/", 1)[0] + "/")
    return None


def key_time(key):
    """Timestamp written in the file name, else the start of its date folder; None if neither."""
    name = key.rsplit("/", 1)[-1]
    for rx in (NAME_COMPACT, NAME_DASHED, NAME_DAY):
        m = rx.search(name)
        if m:
            g = ([int(x) if x else 0 for x in m.groups()] + [0] * 6)[:6]
            if 1 <= g[1] <= 12 and 1 <= g[2] <= 31 and g[3] <= 23:
                try:
                    return _epoch(*g)
                except (ValueError, OverflowError):
                    pass
    w = folder_window(key.rsplit("/", 1)[0] + "/") if "/" in key else None
    return w[0] if w else None


def overlaps(window, et, lt):
    """True when [start, end) meets the search range [et, lt); a missing bound is open."""
    start, end = window
    return (lt is None or start < lt) and (et is None or end > et)


def scan(client, bucket, prefix, et, lt, limit):
    """Files under prefix that may hold events of [et, lt). Date folders outside the range are never listed.
    Yields dicts from client.list_objects plus 'window' and 'time_from' ('key' or 'last_modified')."""
    from datetime import datetime
    stack, n = [prefix], 0
    while stack:
        p = stack.pop()
        folders = []
        for item in client.list_objects(bucket, p, "/", limit - n):
            if "folder" in item:
                w = folder_window(item["folder"])
                if w is None or overlaps(w, et, lt):
                    folders.append(item["folder"])
                continue
            n += 1
            w, src = key_window(item["key"]), "key"
            if w is None:
                try:
                    lm = datetime.strptime(item["last_modified"][:19], "%Y-%m-%dT%H:%M:%S")
                    t = calendar.timegm(lm.timetuple())
                    w, src = (t - 86400, t + 1), "last_modified"
                except (TypeError, ValueError):
                    w, src = (None, None), "unknown"
            if w == (None, None) or overlaps(w, et, lt):
                yield dict(item, window=w, time_from=src)
            if n >= limit:
                return
        stack.extend(sorted(folders, reverse=True))  # walk folders in name order
