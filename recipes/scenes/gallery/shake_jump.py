"""Shake and jump: a hop, seeded random jumps and a shake, each one a real window move."""

import random

from art98.anim import *


class ShakeJump(Scene):
    def construct(self):
        pad = Notepad(at=(160, 140), size=(320, 220))
        self.add(pad)
        pad.set_text("Hop, jump, shake.")
        self.pause(0.4)
        self.play(Hop(pad))
        rng = random.Random(11)
        left, top, right, bottom = self.work_area
        for _ in range(5):
            x = rng.randint(left, right - 320)
            y = rng.randint(top, bottom - 220)
            self.play(Teleport(pad, (x, y), aligned_edge=UL))
            self.pause(rng.uniform(0.3, 0.7))
        self.play(Shake(pad, amplitude=4, duration=0.8, seed=5))
        self.pause(0.6)
