"""Offline staging and restore verification for a dedicated MySQL database."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
from decimal import Decimal


def literal(s):
    return "CONVERT(X'" + str(s).encode().hex() + "' USING utf8mb4)"


def stage_data(file):
    if file.suffix == ".sqlite":
        with sqlite3.connect(file.resolve().as_uri() + "?mode=ro", uri=True) as con:
            config = json.loads(con.execute("SELECT body FROM config WHERE id='lab'").fetchone()[0])
            records = [{"type": k, "id": r["id"], "data": r}
                       for k, key in [("product","products"), ("customer","customers")] for r in config[key]]
            records.extend({"type":"application","id":k,"data":json.loads(v)}
                           for k,v in con.execute("SELECT id,body FROM cases"))
            records.extend({"type":"event","id":row[0],"data":dict(zip(["id","at","ref","actor","action","note","request"],row))}
                           for row in con.execute("SELECT id,at,ref,actor,action,note,request FROM events"))
            return "v3-sqlite", records
    x = json.loads(file.read_text("utf-8-sig"))
    if "cases" in x:
        return "v3-seed", [{"type": k, "id": r["id"], "data":r}
              for k,key in [("product","products"),("customer","customers"),("application","cases")]
              for r in x[key]]
    return x["source"], x["records"]


def stage(file):
    source, records = stage_data(file)
    if not isinstance(source,str) or not 1 <= len(source) <= 96:
        raise ValueError("invalid source")
    lines = ["START TRANSACTION;"]
    seen = set()
    for row in records:
        kind, key, data = row["type"], str(row["id"]), row["data"]
        if kind not in {"customer","product","application","event"} or not isinstance(data,dict):
            raise ValueError("invalid type")
        identity = kind, key.casefold()
        if identity in seen or not 1 <= len(key) <= 96:
            raise ValueError("invalid or duplicate key " + key)
        seen.add(identity)
        issue = ""
        if kind == "application":
            try:
                amount = Decimal(str(data["amount"]))
                if not amount.is_finite() or amount<=0 or amount!=round(amount,2) or int(data["term"])<=0:
                    issue="INVALID_AMOUNT_OR_TERM"
            except (KeyError, TypeError,ArithmeticError,ValueError):
                issue="INVALID_AMOUNT_OR_TERM"
            if data.get("s") not in range(7) and data.get("state") not in (
                    "INITIAL","SUPPLEMENT","REVIEW","CONTRACT","ACTIVE","SETTLED","REJECTED"):
                issue="UNKNOWN_STATE"
            if not issue and (data.get("paid") or data.get("s") in (4,5) or data.get("state") in ("ACTIVE","SETTLED")):
                issue="RECONCILE_LEDGER"
        payload = json.dumps(data, ensure_ascii=False, sort_keys=True,allow_nan=False)
        fields = ",".join(map(literal,[source, kind, key, payload])) + "," + (literal(issue) if issue else "NULL")
        lines.append("INSERT INTO import_stage(source_id,record_type,external_id,payload,issue) VALUES (" +
                     fields + ") AS new ON DUPLICATE KEY UPDATE payload=new.payload, issue=new.issue;")
    return "\n".join(lines+["COMMIT;"])


class Tools:
    def __init__(self,home,config,database):
        if not re.fullmatch("[a-zA-Z0-9_]{1,64}",database):
            raise ValueError("invalid database name")
        self.home = Path(home)
        self.config = Path(os.path.relpath(Path(config).resolve(strict=True)))
        self.db = database

    def run(self,name,*opts,**io):
        return subprocess.run([self.home / "bin" / (name+".exe" if os.name=="nt" else name),
            "--defaults-file="+str(self.config),"--default-character-set=utf8mb4",*opts,self.db],
            check=True,**io)

    def query(self,sql):
        return self.run("mysql","-N","-B",input=sql.encode(),stdout=subprocess.PIPE).stdout.decode("utf8").strip()

    def backup(self,file):
        with file.open("xb") as f:
            self.run("mysqldump","--single-transaction","--no-tablespaces","--skip-add-drop-table",
                     "--set-gtid-purged=OFF","--hex-blob",stdout=f)
        file.with_suffix(file.suffix+".sha256").write_text(hashlib.sha256(file.read_bytes()).hexdigest(),"ascii")

    def restore(self,file):
        if self.query("SHOW TABLES;"):
            raise ValueError("restore requires an empty database")
        if hashlib.sha256(file.read_bytes()).hexdigest()!=file.with_suffix(file.suffix+".sha256").read_text("ascii").strip():
            raise ValueError("backup checksum mismatch")
        with file.open("rb") as f:
            self.run("mysql",stdin=f)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["stage","backup","restore"])
    cli.add_argument("database")
    cli.add_argument("file", type=Path)
    cli.add_argument("--home",required=True)
    cli.add_argument("--config",required=True)
    a = cli.parse_args()
    tools=Tools(a.home,a.config,a.database)
    if a.action=="stage":
        tools.query(stage(a.file))
        print(tools.query("SELECT source_id,record_type,COUNT(*),COUNT(issue) FROM import_stage GROUP BY 1,2"))
    elif a.action=="backup":
        tools.backup(a.file)
    else:
        tools.restore(a.file)
