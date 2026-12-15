"""Command-line entry point: `hermes-cinema <command>`."""

import argparse
from dataclasses import asdict

from hermes_cinema import db


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="hermes-cinema")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="create or migrate the database")
    p_csv = sub.add_parser("import-csv", help="import a Letterboxd export (zip or folder)")
    p_csv.add_argument("path")
    sub.add_parser("refresh-rss", help="update the diary from the Letterboxd RSS feed")
    sub.add_parser("enrich", help="resolve TMDB ids and fetch film metadata")
    p_smoke = sub.add_parser("smoke", help="check every external source (live)")
    p_smoke.add_argument("--notify", action="store_true", help="send a Telegram alert on failure")
    sub.add_parser("mcp-taste", help="run the letterboxd-taste MCP server (stdio)")
    sub.add_parser("mcp-catalog", help="run the cinema-catalog MCP server (stdio)")
    args = parser.parse_args(argv)

    if args.command == "mcp-taste":
        from hermes_cinema.mcp_servers.letterboxd_taste.server import main as serve

        return serve()
    if args.command == "mcp-catalog":
        from hermes_cinema.mcp_servers.cinema_catalog.server import main as serve

        return serve()

    conn = db.connect()
    if args.command == "init-db":
        print("database ready")
    elif args.command == "import-csv":
        from hermes_cinema.sources.letterboxd_csv import import_export

        for key, value in asdict(import_export(conn, args.path)).items():
            print(f"{key}: {value}")
    elif args.command == "refresh-rss":
        from hermes_cinema.sources.letterboxd_rss import refresh

        print(f"rss entries: {refresh(conn)}")
    elif args.command == "smoke":
        from hermes_cinema.health import smoke

        result = smoke(conn, notify=args.notify)
        for check in result["checks"]:
            print(f"{'ok ' if check['ok'] else 'FAIL'} {check['name']}: {check['detail']}")
        if not result["ok"]:
            raise SystemExit(1)
    elif args.command == "enrich":
        from hermes_cinema.sources.tmdb import enrich

        for key, value in asdict(enrich(conn)).items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
