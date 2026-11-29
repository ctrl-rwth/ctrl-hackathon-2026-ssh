import json

import pytest

from nick.src.paving import run2, stack
from nick.src.paving.robot import Pose


def test_legacy_profile_recovers_only_the_measured_offset(tmp_path):
    profile = stack.site()
    offset = profile.pop("grip_z_offset_mm")
    path = tmp_path / "stack.json"
    path.write_text(json.dumps(dict(profile, layer_top_z=-164, pressed_z=-119, layer_pitch=78)))
    effective = stack.load_settings(path)
    assert effective == dict(profile, grip_z_offset_mm=offset)
    run2.validate_settings(effective)
    path.write_text(json.dumps(dict(effective, layer_top_z=-164, pressed_z=-119)))
    with pytest.raises(ValueError, match="ambiguous"):
        stack.load_settings(path)


@pytest.mark.parametrize(("tops", "levels", "gaps"), [
    ([-161, -160, -159], [-160], []),
    ([-247, -245, -163, -161, -72], [-246, -162, -72], [84, 90]),
    ([-245, -80], [-245, -80], [165]),
])
def test_pick_uses_exact_top_across_different_visible_gaps(tops, levels, gaps):
    measured = stack.visible_levels(tops)
    assert measured == levels
    for z in tops:
        evidence = stack.level_evidence(z, measured)
        assert evidence["visible_gaps_mm"] == gaps
        st = stack.Stone(0, 0, 0, True, z, evidence["visible_level"], z, 1, yaw=0)
        assert stack.pick_pose(st, Pose(0, 0, 0), stack.site()).z == z + 45
