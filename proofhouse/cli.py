"""proof-house <command>: run | report | experiment | site."""

import sys


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print("usage: proof-house run|report|experiment|site [options]\n"
              "  run         run agent jobs (build mode with --skill-file, or experiment mode with --flag)\n"
              "  report      our numbers next to Flagsmith's results, and the committed rule\n"
              "  experiment  setup | results | approve | install\n"
              "  duel        quick head-to-head between two skill files (for a pull request)\n"
              "  site        build the static results page")
        return
    cmd, rest = sys.argv[1], sys.argv[2:]
    if cmd == "run":
        from .runner import main as m
        m(rest)
    elif cmd == "report":
        from .report import main as m
        m(rest)
    elif cmd == "experiment":
        from .experiment import main as m
        m(rest)
    elif cmd == "duel":
        from .duel import main as m
        m(rest)
    elif cmd == "site":
        from .site import main as m
        m(rest)
    else:
        sys.exit(f"unknown command {cmd}")


if __name__ == "__main__":
    main()
