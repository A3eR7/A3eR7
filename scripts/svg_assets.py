"""Validate SVG documents before replacing published files."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory

SVG = "{http://www.w3.org/2000/svg}svg"


def validate_svg(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"Expected regular file: {path}")
    if ET.parse(path).getroot().tag != SVG:
        raise ValueError(f"Expected SVG root in {path}")


def write_svg(path, svg):
    content = "\n".join(line.rstrip() for line in svg.splitlines()) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=path.parent) as directory:
        temporary = Path(directory) / path.name
        temporary.write_text(content, encoding="utf-8")
        validate_svg(temporary)
        temporary.replace(path)


if __name__ == "__main__":
    directory = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("assets")
    assets = sorted(directory.glob("*.svg"))
    if not assets:
        raise RuntimeError("No SVG assets found")
    for path in assets:
        validate_svg(path)
        print(f"[VALID] {path.name}")
    print(f"[SUCCESS] {len(assets)} SVG assets validated")
