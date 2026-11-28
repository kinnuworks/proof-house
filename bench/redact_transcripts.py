"""Copies the agents' transcripts into evidence/transcripts/<label>/ with every Flagsmith
environment key replaced by <env-key>. The keys belonged to throwaway sandbox organisations on a
local, self-hosted Flagsmith, deleted after each job, but they are keys, so they don't go public.

    python bench/redact_transcripts.py main replication-r2 demo demo-control
"""

import os
import re
import sys

KEY = re.compile(r"(?<![A-Za-z0-9_])[A-Za-z0-9]{22}(?![A-Za-z0-9_])")


def main(labels):
    for label in labels:
        src = os.path.join("runs", label)
        dst = os.path.join("evidence", "transcripts", label)
        os.makedirs(dst, exist_ok=True)
        n = 0
        for run in sorted(os.listdir(src)):
            path = os.path.join(src, run, "transcript.txt")
            if not os.path.isfile(path):
                continue
            text = KEY.sub("<env-key>", open(path, errors="replace").read())
            with open(os.path.join(dst, run + ".txt"), "w") as f:
                f.write(text)
            n += 1
        print(f"{label}: {n} transcripts -> {dst}")


if __name__ == "__main__":
    main(sys.argv[1:] or ["main", "replication-r2"])
