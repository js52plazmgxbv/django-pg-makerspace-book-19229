"""Live compose verification for the makerspace booking task.

Run by the verify service in docker-compose.yml on the internal
backend network. It proves the stack works across containers:

1. The api container answers its health endpoint (which itself
   probes the database and the cache), the legacy machine catalog
   API, and the legacy catalog page over HTTP.
2. The db container answers a direct pg8000 query and holds the
   seeded catalog rows.
3. The cache container answers a Redis ping and a set/get round
   trip through the pinned redis client.
4. In a scratch copy of the mounted repository, the starting
   workspace fails the badge and consumable behavior tests, then
   the reference patch is applied and the full behavior suite
   passes against the real Postgres service (Django creates its
   test database there; the seeded api database is not touched).

Probes whose environment is not configured are reported as
skipped, which keeps the same script runnable offline against
SQLite for the scratch copy phase. In compose every probe is
configured, so nothing is skipped there. The mounted repository
is read only; all writes go to a temporary directory.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

FAILURES = []


def check(label, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {label}" + (f" ({detail})" if detail else ""), flush=True)
    if not ok:
        FAILURES.append(label)
    return ok


def http_get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.status, response.read().decode("utf-8", "replace")


def probe_api(base):
    if not base:
        print("[SKIP] api probes (API_BASE_URL not set)", flush=True)
        return
    try:
        status, body = http_get(base + "/api/v1/health/")
        payload = json.loads(body)
        check("api health endpoint ready", status == 200 and payload.get("status") == "ready",
              f"status={status} state={payload.get('status')}")
        check("api health database probe", payload.get("database", {}).get("ok") is True,
              str(payload.get("database")))
        check("api health cache probe", payload.get("cache", {}).get("ok") is True,
              str(payload.get("cache")))
    except Exception as exc:
        check("api health endpoint ready", False, repr(exc))
    try:
        status, body = http_get(base + "/api/v1/machines/")
        payload = json.loads(body)
        rows = payload.get("results", payload) if isinstance(payload, dict) else payload
        check("api legacy catalog JSON", status == 200 and len(rows) == 16,
              f"status={status} rows={len(rows) if hasattr(rows, '__len__') else '?'}")
    except Exception as exc:
        check("api legacy catalog JSON", False, repr(exc))
    try:
        status, body = http_get(base + "/machines/")
        check("api legacy catalog page", status == 200 and len(body) > 200,
              f"status={status} bytes={len(body)}")
    except Exception as exc:
        check("api legacy catalog page", False, repr(exc))


def probe_db():
    host = os.environ.get("POSTGRES_HOST", "")
    if not host or os.environ.get("DB_ENGINE", "").lower() != "postgres":
        print("[SKIP] db probe (Postgres environment not set)", flush=True)
        return
    try:
        import pg8000.native
        conn = pg8000.native.Connection(
            user=os.environ.get("POSTGRES_USER", "makerspace"),
            password=os.environ.get("POSTGRES_PASSWORD", "makerspace-dev"),
            host=host,
            port=int(os.environ.get("POSTGRES_PORT", "5432")),
            database=os.environ.get("POSTGRES_DB", "makerspace"),
            timeout=10,
        )
        try:
            one = conn.run("SELECT 1")[0][0]
            machines = conn.run("SELECT count(*) FROM makerspace_machine")[0][0]
            members = conn.run("SELECT count(*) FROM makerspace_member")[0][0]
            conn.run("DROP TABLE IF EXISTS compose_verify_probe")
            conn.run(
                "CREATE TABLE compose_verify_probe "
                "(id integer PRIMARY KEY, note text NOT NULL)"
            )
            conn.run(
                "INSERT INTO compose_verify_probe (id, note) "
                "VALUES (1, 'live-write'), (2, 'live-write')"
            )
            probe_rows = conn.run(
                "SELECT count(*) FROM compose_verify_probe "
                "WHERE note = 'live-write'"
            )[0][0]
            conn.run("DROP TABLE compose_verify_probe")
        finally:
            conn.close()
        check("db direct pg8000 query", one == 1, f"select1={one}")
        check("db seeded catalog rows", machines == 16 and members == 50,
              f"machines={machines} members={members}")
        check("db live table write and read back", probe_rows == 2,
              f"probe_rows={probe_rows}")
    except Exception as exc:
        check("db direct pg8000 query", False, repr(exc))


def probe_cache():
    url = os.environ.get("REDIS_URL", "")
    if not url:
        print("[SKIP] cache probe (REDIS_URL not set)", flush=True)
        return
    try:
        import redis
        client = redis.Redis.from_url(url, socket_timeout=10)
        pong = client.ping()
        client.set("compose-verify:probe", "ok", ex=30)
        value = client.get("compose-verify:probe")
        counter = client.incr("compose-verify:counter")
        counter = client.incr("compose-verify:counter")
        stored = client.get("compose-verify:counter")
        client.delete("compose-verify:probe", "compose-verify:counter")
        check("cache redis ping and round trip", bool(pong) and value == b"ok",
              f"ping={pong} value={value!r}")
        check("cache redis write commands", counter == 2 and stored == b"2",
              f"counter={counter} stored={stored!r}")
    except Exception as exc:
        check("cache redis ping and round trip", False, repr(exc))


def run_tests(work_root, labels):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = os.pathsep.join([str(work_root), str(work_root / "workspace")])
    proc = subprocess.run(
        [sys.executable, "-B", "manage.py", "test", "--noinput", *labels, "-v", "1"],
        cwd=work_root / "workspace", env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = "\n".join(proc.stdout.strip().splitlines()[-6:])
    print(tail, flush=True)
    return proc.returncode


def probe_scratch(repo):
    tmp = Path(tempfile.mkdtemp(prefix="compose-verify-"))
    try:
        work = tmp / "repo"
        work.mkdir()
        for name in ["workspace", "verifier", "solution"]:
            shutil.copytree(repo / name, work / name,
                            ignore=shutil.ignore_patterns(
                                "__pycache__", "*.pyc", "db.sqlite3",
                                "test_db.sqlite3", "staticfiles"))
        nop_labels = [
            "verifier.test_booking_rules.BookingRulesTest.test_missing_badge_returns_403",
            "verifier.test_booking_rules.BookingRulesTest.test_consumables_sync_totals_in_api",
        ]
        code = run_tests(work, nop_labels)
        check("starting workspace fails badge and consumable tests", code != 0,
              f"exit={code}")
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [sys.executable, "-B", str(work / "solution" / "apply_patch.py"),
             str(work), str(work / "solution" / "reference.patch")],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if not check("reference patch applies in scratch copy", proc.returncode == 0,
                     proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""):
            return
        code = run_tests(work, [
            "verifier.test_booking_rules",
            "verifier.test_lockout_api",
            "verifier.test_e2e_playwright",
            "verifier.test_shop_console",
            "verifier.test_expanded_rules",
        ])
        check("full behavior suite passes in scratch copy", code == 0, f"exit={code}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parent.parent))
    args = parser.parse_args()
    repo = Path(args.repo).resolve()
    print(f"compose verify against repo={repo}", flush=True)
    probe_api(os.environ.get("API_BASE_URL", "").rstrip("/"))
    probe_db()
    probe_cache()
    probe_scratch(repo)
    if FAILURES:
        print("COMPOSE VERIFY FAILED: " + ", ".join(FAILURES), flush=True)
        return 1
    print("COMPOSE VERIFY OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
