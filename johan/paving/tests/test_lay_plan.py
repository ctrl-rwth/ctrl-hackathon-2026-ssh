"""scripts/lay_plan.py: plan millimetres -> robot targets, and a run on the fake robot.

Run: .venv/bin/python -m pytest tests/test_lay_plan.py -q
"""
import json
import math
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import lay_plan  # noqa: E402
import lay_row  # noqa: E402
from paving.robot import fake  # noqa: E402
from paving.robot.base import Pose  # noqa: E402

Q = (0.0, 0.7071068, 0.7071068, 0.0)
CONF = (-1, 0, -2, 0)
PICK = Pose(-741.7, -335.0, -124.0, Q, (-2, 0, -3, 0))


def stone(order, x, y, angle=0, kind="rectangular", status="lay"):
    return {"type": kind, "zone": "border", "x_mm": x, "y_mm": y, "length_mm": 195, "width_mm": 95,
            "height_mm": 78 if kind == "rectangular" else 81, "angle_deg": angle, "laying_order": order,
            "ellipse_status": status}


PLAN = {"parameters": {"real_interior_size_mm": 2435.0}, "stones": [
    stone(1, 97.5, 47.5), stone(2, 297.5, 47.5), stone(3, 497.5, 47.5), stone(4, 1297.5, 47.5),
    stone(5, 47.5, 197.5, angle=90), stone(6, 1200, 1200, status="cut"), stone(7, 2347.5, 47.5, kind="square")]}
PLAN["by_order"] = {s["laying_order"]: s for s in PLAN["stones"]}


def base_of(x, y, x0=100.0, y0=-700.0, yaw=30.0):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return x0 + c * x - s * y, y0 + s * x + c * y


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: None)
    monkeypatch.setattr(fake, "LIMITS", dict(lay_row.LAST_REAL_BOX))


def two_point_bed():
    a, b = PLAN["by_order"][1], PLAN["by_order"][4]
    pa, pb = Pose(*base_of(a["x_mm"], a["y_mm"]), -277.0, Q, CONF), Pose(*base_of(b["x_mm"], b["y_mm"]), -275.0, Q, CONF)
    return lay_plan.calibrate(a, pa, b, pb)


def test_two_point_calibration_recovers_the_bed_frame():
    bed = two_point_bed()
    assert bed["x0"] == pytest.approx(100.0, abs=1e-6) and bed["y0"] == pytest.approx(-700.0, abs=1e-6)
    assert bed["yaw_deg"] == pytest.approx(30.0, abs=1e-6)
    assert bed["seat_z"] == pytest.approx(-276.0)
    assert bed["check"] == {"distance_error_mm": 0.0, "seat_z_difference_mm": 2.0}


def test_place_pose_of_another_stone():
    bed = two_point_bed()
    p = lay_plan.place_pose(bed, PLAN["by_order"][3])
    assert (p.x, p.y) == pytest.approx(base_of(497.5, 47.5))
    assert p.z == pytest.approx(-276.0) and p.q == pytest.approx(Q) and p.conf == CONF


def test_turned_stone_turns_the_tool_about_the_vertical():
    bed = two_point_bed()
    p = lay_plan.place_pose(bed, PLAN["by_order"][5])
    assert p.q == pytest.approx(lay_plan.rot_z(Q, 90))
    # a quarter turn about z keeps the tool axis: Q is a half-turn about (0, 1, 1)/sqrt2, the result about (-1, 1, 0)... check norm
    assert sum(v * v for v in p.q) == pytest.approx(1.0)
    assert lay_plan.rot_z(lay_plan.rot_z(Q, 90), -90) == pytest.approx(Q)


def test_one_point_calibration_with_direction():
    a = PLAN["by_order"][1]
    pa = Pose(*base_of(a["x_mm"], a["y_mm"], yaw=90.0), -277.0, Q, CONF)
    bed = lay_plan.calibrate(a, pa, plan_x_xy=(0.0, 1.0))
    p = lay_plan.place_pose(bed, PLAN["by_order"][2])
    assert (p.x, p.y) == pytest.approx(base_of(297.5, 47.5, yaw=90.0))


def test_mirrored_plan():
    a, b = PLAN["by_order"][1], PLAN["by_order"][5]
    pa = Pose(*base_of(a["x_mm"], -a["y_mm"]), -277.0, Q, CONF)
    bed = lay_plan.calibrate(a, pa, plan_x_xy=(math.cos(math.radians(30)), math.sin(math.radians(30))), handed=-1)
    p = lay_plan.place_pose(bed, b)
    assert (p.x, p.y) == pytest.approx(base_of(b["x_mm"], -b["y_mm"]))
    assert p.q == pytest.approx(lay_plan.rot_z(Q, -90))


def test_select_leaves_out_cut_square_and_unknown():
    stones, notes = lay_plan.select(PLAN, lay_plan.parse_orders("1-3,6,7,99"))
    assert [s["laying_order"] for s in stones] == [1, 2, 3]
    assert len(notes) == 3 and "cut" in notes[0] and "square" in notes[1] and "not in the plan" in notes[2]


def test_calibration_refuses_close_or_differently_turned_stones():
    with pytest.raises(SystemExit):
        lay_plan.calibrate(PLAN["by_order"][1], Pose(0, 0, 0, Q, CONF), PLAN["by_order"][2], Pose(200, 0, 0, Q, CONF))
    with pytest.raises(SystemExit):
        lay_plan.calibrate(PLAN["by_order"][1], Pose(0, 0, 0, Q, CONF), PLAN["by_order"][5], Pose(0, 900, 0, Q, CONF))


def test_warns_when_the_plan_is_larger_than_the_bed():
    big = {"parameters": {"real_interior_size_mm": 2495.0}}
    assert any("2495" in w for w in lay_plan.warnings(big, None))
    assert lay_plan.warnings(PLAN, two_point_bed()) == []


def test_lays_plan_stones_on_the_fake_robot(tmp_path):
    bed = lay_plan.calibrate(PLAN["by_order"][1], Pose(100.0, -600.0, -277.0, Q, CONF), plan_x_xy=(1.0, 0.0))
    stones, _ = lay_plan.select(PLAN, [2, 3])
    targets = lay_plan.build(stones, bed, PICK, pick_dir=(0.0, -1.0))
    assert [t["stone"] for t in targets] == [2, 3]
    assert targets[1]["pick"].y == pytest.approx(PICK.y - 198.0)
    assert lay_row.check_plan(targets, lay_row.LAST_REAL_BOX, lay_row.Recipe()) == []
    robot = fake.FakeRobot(start=Pose(0.0, -400.0, 100.0, Q, CONF), verbose=False)
    log = lay_row.run(robot, targets, log_path=tmp_path / "log.json", out=lambda *a: None)
    assert log["result"] == "done" and log["placed"] == 2
    offs = [i for i, e in enumerate(robot.log) if e == ("vacuum", False)]
    # every release happens at a seat height: the last move before it ends at the place pose
    releases = [robot.log[i - 1][1] for i in offs if i and robot.log[i - 1][0] == "move"]
    seats = [(round(t["place"].x, 1), round(t["place"].y, 1), round(t["place"].z, 1)) for t in targets]
    assert all(s in [(round(p.x, 1), round(p.y, 1), round(p.z, 1)) for p in releases] for s in seats)


def test_command_line_calibrate_list_and_dry_run(tmp_path, capsys):
    plan_file, bed_file, pos_file = tmp_path / "plan.json", tmp_path / "bed.json", tmp_path / "positions.json"
    plan_file.write_text(json.dumps({k: v for k, v in PLAN.items() if k != "by_order"}))
    pd = lambda p: {"x": p.x, "y": p.y, "z": p.z, "q": list(p.q), "conf": list(p.conf)}  # noqa: E731
    pos_file.write_text(json.dumps({"ref_a": pd(Pose(100.0, -600.0, -277.0, Q, CONF)),
                                    "ref_b": pd(Pose(1300.0, -600.0, -277.0, Q, CONF)), "row_pick": pd(PICK)}))
    common = ["--plan", str(plan_file), "--bed", str(bed_file), "--positions", str(pos_file)]
    assert lay_plan.main(common + ["calibrate", "ref_a", "1", "ref_b", "4"]) == 0
    assert json.loads(bed_file.read_text())["yaw_deg"] == pytest.approx(0.0, abs=1e-6)
    assert lay_plan.main(common + ["list", "--orders", "1-7"]) == 0
    out = capsys.readouterr().out
    assert "left out" in out and " 497.5" in out
    assert lay_plan.main(common + ["lay", "row_pick", "--orders", "2-3", "--pick-dir-xy", "0", "-1", "--dry-run"]) == 0
