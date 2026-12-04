"""Pick the version for a release build and write it into config/app_config.py.

Uses SOURCE_APP_VERSION if it is newer than every release tag, otherwise the
latest tag with its last number increased. Prints the chosen version.
"""
import re
import subprocess
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config" / "app_config.py"
PATTERN = re.compile(r'(?m)^SOURCE_APP_VERSION = "(\d+)\.(\d+)\.(\d+)"')


def next_version(source: tuple[int, ...], tags: list[tuple[int, ...]]) -> tuple[int, ...]:
    latest = max(tags, default=(0, 0, 0))
    return source if source > latest else (*latest[:2], latest[2] + 1)


if __name__ == "__main__":
    text = CONFIG.read_text(encoding="utf-8")
    source = tuple(map(int, PATTERN.search(text).groups()))
    refs = subprocess.check_output(["git", "ls-remote", "--tags", "origin"], text=True)
    tags = [tuple(map(int, m)) for m in re.findall(r"refs/tags/v(\d+)\.(\d+)\.(\d+)$", refs, re.MULTILINE)]
    version = ".".join(map(str, next_version(source, tags)))
    CONFIG.write_text(PATTERN.sub(f'SOURCE_APP_VERSION = "{version}"', text), encoding="utf-8")
    print(version)
