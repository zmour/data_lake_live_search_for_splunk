"""AWS Glue Data Catalog (databases, tables) and Athena queries, signed with the AWS account of the
Splunk Add-on for AWS. Read only: Athena writes its result files to the workgroup's output location."""
import json
import time

from . import sigv4
from .aws import AwsError
from .net import HttpError, request


class AthenaClient:
    def __init__(self, s3client, region=None, workgroup="primary", output=None):
        c = s3client
        self.ak, self.sk, self.token = c.ak, c.sk, c.token
        self.region = region or c.region
        self.suffix, self.opener, self.timeout = c.suffix, c.opener, c.timeout
        self.workgroup, self.output = workgroup or "primary", output or None

    def _call(self, service, target, payload):
        url = f"https://{service}.{self.region}.{self.suffix}/"
        body = json.dumps(payload).encode()
        prefix = "AWSGlue" if service == "glue" else "AmazonAthena"
        h = {"Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": f"{prefix}.{target}"}
        h = sigv4.sign("POST", url, self.region, service, self.ak, self.sk, self.token, h, payload=body)
        try:
            return json.loads(request(self.opener, "POST", url, h, body, self.timeout)[2] or b"{}")
        except HttpError as e:
            raise AwsError(e.code, str(e), e.status)

    def list_roots(self):
        out, tok = [], None
        while True:
            p = {"MaxResults": 100}
            if tok:
                p["NextToken"] = tok
            j = self._call("glue", "GetDatabases", p)
            out += [d["Name"] for d in j.get("DatabaseList", [])]
            tok = j.get("NextToken")
            if not tok:
                return out

    def _tables(self, db):
        out, tok = [], None
        while True:
            p = {"DatabaseName": db, "MaxResults": 100}
            if tok:
                p["NextToken"] = tok
            j = self._call("glue", "GetTables", p)
            out += j.get("TableList", [])
            tok = j.get("NextToken")
            if not tok:
                return out

    def tables(self, db):
        return [{"table": f"{db}.{t['Name']}", "kind": t.get("TableType", "TABLE"),
                 "rows": (t.get("Parameters") or {}).get("recordCount", ""),
                 "last_altered": str(t.get("UpdateTime", ""))} for t in self._tables(db)]

    def time_column(self, table):
        db, _, name = table.partition(".")
        t = self._call("glue", "GetTable", {"DatabaseName": db, "Name": name}).get("Table", {})
        for c in (t.get("StorageDescriptor") or {}).get("Columns", []):
            if c.get("Type", "").startswith("timestamp"):
                return c["Name"]
        return None

    def query(self, sql, max_rows=10000):
        p = {"QueryString": sql, "WorkGroup": self.workgroup}
        if self.output:
            p["ResultConfiguration"] = {"OutputLocation": self.output}
        qid = self._call("athena", "StartQueryExecution", p)["QueryExecutionId"]
        deadline, wait = time.time() + 180, 0.5
        while True:
            st = self._call("athena", "GetQueryExecution", {"QueryExecutionId": qid})["QueryExecution"]["Status"]
            if st["State"] == "SUCCEEDED":
                break
            if st["State"] in ("FAILED", "CANCELLED"):
                raise AwsError("AthenaQuery" + st["State"].title(), st.get("StateChangeReason", ""))
            if time.time() > deadline:
                raise AwsError("Timeout", "Athena query still running after 180 s")
            time.sleep(wait)
            wait = min(wait * 1.5, 3)
        rows, cols, tok = [], None, None
        while len(rows) < max_rows:
            p = {"QueryExecutionId": qid, "MaxResults": 1000}
            if tok:
                p["NextToken"] = tok
            j = self._call("athena", "GetQueryResults", p)
            data = j.get("ResultSet", {}).get("Rows", [])
            if cols is None:
                cols = [c.get("VarCharValue") for c in data[0]["Data"]] if data else []
                data = data[1:]
            rows += [{k: d.get("VarCharValue") for k, d in zip(cols, r["Data"])} for r in data]
            tok = j.get("NextToken")
            if not tok:
                break
        return rows[:max_rows]

    def select(self, table, et, lt, limit):
        col = self.time_column(table)
        db, _, name = table.partition(".")
        where, order = [], ""
        if col:
            if et:
                where.append(f'"{col}" >= from_unixtime({int(et)})')
            if lt:
                where.append(f'"{col}" < from_unixtime({int(lt)})')
            order = f' ORDER BY "{col}" DESC'
        sql = f'SELECT * FROM "{db}"."{name}"' + (" WHERE " + " AND ".join(where) if where else "") + order + f" LIMIT {int(limit)}"
        return self.query(sql, limit), col
