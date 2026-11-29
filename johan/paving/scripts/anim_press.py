"""Animation of the placing logic for a lying stone, driven by the real code (place_teach.press_down) on a drawn arm.
Side view of one slot between two laid stones. Not robot footage."""
import sys
import cv2
import numpy as np
sys.path.insert(0, "/Users/Shared/ctrlteam/ctrl-team-ssh/src")
from paving import place_teach
from paving.robot.base import Pose, RobotError, RobotState

W, H, PX = 1280, 720, 1.9          # px per mm
X0, GROUND = 420, 600              # slot's left edge, bedding line (px)
STONE_L, STONE_H, SLOT = 195.0, 78.0, 197.0
SEAT_Z = STONE_H                   # tool height (= stone top) when seated
FPS, FAST = 30, 3.0                # animation runs 3x real time
frames = []
INK, GREY, EDGE = (51, 41, 31), (177, 165, 154), (109, 96, 82)
STONE, RED, GREEN, BLUE = (150, 190, 215), (60, 60, 220), (90, 150, 70), (200, 120, 40)


def X(mm): return int(X0 + mm * PX)
def Z(mm): return int(GROUND - mm * PX)


class Scene:
    def __init__(self, title, offset, bind_first=None):
        self.title, self.msg, self.msg_col = title, "", INK
        self.x, self.z = offset, SEAT_Z + 110.0          # x = sideways error of the stone in the slot (0 = centred)
        self.held, self.suction, self.running = True, True, True
        self.stone_x, self.stone_z = None, None           # where a released stone lies
        self.bind_first, self.flash = bind_first, 0

    # ---- the robot interface press_down uses
    def pose(self): return Pose(self.x, 0.0, self.z)
    def state(self): return RobotState(ctrl_state="motoron", op_mode="AUTO", rapid_running=self.running, extra={})
    def pp_to_routine(self, *a, **k): pass
    def start_program(self): self.running = True; self.say("program restarted (PP to PavingMain, start)")
    def vacuum(self, on):
        if self.held and not on:
            self.stone_x, self.stone_z, self.held = self.x, self.z, False
        self.suction = on

    def stop_height(self, x):
        """Lowest tool height the stone can reach at sideways error x: on a neighbour's top if it overlaps one."""
        left = 1.0 + x
        if left < -0.01 or left + STONE_L > SLOT + 0.01:
            return SEAT_Z + STONE_H                       # the stone's bottom sits on the neighbour's top
        if self.bind_first is not None:
            return SEAT_Z + self.bind_first               # the ribs bind once
        return SEAT_Z

    def move(self, target, speed=50.0, linear=True, timeout=60.0):
        if not self.running:
            raise RobotError("robot not ready")
        d = float(np.hypot(target.x - self.x, target.z - self.z))
        n = max(1, int(d / (speed * FAST / FPS)))
        x0, z0 = self.x, self.z
        for i in range(1, n + 1):
            x, z = x0 + (target.x - x0) * i / n, z0 + (target.z - z0) * i / n
            limit = self.stop_height(x) if self.held else SEAT_Z
            if z < limit - 0.01 and z < z0:               # contact on the way down: ABB stops the arm
                self.z = limit
                on_right, on_left = 1.0 + x + STONE_L > SLOT + 0.01, 1.0 + x < -0.01
                self.x = x + (-1.0 if on_right else 1.0 if on_left else 0.0)   # pushed away from the stone it sits on
                self.running, self.flash, self.bind_first = False, FPS, None
                self.draw(); raise RobotError("program stopped during command (collision)")
            self.x, self.z = x, z
            self.draw()

    def say(self, text, col=INK, hold=1.2):
        self.msg, self.msg_col = text.strip(), col
        for _ in range(int(FPS * hold)): self.draw()

    def draw(self):
        img = np.full((H, W, 3), 255, np.uint8)
        cv2.putText(img, self.title, (40, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.05, INK, 2, cv2.LINE_AA)
        cv2.putText(img, self.msg, (40, 108), cv2.FONT_HERSHEY_SIMPLEX, 0.8, self.msg_col, 2, cv2.LINE_AA)
        cv2.putText(img, "Simulation of the program logic (side view of one slot), not robot footage", (40, H - 22),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, EDGE, 1, cv2.LINE_AA)
        cv2.rectangle(img, (0, GROUND), (W, H - 50), (214, 226, 232), -1)                      # bedding
        cv2.line(img, (0, GROUND), (W, GROUND), EDGE, 2)
        for a, b in ((-95.0, 0.0), (SLOT, SLOT + 95.0)):                                         # laid neighbours
            cv2.rectangle(img, (X(a), Z(STONE_H)), (X(b), Z(0)), GREY, -1)
            cv2.rectangle(img, (X(a), Z(STONE_H)), (X(b), Z(0)), EDGE, 2)
        cv2.putText(img, "laid", (X(-78), Z(34)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(img, "laid", (X(SLOT + 17), Z(34)), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.line(img, (X(-150), Z(SEAT_Z)), (X(-100), Z(SEAT_Z)), GREEN, 2)                      # seat height mark
        cv2.putText(img, "seat height", (X(-150) - 118, Z(SEAT_Z) + 6), cv2.FONT_HERSHEY_SIMPLEX, 0.6, GREEN, 2, cv2.LINE_AA)
        sx, sz = (self.x, self.z) if self.held else (self.stone_x, self.stone_z)
        if sx is not None:                                                                       # the stone
            cv2.rectangle(img, (X(1 + sx), Z(sz)), (X(1 + sx + STONE_L), Z(sz - STONE_H)), STONE, -1)
            cv2.rectangle(img, (X(1 + sx), Z(sz)), (X(1 + sx + STONE_L), Z(sz - STONE_H)), EDGE, 2)
        gx = 1 + self.x + STONE_L / 2                                                            # gripper
        for c in (-67.0, 67.0):
            cv2.rectangle(img, (X(gx + c - 22), Z(self.z + 16)), (X(gx + c + 22), Z(self.z)), BLUE, -1)
            cv2.line(img, (X(gx + c), Z(self.z + 16)), (X(gx + c), Z(self.z + 44)), INK, 6)
        cv2.rectangle(img, (X(gx - 95), Z(self.z + 56)), (X(gx + 95), Z(self.z + 44)), INK, -1)
        cv2.line(img, (X(gx), Z(self.z + 56)), (X(gx), min(Z(self.z + 56), 150)), INK, 14)
        up = self.z - SEAT_Z
        if self.held and 0.5 < up < 100:                                                         # height above the seat
            cv2.arrowedLine(img, (X(SLOT + 120), Z(SEAT_Z)), (X(SLOT + 120), Z(self.z)), INK, 2, tipLength=0.08)
            cv2.putText(img, f"{up:.0f} mm above the seat", (X(SLOT + 130), Z(SEAT_Z + up / 2) + 6),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, INK, 2, cv2.LINE_AA)
        if self.flash > 0:
            self.flash -= 1
            cv2.rectangle(img, (3, 3), (W - 4, H - 4), RED, 8)
            cv2.putText(img, "ABB stops the arm", (W - 380, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.0, RED, 2, cv2.LINE_AA)
        frames.append(img)


def play(title, offset, bind_first=None):
    s = Scene(title, offset, bind_first)
    s.say("the stone hangs above its slot between two laid stones, suction on", hold=1.2)
    out = lambda text: s.say(text, RED if "stopped" in text else INK, hold=1.6)
    seat = Pose(offset, 0.0, SEAT_Z)          # the seat the robot aims at; offset = how far it is off the real gap
    place_teach.time.sleep = lambda t: [s.draw() for _ in range(int(FPS * min(t, 1.0) / 2))]
    try:
        res = place_teach.press_down(s, seat, out=out)                 # the real code
        s.say(f"seated after {res['presses']} press{'es' if res['presses'] > 1 else ''}: suction off, lift", GREEN)
        s.vacuum(False)
        s.move(Pose(s.x, 0.0, s.z + 60.0), speed=40)
        s.say("next stone", GREEN, hold=1.0)
    except RobotError as e:
        s.say(f"{e}", RED, hold=1.8)
        s.say("it does not go in: back to the pile with it, suction stays on", hold=1.4)
        s.running = True
        s.move(Pose(s.x, 0.0, s.z + 30.0), speed=10)
        s.move(Pose(s.x, 0.0, SEAT_Z + 150.0), speed=80)
        s.move(Pose(s.x - 330.0, 0.0, SEAT_Z + 150.0), speed=250)
        s.say("the stone is set down on the pile again, the robot takes the next slot", GREEN, hold=1.6)


play("1. Nothing in the way: straight down, release", 0.0)
play("2. The stone binds on the way down: press again", 0.0, bind_first=6.0)
play("3. Seat 8 mm off: still on the neighbour after three presses, put it back", 8.0)
path = sys.argv[1]
for codec in ("avc1", "mp4v"):
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*codec), FPS, (W, H))
    if vw.isOpened():
        for f in frames: vw.write(f)
        vw.release(); print("written", path, codec, f"{len(frames) / FPS:.0f} s"); break
for i, k in enumerate((int(len(frames) * 0.10), int(len(frames) * 0.47), int(len(frames) * 0.80), len(frames) - 20)):
    cv2.imwrite(f"{sys.argv[2]}/frame{i}.png", frames[k])
