"""Deletes leftover job organisations on the sandbox instance (after a crash)."""
from proofhouse.fs import sandbox_admin

a = sandbox_admin()
n = 0
for o in a.all("/organisations/"):
    if o["name"].startswith("job-"):
        a.delete(f"/organisations/{o['id']}/")
        n += 1
print(f"deleted {n} job organisations")
