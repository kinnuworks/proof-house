"""Prepares a fresh self-hosted Flagsmith (docker compose) for Proof House: creates the first admin
user, and writes SANDBOX_URL and SANDBOX_TOKEN into .env.local. Used by CI; safe to run locally on a
fresh instance. On an instance that already has users it does nothing and says so.

    python bench/bootstrap.py [--url http://localhost:8000]
"""

import argparse
import json
import os
import secrets
import time
import urllib.error
import urllib.request


def call(url, method="GET", body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Token " + token
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read() or b"null")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--env-file", default=".env.local")
    args = ap.parse_args()
    for _ in range(90):
        try:
            version = call(args.url + "/version/")
            break
        except (urllib.error.URLError, ConnectionError):
            time.sleep(2)
    else:
        raise SystemExit(f"Flagsmith at {args.url} did not come up")
    if (version.get("self_hosted_data") or {}).get("has_users"):
        raise SystemExit("this instance already has users; set SANDBOX_TOKEN in .env.local yourself")
    password = secrets.token_urlsafe(24)
    user = call(args.url + "/api/v1/auth/users/", "POST", {
        "email": "admin@proof-house.test", "password": password, "re_password": password,
        "first_name": "Proof", "last_name": "House", "superuser": True,
    })
    with open(args.env_file, "a") as f:
        f.write(f"SANDBOX_URL={args.url}\nSANDBOX_TOKEN={user['key']}\n")
    os.chmod(args.env_file, 0o600)
    print(f"bootstrapped {args.url}: admin user created, SANDBOX_TOKEN written to {args.env_file}")


if __name__ == "__main__":
    main()
