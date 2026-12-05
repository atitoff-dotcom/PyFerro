"""
CLI-точка входа для выполнения служебных команд PyFerro 2.0
(например, `python -m pyferro2 --migrate`, `python -m pyferro2 --add-admin`).
"""

import sys

from pyferro2.db.engine import Database
from pyferro2.server.app import PyFerroApp, extract_cli_db_url


def main(argv: list[str] | None = None) -> None:
    args = argv if argv is not None else sys.argv[1:]
    db_url = extract_cli_db_url(args)
    app = PyFerroApp(db=Database(db_url))
    if not app.handle_cli(args):
        print(
            "Использование:\n"
            "  python -m pyferro2 --migrate [--db <DATABASE_URL>]\n"
            "  python -m pyferro2 --add-admin [--username admin] [--password admin] [--db <DATABASE_URL>]\n"
            "Если флаг --db не указан, используется переменная окружения DATABASE_URL "
            "(по умолчанию sqlite+aiosqlite:///pyferro2.db)."
        )


if __name__ == "__main__":
    main()
