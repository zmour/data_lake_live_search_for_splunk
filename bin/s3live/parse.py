"""Turn an S3 object into log events: decompress, split, timestamp, sourcetype."""
import calendar
import datetime
import gzip
import json
import re

ISO = re.compile(r"(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(\.\d+)?(Z|[+-]\d{2}:?\d{2})?")
TIME_KEYS = ("eventTime", "@timestamp", "timestamp", "time", "ts", "date", "updatedAt", "createdAt")


def sourcetype_for(key):
    """Sourcetypes used by the Splunk Add-on for AWS, guessed from the usual AWS log paths."""
    k = key.lower()
    if "/cloudtrail/" in k or "_cloudtrail_" in k:
        return "aws:cloudtrail"
    if "vpcflowlogs" in k:
        return "aws:cloudwatchlogs:vpcflow"
    if "elasticloadbalancing" in k:
        return "aws:elb:accesslogs"
    if "cloudfront" in k:
        return "aws:cloudfront:accesslogs"
    if "waf" in k:
        return "aws:waf"
    if "cloudaudit.googleapis.com" in k:
        return "google:gcp:audit"
    if "insights-logs-networksecuritygroupflowevent" in k or "flowlogflowevent" in k:
        return "mscs:nsg:flow"
    if re.search(r"\.(json|jsonl|ndjson)(\.gz)?$", k) or "/pt1h.json" in k:
        return "_json"
    return "aws:s3"


def _iso_epoch(m):
    base = datetime.datetime.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M:%S")
    t = calendar.timegm(base.timetuple()) + (float(m.group(3)) if m.group(3) else 0)
    tz = m.group(4)
    if tz and tz != "Z":
        sign = 1 if tz[0] == "+" else -1
        hh, mm = int(tz[1:3]), int(tz[-2:])
        t -= sign * (hh * 3600 + mm * 60)
    return t


def _to_epoch(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v / 1000.0 if v > 1e11 else float(v)
    if isinstance(v, str):
        if v.isdigit():
            return _to_epoch(int(v))
        m = ISO.search(v)
        if m:
            return _iso_epoch(m)
    return None


def event_time(raw, obj, fallback):
    if isinstance(obj, dict):
        for k in TIME_KEYS:
            t = _to_epoch(obj.get(k))
            if t:
                return t
    m = ISO.search(raw[:200])
    if m:
        return _iso_epoch(m)
    parts = raw.split(" ")
    if len(parts) >= 14 and parts[0].isdigit() and parts[10].isdigit():  # VPC flow log v2: start
        return float(parts[10])
    return fallback


def decode(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:4] == b"PAR1":
        raise ValueError("Parquet files are not supported")
    return data.decode("utf-8", errors="replace")


def events(data, fallback_time, max_events):
    """Yield (epoch_time, raw) for each event of one object."""
    text = decode(data)
    stripped = text.lstrip()
    if stripped[:1] in "{[":
        try:
            doc = json.loads(stripped)
        except ValueError:
            doc = None  # not one JSON document: newline-delimited JSON or plain lines
        if isinstance(doc, dict):  # CloudTrail "Records", Azure diagnostic logs "records"
            for k in ("Records", "records"):
                if isinstance(doc.get(k), list):
                    doc = doc[k]
                    break
        if isinstance(doc, (list, dict)):
            for i, rec in enumerate(doc if isinstance(doc, list) else [doc]):
                if i >= max_events:
                    return
                raw = json.dumps(rec, separators=(",", ":"), ensure_ascii=False)
                yield event_time(raw, rec, fallback_time), raw
            return
    n = 0
    for line in text.splitlines():
        if not line.strip() or line.startswith("version account-id"):  # VPC flow header
            continue
        if n >= max_events:
            return
        n += 1
        obj = None
        if line.lstrip().startswith("{"):
            try:
                obj = json.loads(line)
            except ValueError:
                pass
        yield event_time(line, obj, fallback_time), line


def iso(t):
    return datetime.datetime.fromtimestamp(t, datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
