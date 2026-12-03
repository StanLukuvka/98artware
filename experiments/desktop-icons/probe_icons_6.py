"""Throwaway probe 6: two provided images on screen at once, the production code path.

    uv run art98 vm start
    .venv/bin/python experiments/desktop-icons/probe_icons_6.py OUTDIR VARIANT

VARIANT is "same" (every provided image named ICON.ICO, as the code does now) or "unique"
(each image gets its own file name, the fix under test). Each run attaches, which reverts first.
Two solid icons, red and blue, are placed with guestfiles.ensure, make_icon_folder and place_item.
The centre pixel of each icon is read from a screenshot, so the answer is what the screen shows.
"""

import json
import os
import sys
import time
from pathlib import Path

from art98.container.service import attach
from art98.desktop import desktop_items, make_icon_folder, place_item
from art98.guest import guestfiles
from art98.guest.icons import ico_from_pixels
from art98.settings import load

RED = ico_from_pixels([(220, 10, 10, 255)] * 1024)
BLUE = ico_from_pixels([(10, 10, 220, 255)] * 1024)
PLACES = {"Red Icon": (300, 100), "Blue Icon": (420, 100)}


def pixel_at(session, path, points):
    session.vm.screenshot(path, format="ppm")
    data = path.read_bytes()
    head, rest = data.split(b"\n255\n", 1)
    width = int(head.split()[1])
    return [
        tuple(rest[(y * width + x) * 3 : (y * width + x) * 3 + 3]) for x, y in points
    ]


def wait_listed(guest, label):
    for _ in range(100):
        if label.casefold() in desktop_items(guest):
            return
        time.sleep(0.05)
    raise RuntimeError(f"{label} never listed")


def main():
    out = Path(sys.argv[1])
    variant = sys.argv[2]
    out.mkdir(parents=True, exist_ok=True)
    pressure = Path("/proc/pressure/cpu").read_text().splitlines()[0]
    results = {"variant": variant, "psi_start": pressure}
    settings = load(Path(os.environ["ART98_TEST_WORK"]))
    with attach(settings) as session:
        guest = session.bridge
        for label, ico, name in (
            ("Red Icon", RED, "ICON.ICO"),
            ("Blue Icon", BLUE, "ICON.ICO"),
        ):
            if variant == "unique":
                name = f"ICON{label.split()[0].upper()}.ICO"
            file = guestfiles.ensure(guest, ico, name)
            results[label + "/file"] = file
            make_icon_folder(guest, label, file, 0)
            wait_listed(guest, label)
            x, y = PLACES[label]
            place_item(guest, label, x, y)
        guest.sync()
        time.sleep(0.5)
        # Centre of each 32x32 icon: place + 16.
        points = [(x + 16, y + 16) for x, y in PLACES.values()]
        results["centre_pixels"] = pixel_at(session, out / f"{variant}.ppm", points)
        session.revert()
    results["psi_end"] = Path("/proc/pressure/cpu").read_text().splitlines()[0]
    print(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
