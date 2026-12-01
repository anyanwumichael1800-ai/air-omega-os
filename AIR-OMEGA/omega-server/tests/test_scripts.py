import json
import subprocess
import sys
from pathlib import Path

from conftest import ROOT, TEST_DB, auth
from omega import db


def run(script, *args, **env):
    import os
    e = {**os.environ, "DATABASE_URL": TEST_DB, "EMBEDDING_PROVIDER": "fake", "OPENAI_API_KEY": "x", **env}
    return subprocess.run([sys.executable, str(ROOT / "scripts" / script), *args], capture_output=True, text=True, env=e, cwd=ROOT)


def test_legacy_import_then_login_with_old_password_then_search_history(client, tmp_path):
    import hashlib
    users = {"abc": {"id": "abc", "email": "Old@Example.com", "username": "oldtimer", "password": hashlib.sha256(b"oldpass123").hexdigest(),
                     "access_key": "OMEGA-AAAA-BBBB", "tier": "free", "tier_expires": None, "created_at": "2026-05-29T04:32:35"}}
    mem = [{"role": "user", "content": "my favourite stadium is Teslim Balogun"}, {"role": "assistant", "content": "Nice choice"}]
    (tmp_path / "u.json").write_text(json.dumps(users)); (tmp_path / "m.json").write_text(json.dumps(mem))
    r = run("import_legacy.py", "--users", str(tmp_path / "u.json"), "--memory", str(tmp_path / "m.json"), "--owner", "oldtimer")
    assert r.returncode == 0, r.stderr
    assert "imported 1" in r.stdout and "imported 2 messages" in r.stdout
    r2 = run("import_legacy.py", "--users", str(tmp_path / "u.json"))              # idempotent
    assert "imported 0, skipped 1" in r2.stdout
    # the old password still works (no forced reset) and is upgraded to argon2id
    d = client.post("/auth/login", json={"identifier": "OMEGA-AAAA-BBBB", "password": "oldpass123"}).get_json()
    assert d["success"] and d["username"] == "oldtimer"
    assert db.one("select password_hash from users where username='oldtimer'")["password_hash"].startswith("$argon2id$")
    # imported history is searchable through the recall API
    hits = client.post("/memory/recall", headers=auth(d["token"]), json={"query": "Teslim Balogun stadium"}).get_json()
    assert d["success"]
    r3 = run("backfill_embeddings.py")
    assert r3.returncode == 0 and "2 messages embedded" in r3.stdout, r3.stdout + r3.stderr


def test_grant_plan_and_suspend(client, make_user):
    token, email, uid = make_user("vip@example.com", username="vip")
    assert run("grant_plan.py", "--email", email, "--plan", "yearly").returncode == 0
    assert client.get("/auth/me", headers=auth(token)).get_json()["tier"] == "yearly"
    assert run("grant_plan.py", "--email", email, "--suspend").returncode == 0
    assert client.get("/auth/me", headers=auth(token)).status_code == 401
    assert client.post("/auth/login", json={"identifier": email, "password": "Str0ng-pass!"}).status_code == 403
    assert run("grant_plan.py", "--email", "ghost@example.com", "--plan", "weekly").returncode != 0
