"""Real MySQL tests against a private, non-service instance. No installed database is contacted."""
import json
import sys
from pathlib import Path
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database.transfer import Tools, stage
import os
import secrets
import socket
import subprocess
import time
from contextlib import contextmanager

from backend_smoke import ROOT, check

if Path.cwd() != ROOT:
    raise RuntimeError("Run from project root")
LOCAL = Path(".") / ".local"
MYSQL = Path(os.getenv("MYSQL_TEST_HOME", LOCAL / "mysql-8.4.11-winx64"))
DB = LOCAL / "db84"


@contextmanager
def instance():
    LOCAL.mkdir(exist_ok=True)
    exe = (MYSQL / "bin/mysqld.exe").resolve()
    args = ["mysqld.exe", "--no-defaults", "--basedir=.", "--datadir=" + os.path.relpath(DB, MYSQL), "--mysqlx=OFF"]
    if not DB.exists():
        subprocess.run(args + ["--initialize-insecure", "--console"], cwd=MYSQL, executable=exe, check=True)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    init = LOCAL / "init-private.sql"
    password = secrets.token_hex(24)
    init.write_text(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{password}';\n", encoding="ascii")
    defaults = LOCAL / "mysql-test.cnf"
    defaults.write_text(f"[client]\nuser=root\npassword={password}\nhost=127.0.0.1\nport={port}\nprotocol=TCP\ndefault-character-set=utf8mb4\n",encoding="ascii")
    def run(tool, *options, text=None, check=True):
        return subprocess.run([MYSQL / ("bin/" + tool + ".exe"), "--defaults-file="+str(defaults), *options],
                              input=text, capture_output=True, encoding="utf8",errors="replace",check=check)
    def sql(statement):
        result = run("mysql", "-N", "-B", text=statement, check=False)
        if result.returncode:
            raise RuntimeError(result.stderr[-1000:])
        return result.stdout.strip()

    with (LOCAL / "mysql-test.log").open("wb") as log:
        proc = subprocess.Popen(args + ["--console", "--bind-address=127.0.0.1",
            f"--port={port}", "--init-file=" + os.path.relpath(init, DB)], cwd=MYSQL, executable=exe, stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(80):
                time.sleep(.25)
                if proc.poll() is not None:
                    raise RuntimeError("See .local/mysql-test.log")
                if run("mysql","-e","SELECT 1",check=False).returncode == 0:
                    break
            else:
                raise TimeoutError("MySQL startup failed")
            init.unlink()
            print("Private MySQL",sql("SELECT VERSION()"),"loopback",port,flush=True)
            yield port, sql, run, defaults
        finally:
            if proc.poll() is None:
                run("mysqladmin","shutdown",check=False)
                try:
                    proc.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    proc.terminate()
                    proc.wait(timeout=10)
            defaults.unlink(missing_ok=True)
            init.unlink(missing_ok=True)


def migrate(port,sql,validate=True):
    name = "rd_test_" + secrets.token_hex(5)
    pw = secrets.token_hex(24)
    sql(f"CREATE DATABASE {name} CHARACTER SET utf8mb4; CREATE USER '{name}'@'localhost' IDENTIFIED BY '{pw}'; GRANT ALL ON {name}.* TO '{name}'@'localhost';")
    os.environ.update(RONG_DB_URL=f"jdbc:mysql://127.0.0.1:{port}/{name}?sslMode=REQUIRED&connectionTimeZone=UTC",
                      RONG_DB_USER=name, RONG_DB_PASSWORD=pw, RONG_JWT_SECRET=secrets.token_hex(32))
    if not validate: return name
    for _ in range(2):
        check("prod")
        assert sql(f"SELECT COUNT(*) FROM {name}.flyway_schema_history WHERE success=1") == str(len(list((ROOT/"backend/rongedai-app/src/main/resources/db/migration").glob("V*.sql"))))
        assert sql(f"SELECT COUNT(*) FROM {name}.app_role") == "10"
        for table in ["staff","customer","loan_case","ledger_entry","import_stage"]:
            assert sql(f"SELECT COUNT(*) FROM {name}.{table}") == "0"
    print("Flyway migrations x2, clean business tables OK",flush=True)
    return name


if __name__ == "__main__":
    with instance() as (port,sql,run,defaults):
        name = migrate(port,sql)

        tools=Tools(MYSQL,defaults,name)
        for _ in range(2):
            tools.query(stage(ROOT/"v3/server/seed.json"))
            tools.query(stage(ROOT/"database/seed/example.json"))
        assert tools.query("SELECT COUNT(*) FROM import_stage")=="187"
        assert tools.query("SELECT COUNT(*) FROM loan_case")=="0"
        assert tools.query("SELECT COUNT(*) FROM import_stage WHERE issue='RECONCILE_LEDGER'")=="91"
        print("Duplicate-safe imports, 187 staged, 91 financial reviews, 0 live loans",flush=True)
        # Isolated synthetic transaction to test version references and recovery.
        tools.query("""
        INSERT INTO staff(username,display_name,password_hash) VALUES('fixture','测试','disabled');
        INSERT INTO customer(code,name,owner_id,department_id) VALUES ('X','测试',1,1);
        INSERT INTO product(code) VALUES('P');
        INSERT INTO product_version VALUES(1,1,'产品',4,0,1,5000,1,24,'{}');
        INSERT INTO loan_case(id,customer_id,product_id,product_version,creator_id,state,amount,term_months,repayment_method,details)
        VALUES ('C',1,1,1,1,'ACTIVE',1000,6,'等额本金','{}');
        INSERT INTO approval_event(case_id,actor_id,from_state,to_state,action,note) VALUES ('C',1,'REVIEW','CONTRACT','review','复核');
        INSERT INTO ledger_entry(case_id,channel,reference_no,kind,amount,actor_id) VALUES ('C','mock','F001','DISBURSE',1000,1);
        INSERT INTO installment VALUES('C',1,'2026-12-20',1000,0,250,0,1);
        INSERT INTO ledger_entry(case_id,channel,reference_no,kind,amount,actor_id) VALUES ('C','mock','R001','REPAY',250,1);
        """)
        restore = name+"_restore"
        sql(f"CREATE DATABASE {restore} CHARACTER SET utf8mb4")
        recovered=Tools(MYSQL,defaults,restore)
        with tempfile.TemporaryDirectory(dir=LOCAL) as temp:
            file=Path(temp)/"test.sql"
            tools.backup(file)
            recovered.restore(file)
            try:
                recovered.restore(file)
            except ValueError:
                pass
            else:
                raise AssertionError("Non-empty destination accepted")
        for query in ["SELECT * FROM import_stage ORDER BY 1,2,3","SELECT * FROM approval_event",
                      "SELECT * FROM product_version","SELECT * FROM ledger_entry ORDER BY id",
                      "SELECT * FROM installment","SELECT * FROM loan_case"]:
            assert tools.query(query)==recovered.query(query)
        assert recovered.query("SELECT SUM(principal-paid_principal) FROM installment")=="750.00"
        assert recovered.query("SELECT SUM(IF(kind='DISBURSE',amount,-amount)) FROM ledger_entry")=="750.00"
        print("Snapshot, decisions, ledger and balance restored. Nonempty restore refused.",flush=True)
