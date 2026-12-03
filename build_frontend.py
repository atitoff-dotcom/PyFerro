"""
Сборка фронтенда и копирование `frontend/dist` -> `src/pyferro2/frontend/dist`.

Запуск перед публикацией wheel/PyPI:  python build_frontend.py [--skip-build]
"""

from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
FRONTEND = ROOT / "frontend"
DIST = FRONTEND / "dist"
TARGET = ROOT / "src" / "pyferro2" / "frontend" / "dist"


def main(argv: list[str]) -> int:
    if "--skip-build" not in argv:
        npm = shutil.which("npm")
        if npm is None:
            print("ERROR: npm не найден в PATH", file=sys.stderr)
            return 1
        subprocess.run([npm, "run", "build"], cwd=FRONTEND, check=True)

    if not (DIST / "index.html").is_file():
        print(f"ERROR: {DIST} не содержит index.html (сборка не выполнена?)", file=sys.stderr)
        return 1

    if TARGET.exists():
        shutil.rmtree(TARGET)
    shutil.copytree(DIST, TARGET)
    print(f"OK: {DIST} -> {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
