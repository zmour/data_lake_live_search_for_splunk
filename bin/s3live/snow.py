"""Snowflake through Splunk DB Connect: the app reuses the DB Connect connection (driver, identity, network)
by running `| dbxquery` as a nested search, so no Snowflake secret ever reaches this app."""
import json
import re

from .net import HttpError

NAME = re.compile(r"^[A-Za-z_][\w$]*$")


def ident(v):
    """Quote a Snowflake identifier unless it is a plain upper-case name."""
    if NAME.match(v) and v.upper() == v:
        return v
    return '"' + v.replace('"', '""') + '"'


def lit(v):
    return "'" + str(v).replace("'", "''") + "'"


class SnowClient:
    def __init__(self, service, connection, timeout=120):
        self.service, self.conn, self.timeout = service, connection, timeout

    def query(self, sql, max_rows=10000):
        q = '| dbxquery connection=%s maxrows=%d query="%s"' % (json.dumps(self.conn), int(max_rows), sql.replace("\\", "\\\\").replace('"', '\\"'))
        try:
            r = self.service.jobs.oneshot(q, output_mode="json", count=0)
            j = json.loads(r.read())
        except Exception as e:  # DB Connect missing, connection refused, SQL error
            raise HttpError("DBConnect", str(e)[:400])
        for m in j.get("messages", []):
            if m.get("type") in ("FATAL", "ERROR"):
                raise HttpError("DBConnect", m.get("text", "")[:400])
        return j.get("results", [])

    def list_roots(self):
        rows = self.query("SHOW SCHEMAS IN ACCOUNT", 5000)
        out = []
        for r in rows:
            db, sc = r.get("database_name") or r.get("DATABASE_NAME"), r.get("name") or r.get("NAME")
            if db and sc and sc != "INFORMATION_SCHEMA":
                out.append(f"{db}.{sc}")
        return sorted(set(out))

    def tables(self, root):
        db, _, sc = root.partition(".")
        rows = self.query(f"SELECT TABLE_NAME, TABLE_TYPE, ROW_COUNT, LAST_ALTERED FROM {ident(db)}.INFORMATION_SCHEMA.TABLES "
                          f"WHERE TABLE_SCHEMA = {lit(sc)} ORDER BY TABLE_NAME", 5000)
        return [{"table": f"{root}.{r.get('TABLE_NAME')}", "kind": r.get("TABLE_TYPE", ""), "rows": r.get("ROW_COUNT", ""),
                 "last_altered": r.get("LAST_ALTERED", "")} for r in rows]

    def time_column(self, table):
        db, sc, tb = table.split(".", 2)
        rows = self.query(f"SELECT COLUMN_NAME FROM {ident(db)}.INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = {lit(sc)} "
                          f"AND TABLE_NAME = {lit(tb)} AND (DATA_TYPE LIKE 'TIMESTAMP%' OR DATA_TYPE = 'DATE') "
                          f"ORDER BY ORDINAL_POSITION LIMIT 1", 1)
        return rows[0].get("COLUMN_NAME") if rows else None

    def select(self, table, et, lt, limit):
        col = self.time_column(table)
        fq = ".".join(ident(p) for p in table.split(".", 2))
        where, order = [], ""
        if col:
            if et:
                where.append(f"{ident(col)} >= TO_TIMESTAMP({int(et)})")
            if lt:
                where.append(f"{ident(col)} < TO_TIMESTAMP({int(lt)})")
            order = f" ORDER BY {ident(col)} DESC"
        sql = f"SELECT * FROM {fq}" + (" WHERE " + " AND ".join(where) if where else "") + order + f" LIMIT {int(limit)}"
        return self.query(sql, limit), col
