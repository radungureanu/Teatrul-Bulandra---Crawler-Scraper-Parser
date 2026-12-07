import argparse
import runpy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Caiet de sală · Bulandra")
    parser.add_argument("task", nargs="?", choices=("web", "update", "test"), default="web")
    task = parser.parse_args().task
    sys.path.insert(0, str(ROOT / "dependente.zip"))
    if task == "test":
        tests = unittest.defaultTestLoader.discover(str(ROOT / "tests"))
        return 0 if unittest.TextTestRunner(verbosity=2).run(tests).wasSuccessful() else 1
    runpy.run_module("crawler" if task == "update" else "app", run_name="__main__")
    return 0


if __name__ == "__main__":
    sys.exit(main())
