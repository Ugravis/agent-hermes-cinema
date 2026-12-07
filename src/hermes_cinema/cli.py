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
    args = parser.parse_args(argv)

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
    elif args.command == "enrich":
        from hermes_cinema.sources.tmdb import enrich

        for key, value in asdict(enrich(conn)).items():
            print(f"{key}: {value}")


if __name__ == "__main__":
    main()
