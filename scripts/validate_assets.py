"""Check README image links and self-contained SVG assets."""
import re
import sys
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
NS = "{http://www.w3.org/2000/svg}"
ALLOWED = set("svg title desc rect text path circle ellipse g style animate animateMotion".split())
ATTRIBUTES = set("""
    viewBox role width height rx fill stroke opacity x y cx cy r ry transform d
    stroke-width stroke-linecap stroke-linejoin stroke-dasharray text-anchor font-family
    font-size font-weight class attributeName values keyTimes dur repeatCount path
""".split())
REDUCED_MOTION = "@media (prefers-reduced-motion: reduce) {.motion {display:none}}"


def validate_svg(file):
    raw = file.read_bytes()
    if re.search(rb"<!\s*(?:DOCTYPE|ENTITY)", raw, re.IGNORECASE):
        raise ValueError("XML declarations for DTDs and entities are forbidden")
    root = ET.fromstring(raw)
    if root.tag != NS + "svg" or not root.get("viewBox"):
        raise ValueError("expected an SVG root with a viewBox")
    for name in ("title", "desc"):
        if not root.findtext(NS + name, "").strip():
            raise ValueError(f"missing {name}")
    for node in root.iter():
        if not node.tag.startswith(NS) or node.tag[len(NS):] not in ALLOWED:
            raise ValueError(f"unexpected element {node.tag}")
        for name, value in node.attrib.items():
            if name not in ATTRIBUTES or re.search(r"url\s*\(|javascript\s*:", value, re.I):
                raise ValueError(f"unexpected or unsafe attribute {name}")
        if node.tag == NS + "style" and (node.text or "").strip() != REDUCED_MOTION:
            raise ValueError("unexpected SVG stylesheet")
        if node.tag == NS + "animate" and node.get("attributeName") not in {"opacity", "ry"}:
            raise ValueError("unexpected animation target")


class ReadmeImages(HTMLParser):
    def __init__(self):
        super().__init__()
        self.entries = []

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == "img":
            self.entries.append((attrs.get("src", ""), attrs.get("alt", "")))
        if tag == "source":
            for source in attrs.get("srcset", "").split(","):
                parts = source.split()
                self.entries.append((parts[0] if parts else "", "picture alternative"))


def validate_image(target, alt):
    if not alt.strip():
        raise ValueError("missing alt text")
    parsed = urlsplit(target)
    path = unquote(parsed.path)
    parts = path.split("/")
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment:
        raise ValueError("image source must be repository-relative")
    if parts[0] != "assets" or any(part in {"", ".", ".."} or "\\" in part for part in parts):
        raise ValueError("invalid asset path")
    current = ROOT
    for part in parts:
        if not current.is_dir() or part not in {child.name for child in current.iterdir()}:
            raise ValueError("missing file or path case mismatch")
        current = current / part
    if not current.is_file() or not current.resolve().is_relative_to(ASSETS.resolve()):
        raise ValueError("image source must resolve to a file in assets")


def main():
    errors = []
    parser = ReadmeImages()
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    parser.feed(readme)
    markdown = re.findall(r"!\[([^\]]*)\]\(([^)\s]*)\)", readme)
    for target, alt in parser.entries + [(target, alt) for alt, target in markdown]:
        try:
            validate_image(target, alt)
        except ValueError as error:
            errors.append(f"README image {target!r}: {error}")

    total = 0
    files = [file for file in ASSETS.rglob("*") if file.is_file()]
    for file in files:
        try:
            size = file.stat().st_size
            total += size
            if file.suffix == ".svg" and size <= 150_000:
                validate_svg(file)
            elif file.suffix != ".gif" or size > 600_000:
                raise ValueError("unexpected format or asset exceeds its size budget")
        except (OSError, ValueError, ET.ParseError) as error:
            errors.append(f"{file.relative_to(ROOT)}: {error}")
    if total > 2_000_000:
        errors.append("assets exceed the 2 MB budget")
    if not files:
        errors.append("no assets found")
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"Validated {len(files)} assets ({total:,} bytes) and all README image references.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
