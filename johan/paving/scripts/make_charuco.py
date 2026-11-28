"""Draws printable ChArUco calibration boards (A4 and A3) and writes their spec for the calibration script.

    python3 scripts/make_charuco.py            -> calibration/charuco_A4.pdf, charuco_A3.pdf, charuco_boards.json

Print at 100 % ("actual size", never "fit to page"), then measure the 100 mm line and one square with a ruler.
"""
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "calibration"
DPI = 300
MM = DPI / 25.4
DICT_NAME = "DICT_5X5_100"

BOARDS = {
    # name: paper (w, h mm, landscape), squares x, squares y, square mm, marker mm
    "A4": ((297, 210), 7, 5, 35.0, 26.0),
    "A3": ((420, 297), 9, 6, 42.0, 31.0),
}


def draw(name, paper, nx, ny, square, marker):
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, DICT_NAME))
    board = cv2.aruco.CharucoBoard((nx, ny), square / 1000, marker / 1000, dictionary)
    bw, bh = round(nx * square * MM), round(ny * square * MM)
    img = board.generateImage((bw, bh), marginSize=0, borderBits=1)

    W, H = round(paper[0] * MM), round(paper[1] * MM)
    page = np.full((H, W), 255, np.uint8)
    x0, y0 = (W - bw) // 2, round(12 * MM)
    page[y0:y0 + bh, x0:x0 + bw] = img

    font, y = cv2.FONT_HERSHEY_SIMPLEX, y0 + bh + round(9 * MM)
    text = f"ChArUco {nx}x{ny}  square {square:g} mm  marker {marker:g} mm  {DICT_NAME}  -  print at 100 %, keep flat"
    cv2.putText(page, text, (x0, y), font, 1.4, 0, 3)
    rx, ry = x0, y + round(8 * MM)  # 100 mm ruler to check the print scale
    cv2.line(page, (rx, ry), (rx + round(100 * MM), ry), 0, 4)
    for k in range(11):
        cv2.line(page, (rx + round(k * 10 * MM), ry - 18), (rx + round(k * 10 * MM), ry + 18), 0, 4)
    cv2.putText(page, "this line must measure 100 mm", (rx + round(105 * MM), ry + 12), font, 1.2, 0, 3)

    pdf = OUT / f"charuco_{name}.pdf"
    Image.fromarray(page).convert("1").save(pdf, resolution=DPI)
    return pdf, {"squares_x": nx, "squares_y": ny, "square_mm": square, "marker_mm": marker,
                 "dictionary": DICT_NAME, "paper_mm": list(paper)}


def main():
    OUT.mkdir(exist_ok=True)
    spec = {}
    for name, (paper, nx, ny, square, marker) in BOARDS.items():
        pdf, spec[name] = draw(name, paper, nx, ny, square, marker)
        print("wrote", pdf)
    (OUT / "charuco_boards.json").write_text(json.dumps(spec, indent=2))
    print("wrote", OUT / "charuco_boards.json")


if __name__ == "__main__":
    main()
