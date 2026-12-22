#!/usr/bin/env python3
"""Draws the Catchup logo, a pixel-art ketchup bottle whose label carries a two-line diff, the
"CATCHUP" wordmark, and the pictures the website uses. Run it to rebuild every image from the
grids below:

    python3 assets/make_logo.py

Writes assets/logo.svg, assets/logo.png, assets/banner-light.svg, assets/banner-dark.svg,
.claude-plugin/icon.png and docs/favicon.png. For the website it also writes docs/img/bottle.png
(the bottle with no tile behind it, 32x32), docs/img/kind-*.png (eight 16x16 icons, one for each
kind of decision) and docs/og.png (the 1200x630 social card). The docs/img pictures are one pixel
a cell with a see-through background, for the page to scale up. It needs nothing but Python.
"""
import os
import struct
import zlib

# The PICO-8 palette, the usual one for pixel art.
COLORS = {
    "N": "#1D2B53",  # tile: dark blue
    "K": "#000000",  # outline
    "R": "#FF004D",  # ketchup
    "D": "#7E2553",  # ketchup in shade
    "L": "#FF77A8",  # highlight on the glass
    "W": "#FFF1E8",  # cap and label
    "S": "#C2C3C7",  # cap and label in shade
    "G": "#008751",  # tomato leaves, and the added line
    "O": "#FFA300",  # the rest are for the small icons: orange
    "Y": "#FFEC27",  # yellow
    "E": "#00E436",  # bright green
    "B": "#29ADFF",  # blue
    "V": "#83769C",  # lavender, the shade for blue and grey
    "M": "#AB5236",  # brown, the shade for orange
    "F": "#FFCCAA",  # peach
}
SIZE = 32


def bottle(tile=True):
    """The 32x32 icon as rows of palette letters, '.' for see-through. Without the tile, only the bottle."""
    g = [["N" if tile else "."] * SIZE for _ in range(SIZE)]
    for r, c in ((0, 0), (0, 1), (1, 0)):  # stepped corners
        for rr, cc in ((r, c), (r, SIZE - 1 - c), (SIZE - 1 - r, c), (SIZE - 1 - r, SIZE - 1 - c)):
            g[rr][cc] = "."

    def span(row, start, end, letter):
        for col in range(start, end + 1):
            g[row][col] = letter

    def glass(row, left, right):
        """One row of the bottle: outline, a highlight on the left, shade on the right."""
        span(row, left, right, "R")
        g[row][left], g[row][right] = "K", "K"
        g[row][left + 1], g[row][right - 1] = "L", "D"

    span(2, 13, 18, "K")                      # cap
    for row in (3, 4, 5):
        span(row, 12, 19, "W")
        g[row][12], g[row][19], g[row][18] = "K", "K", "S"
    span(6, 12, 19, "K")
    for row in (7, 8, 9):                     # neck
        glass(row, 13, 18)
    glass(10, 12, 19)                         # shoulders
    glass(11, 11, 20)
    glass(12, 10, 21)
    glass(13, 9, 22)
    for row in range(14, 29):                 # body
        glass(row, 8, 23)
    span(29, 9, 22, "K")                      # base
    for row in range(16, 25):                 # label, wrapped round the body
        span(row, 9, 22, "W")
        g[row][22] = "S"
    g[17][12] = "G"                           # a tomato on the label: stem, leaves, fruit
    span(18, 11, 13, "G")
    for row in (19, 20, 21):
        span(row, 10, 14, "R")
    span(22, 11, 13, "R")
    g[19][11] = "L"
    span(19, 16, 20, "G")                     # and a diff: one line added, one removed
    span(21, 16, 19, "R")
    return ["".join(row) for row in g]


# One 16x16 icon for each kind of decision. Same rules as the bottle: a black outline, light from
# the top left, shade on the right. Each has to read on dark blue and on cream.
ICONS = {
    "design": [                               # two parts and what crosses between them
        "................",
        ".KKKKKKK........",
        ".KWBBBBKKKKKK...",
        ".KBBBBBYYYYYK...",
        ".KBBBBBKKKKYK...",
        ".KBBBBBK..KYK...",
        ".KKKKKKK..KYK...",
        "..........KYK...",
        "..........KYK...",
        "........KKKYKKK.",
        "........KWLLLLK.",
        "........KLLLLLK.",
        "........KLLLLLK.",
        "........KLLLLLK.",
        "........KKKKKKK.",
        "................",
    ],
    "algorithm": [                            # bars sorted by height
        "................",
        "..........KKKK..",
        "..........KWEK..",
        "..........KEGK..",
        ".......KKKKEGK..",
        ".......KEEKEGK..",
        ".......KEGKEGK..",
        "....KKKKEGKEGK..",
        "....KEEKEGKEGK..",
        "....KEGKEGKEGK..",
        ".KKKKEGKEGKEGK..",
        ".KEEKEGKEGKEGK..",
        ".KEGKEGKEGKEGK..",
        ".KEGKEGKEGKEGK..",
        ".KKKKKKKKKKKKK..",
        "................",
    ],
    "performance": [                          # a lightning bolt
        "................",
        "........KKKK....",
        ".......KWYYYK...",
        "......KYYYOK....",
        ".....KYYYOK.....",
        "....KYYYOKKKK...",
        "...KYYYYYYYYYK..",
        "..KYYYYYYYYOK...",
        "...KKKYYYYOK....",
        ".....KYYYOK.....",
        "....KYYYOK......",
        "....KYYOK.......",
        "...KYYOK........",
        "...KOKK.........",
        "....K...........",
        "................",
    ],
    "scalability": [                          # the same box at three sizes, hotter as it grows
        "................",
        ".KKKKKKKKKKKKKK.",
        ".KWRRRRRRRRRRRK.",
        ".KRRRRRRRRRRRRK.",
        ".KRRRRRRRRRRRRK.",
        ".KKKKKKKKKKRRRK.",
        ".KWOOOOOOOKRRRK.",
        ".KOOOOOOOOKRRRK.",
        ".KOOOOOOOOKRRRK.",
        ".KKKKKKOOOKRRRK.",
        ".KWYYYKOOOKRRRK.",
        ".KYYYYKOOOKRRRK.",
        ".KYYYYKOOOKRRRK.",
        ".KYYYYKOOOKRRRK.",
        ".KKKKKKKKKKKKKK.",
        "................",
    ],
    "data": [                                 # a database: three discs in a stack
        "................",
        ".....KKKKKK.....",
        "...KKSSSSSSKK...",
        "..KSWWWSSSSSSK..",
        "..KKSSSSSSSSKK..",
        "..KSKKKKKKKKVK..",
        "..KSSSSSSSSSVK..",
        "..KKSSSSSSSSKK..",
        "..KSKKKKKKKKVK..",
        "..KSSSSSSSSSVK..",
        "..KKSSSSSSSSKK..",
        "..KSKKKKKKKKVK..",
        "..KSSSSSSSSSVK..",
        "...KKSSSSSSKK...",
        ".....KKKKKK.....",
        "................",
    ],
    "dependency": [                           # a package box, seen from a corner
        "................",
        "......KKK.......",
        "....KKFFFKK.....",
        "..KKFWFFFFFKK...",
        ".KFFFFFFFFFFFK..",
        ".KKKFFFFFFFKKK..",
        ".KOOKKFFFKKMMK..",
        ".KOOOOKKKMMMMK..",
        ".KOOOOOKMMMMMK..",
        ".KOOOOOKMMMMMK..",
        ".KOOOOOKMMMMMK..",
        ".KOOOOOKMMMMMK..",
        "..KKOOOKMMMKK...",
        "....KKOKMKK.....",
        "......KKK.......",
        "................",
    ],
    "security": [                             # a padlock
        "................",
        ".....KKKKKK.....",
        "....KWSSSSSK....",
        "...KSSKKKKSSK...",
        "...KSSK..KSSK...",
        "...KSSK..KSSK...",
        "..KKKKKKKKKKKK..",
        "..KYOOOOOOOOMK..",
        "..KOOOOKKOOOMK..",
        "..KOOOKKKKOOMK..",
        "..KOOOKKKKOOMK..",
        "..KOOOOKKOOOMK..",
        "..KOOOOKKOOOMK..",
        "..KOMMMMMMMMMK..",
        "..KKKKKKKKKKKK..",
        "................",
    ],
    "behavior": [                             # an eye
        "................",
        "................",
        "................",
        ".....KKKKKK.....",
        "...KKWBBBBWKK...",
        "..KWWBBBBBBWWK..",
        ".KWWWBWBBBBWWWK.",
        ".KWWWBBKKBBWWWK.",
        ".KWWWBBKKBBWWWK.",
        ".KWWWBBBBBBWWSK.",
        "..KWWBBBBBBWSK..",
        "...KKWBBBBSKK...",
        ".....KKKKKK.....",
        "................",
        "................",
        "................",
    ],
}

FONT = {
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],  # these are for the card
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    "I": [".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "N": ["#...#", "#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#"],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "#.#.#", ".#.#."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def wordmark(text="CATCHUP"):
    """The word as rows of '#' and '.', one column between letters."""
    return ["".join(FONT[ch][row] + "." for ch in text)[:-1] for row in range(7)]


def rects(rows, x0, y0, unit, color_of):
    """SVG rects for a grid, one per run of same-coloured cells in a row."""
    out = []
    for y, row in enumerate(rows):
        x = 0
        while x < len(row):
            end = x
            while end < len(row) and row[end] == row[x]:
                end += 1
            color = color_of(row[x])
            if color:
                out.append(f'<rect x="{x0 + x * unit}" y="{y0 + y * unit}" width="{(end - x) * unit}" '
                           f'height="{unit}" fill="{color}"/>')
            x = end
    return out


def svg(width, height, body, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width * 4}" '
            f'height="{height * 4}" shape-rendering="crispEdges" role="img" aria-label="{title}">\n'
            f'<title>{title}</title>\n' + "\n".join(body) + "\n</svg>\n")


def card():
    """The 1200x630 social card as a 600x315 grid, two pixels a cell: bottle, wordmark, tagline.
    Left and right margins are 112 pixels; the bottle and the wordmark share one 16-pixel grid."""
    g = [["N"] * 600 for _ in range(315)]

    def stamp(rows, x0, y0, unit, ink=None):
        """Paints a grid onto the card, each cell as unit x unit cells; '.' paints nothing."""
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch != ".":
                    for yy in range(y0 + y * unit, y0 + (y + 1) * unit):
                        g[yy][x0 + x * unit:x0 + (x + 1) * unit] = (ink or ch) * unit

    art = [row[8:24] for row in bottle(tile=False)[2:30]]  # only the bottle's own cells, 16x28
    stamp(art, 56, 45, 8)                                  # one bottle pixel is 16 card pixels
    stamp(wordmark(), 216, 109, 8, "W")                    # so is one wordmark pixel
    stamp(wordmark("WHAT DID THE AGENT DECIDE?"), 216, 189, 2, "Y")  # and four of these make one
    return ["".join(row) for row in g]


ORIGIN = ("Pixel art drawn cell by cell in code by assets/make_logo.py in the Catchup repository. "
          "No image model, stock art or traced source was used.")

def png(rows, scale=1, alpha=True):
    """A PNG of a grid, each cell drawn as scale x scale pixels. Pass alpha=False only for a grid
    with no '.' cells: it writes plain RGB."""
    def rgba(letter):
        if letter == ".":
            return b"\x00\x00\x00\x00"
        return bytes.fromhex(COLORS[letter][1:]) + (b"\xff" if alpha else b"")

    raw = b""
    for row in rows:
        line = b"\x00" + b"".join(rgba(letter) * scale for letter in row)
        raw += line * scale

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    head = struct.pack(">IIBBBBB", len(rows[0]) * scale, len(rows) * scale, 8, 6 if alpha else 2, 0, 0, 0)
    # Where the picture came from travels inside the file, under the standard keyword and
    # the one the design tool's scan reads.
    notes = b"".join(chunk(b"tEXt", key + b"\x00" + ORIGIN.encode("latin-1"))
                     for key in (b"Source", b"impeccable:prompt"))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + notes + chunk(b"IEND", b""))


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icon = bottle()
    files = {"assets/logo.svg": svg(SIZE, SIZE, rects(icon, 0, 0, 1, COLORS.get), "Catchup")}
    word = wordmark()
    unit = 3                                   # one letter pixel is 3 icon pixels
    width = SIZE + 6 + len(word[0]) * unit
    for name, ink in (("light", "#1D2B53"), ("dark", "#FFF1E8")):
        body = rects(icon, 0, 0, 1, COLORS.get)
        body += rects(word, SIZE + 6, (SIZE - 7 * unit) // 2 + 1, unit, lambda ch: ink if ch == "#" else None)
        files[f"assets/banner-{name}.svg"] = svg(width, SIZE, body, "Catchup")
    for path, text in files.items():
        with open(os.path.join(root, path), "w", encoding="utf-8") as fh:
            fh.write(text)
    images = {"assets/logo.png": png(icon, 16), ".claude-plugin/icon.png": png(icon, 16),
              "docs/favicon.png": png(icon, 4), "docs/img/bottle.png": png(bottle(tile=False))}
    for kind, rows in ICONS.items():           # the website scales these up itself
        images[f"docs/img/kind-{kind}.png"] = png(rows)
    images["docs/og.png"] = png(card(), 2, alpha=False)
    for path, data in images.items():
        os.makedirs(os.path.dirname(os.path.join(root, path)), exist_ok=True)
        with open(os.path.join(root, path), "wb") as fh:
            fh.write(data)
    print("wrote", ", ".join(list(files) + list(images)))


if __name__ == "__main__":
    main()
