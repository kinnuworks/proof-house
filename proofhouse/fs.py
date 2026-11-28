"""Small Flagsmith Admin API client used by the sandbox, the grader and the experiment setup.

Two instances are in play:
- the sandbox: a self-hosted Flagsmith where every agent job gets its own project;
- Flagsmith Cloud: where the experiment that compares the skills runs.
"""

import http.client
import json
import os
import time
import urllib.error
import urllib.request


class FlagsmithError(RuntimeError):
    pass


class Admin:
    def __init__(self, base_url, auth_header):
        self.base = base_url.rstrip("/") + "/api/v1"
        self.auth = auth_header

    def call(self, method, path, body=None, ok=(200, 201, 202, 204)):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            method=method,
            data=data,
            headers={"Authorization": self.auth, "Content-Type": "application/json"},
        )
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                    if r.status not in ok:
                        raise FlagsmithError(f"{method} {path}: {r.status}")
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                detail = e.read()[:400].decode(errors="replace")
                if e.code in (429, 502, 503, 504) and attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise FlagsmithError(f"{method} {path}: {e.code} {detail}") from None
            except urllib.error.URLError as e:
                if attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise FlagsmithError(f"{method} {path}: {e.reason}") from None
            except (ConnectionError, http.client.HTTPException) as e:  # e.g. the server dropped the connection under load
                if attempt < 3:
                    time.sleep(2 * (attempt + 1))
                    continue
                raise FlagsmithError(f"{method} {path}: {type(e).__name__}: {e}") from None

    def get(self, path):
        return self.call("GET", path)

    def post(self, path, body=None):
        return self.call("POST", path, body)

    def put(self, path, body):
        return self.call("PUT", path, body)

    def delete(self, path):
        return self.call("DELETE", path)

    def all(self, path):
        """Follow paginated list responses."""
        out, url = [], path
        while url:
            page = self.get(url)
            if isinstance(page, list):
                return page
            out.extend(page.get("results", []))
            nxt = page.get("next")
            url = nxt.split("/api/v1", 1)[1] if nxt else None
        return out


def read_env_file(path):
    vals = {}
    if not os.path.exists(path):
        return vals
    for line in open(path):
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.removeprefix("export ").split("=", 1)
        vals[k.strip()] = v.strip().strip('"').strip("'")
    return vals


def sandbox_admin():
    """The self-hosted sandbox instance. Configured by SANDBOX_URL and SANDBOX_TOKEN
    (an admin user's API token), read from the environment or from .env.local."""
    env = {**read_env_file(".env.local"), **os.environ}
    url = env.get("SANDBOX_URL", "http://localhost:8000")
    tok = env.get("SANDBOX_TOKEN")
    if not tok:
        raise SystemExit("SANDBOX_TOKEN is not set: start the self-hosted Flagsmith and run `python bench/bootstrap.py`, or fill in .env.local")
    return Admin(url, "Token " + tok)


def cloud_admin():
    """Flagsmith Cloud, where the experiment runs. FLAGSMITH_API_KEY may be a user API token
    or an organisation (master) API key; FLAGSMITH_AUTH says which (Token or Api-Key)."""
    env = {**read_env_file(".env.local"), **os.environ}
    key = env.get("FLAGSMITH_API_KEY")
    if not key:
        raise SystemExit("FLAGSMITH_API_KEY is not set: copy .env.example to .env.local and fill it in (or pass --no-flagsmith to report)")
    scheme = env.get("FLAGSMITH_AUTH", "Token")
    return Admin(env.get("FLAGSMITH_CLOUD_URL", "https://api.flagsmith.com"), f"{scheme} {key}")
