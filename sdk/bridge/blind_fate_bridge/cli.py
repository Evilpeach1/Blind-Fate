"""List installed modules or check an explicitly chosen pair without touching storage."""

import argparse

from blind_fate import Source

from .catalog import API_VERSION, ModuleError, providers, query


def _list() -> int:
    for p in providers():
        print(p.capability, p.name, f"v{p.api}", p.distribution, p.version)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="blind-fate-modules")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    lookup = commands.add_parser("query")
    lookup.add_argument("capability")
    lookup.add_argument("name")
    lookup.add_argument("--api", type=int, default=API_VERSION)
    check = commands.add_parser("check")
    check.add_argument("decoder")
    check.add_argument("rules")
    args = parser.parse_args()
    if args.command == "list":
        return _list()
    source = Source("check", "local", 0, "offline", "synthetic")
    try:
        if args.command == "query":
            found = query(args.capability, args.name, api=args.api)
            print("available", found.distribution, found.version, f"v{found.api}")
            return 0
        from .assembly import connect

        plugin = connect(source, decoder=args.decoder, rules=args.rules)
    except ModuleError as exc:
        print("incompatible", exc)
        return 2
    print("compatible", plugin.config.revision)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
