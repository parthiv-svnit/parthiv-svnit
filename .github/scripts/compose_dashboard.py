"""Combine the 3D contribution calendar and the four summary cards into one aligned SVG.

Layout (1280 px wide):
    [            3D contribution calendar            ]
    [   stats card       ] [  top langs by commit    ]
    [ top langs by repo  ] [  commits by hour        ]
"""
import base64
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
CARDS = ROOT / "profile-summary-card-output" / "tokyonight"
CAL = ROOT / "profile-3d-contrib" / "profile-custom-tokyonight.svg"
OUT = ROOT / "assets" / "dashboard.svg"

W, GAP, R = 1280, 16, 14
BG = "#1a1b27"


def size(svg: str):
    m = re.search(r'width="([\d.]+)"\s+height="([\d.]+)"', svg)
    return float(m.group(1)), float(m.group(2))


def image(path: pathlib.Path, x, y, w, h, clip):
    data = path.read_text(encoding="utf-8")
    b64 = base64.b64encode(data.encode("utf-8")).decode()
    return (
        f'<g clip-path="url(#{clip})"><rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{BG}"/>'
        f'<image x="{x}" y="{y}" width="{w}" height="{h}" preserveAspectRatio="xMidYMid meet" '
        f'href="data:image/svg+xml;base64,{b64}"/></g>'
    )


def main():
    cw, ch = size(CAL.read_text(encoding="utf-8"))
    cal_h = round(W * ch / cw)

    card_w = (W - GAP) / 2
    sw, sh = size((CARDS / "3-stats.svg").read_text(encoding="utf-8"))
    card_h = round(card_w * sh / sw)

    grid = [
        ("3-stats.svg", 0, 0),
        ("2-most-commit-language.svg", 1, 0),
        ("1-repos-per-language.svg", 0, 1),
        ("4-productive-time.svg", 1, 1),
    ]

    boxes = [(CAL, 0, 0, W, cal_h)]
    for name, col, row in grid:
        x = col * (card_w + GAP)
        y = cal_h + GAP + row * (card_h + GAP)
        boxes.append((CARDS / name, x, y, card_w, card_h))

    total_h = cal_h + 2 * (card_h + GAP)
    defs, body = [], []
    for i, (path, x, y, w, h) in enumerate(boxes):
        defs.append(f'<clipPath id="c{i}"><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{R}"/></clipPath>')
        body.append(image(path, x, y, w, h, f"c{i}"))
        body.append(
            f'<rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="{R}" '
            f'fill="none" stroke="#2f3550" stroke-width="1"/>'
        )

    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{total_h}" '
        f'viewBox="0 0 {W} {total_h}"><defs>{"".join(defs)}</defs>{"".join(body)}</svg>\n'
    )
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(svg, encoding="utf-8")
    print(f"wrote {OUT} ({W}x{total_h})")


if __name__ == "__main__":
    main()
