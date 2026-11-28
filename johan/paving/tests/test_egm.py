"""EGM driver against the simulated controller. Run: python3 -s -m pytest tests/ or python3 -s tests/test_egm.py"""
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paving.robot.egm import EgmStreamer, decode_robot, decode_sensor, encode_robot, encode_sensor  # noqa: E402
from paving.robot.kinematics import GofaKinematics, box_check  # noqa: E402
from scripts.egm_sim import START, run  # noqa: E402

PORT = 6519


def test_codec_roundtrip():
    j = [1.5, -20.25, 33.0, 0.0, 59.1, -180.75]
    st = decode_robot(encode_robot(42, j, mci=3, motors=1, rapid=2, converged=True))
    assert st.seqno == 42 and st.joints == j and st.planned == j
    assert (st.motors, st.mci, st.rapid, st.converged) == ("on", "running", "running", True)
    assert decode_sensor(encode_sensor(7, j)) == (7, j)


def test_kinematics_matches_robot():
    # joints and tool position the real robot reported for "above_bed_low"
    p = GofaKinematics().tool_xyz_mm([-154.845596, 74.713814, -23.205540, 0.740116, 35.927288, -241.668243])
    assert abs(p[0] + 1266.35) < 0.1 and abs(p[1] + 594.59) < 0.1 and abs(p[2] - 58.96) < 0.1


def _session(enable_motion: bool, seconds: float, act):
    kin = GofaKinematics()
    s = EgmStreamer(port=PORT, bind="127.0.0.1", max_speed_deg_s=10.0, enable_motion=enable_motion,
                    joint_limits_deg=kin.limits_deg,
                    target_check=box_check(kin, {"x": (250, 850), "y": (-400, 400), "z": (100, 900)})).start()
    result = {}
    sim = threading.Thread(target=lambda: result.update(final=run(port=PORT, seconds=seconds)), daemon=True)
    sim.start()
    time.sleep(0.6)
    out = act(s)
    sim.join()
    snap = s.snapshot()
    s.close()
    return out, result["final"], snap


def test_dry_run_holds_still():
    out, final, snap = _session(False, 1.5, lambda s: s.set_target([10.3] + START[1:]))
    assert out == "motion disabled (dry run)"
    assert max(abs(a - b) for a, b in zip(final, START)) < 1e-6
    assert snap["packets"] > 200


def test_moves_at_limited_speed():
    target = [START[0] + 10.0] + START[1:]          # +10 deg on joint 1 at 10 deg/s = about 1 s

    def act(s):
        assert s.set_target(target) is None
        time.sleep(0.5)
        mid = s.snapshot()["joints"][0] - START[0]
        assert 2.0 < mid < 7.0, mid                  # half way after half the time: ramped, no jump
    _, final, snap = _session(True, 2.2, act)
    assert abs(final[0] - target[0]) < 0.05 and snap["target"] is None


def test_refuses_bad_targets():
    def act(s):
        return (s.set_target([400.0] + START[1:]),                       # joint limit
                s.set_target([-154.8, 74.7, -23.2, 0.7, 35.9, -241.7]),   # tool outside the box
                s.set_target([1, 2, 3]))
    (limit, box, count), final, _ = _session(True, 1.2, act)
    assert "outside" in limit and "tool" in box and count == "need 6 joint values"
    assert max(abs(a - b) for a, b in zip(final, START)) < 1e-6


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
