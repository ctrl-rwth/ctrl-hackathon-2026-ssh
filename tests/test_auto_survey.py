"""Automatic wrist view planning and the measured-bed/pile boundary."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from src.paving import pile_runtime, plan2, run2, stack
from src.paving.robot import Pose

from test_plan2 import scene


def test_two_oblique_views_aim_through_calibrated_camera():
    _, layout = scene()
    planner = plan2.Planner(layout, (0, 0), Pose(0, 0, 400), dict(stack.SITE), 3,
                            {k: [-1500, 1500] for k in 'xyz'})
    planner.frame = plan2.BedFrame(np.zeros(3), np.eye(3), 0)
    he = {'T_tool0_cam': {'R': np.eye(3), 't_m': [.045, -.08, .11]}}
    poses = run2.bed_survey_poses(planner, he, Pose(0, 0, 400, (0, 1, 0, 0)))
    axes = []
    for p in poses:
        rt = stack.quat_to_R(p.q)
        camera = [p.x, p.y, p.z] + rt @ (1000*np.asarray(he['T_tool0_cam']['t_m']))
        direction = rt[:, 2]
        hit = camera - direction * camera[2]/direction[2]
        assert hit == pytest.approx([100, 50, 0], abs=.001)
        axes.append(direction)
    assert axes[0] @ axes[1] < .85


def test_easy_slots_require_two_adjacent_observed_free_sides():
    coords = [(1, 1), (0, 1), (1, 0), (2, 1), (1, 2)]
    stones = [dict(cx0=x, cy0=y, wc=1, hc=1, laying_order=i, ellipse_status='lay')
              for i, (x, y) in enumerate(coords)]
    layout = {'by_order': dict(enumerate(stones))}
    evidence = {i: ('empty', -78) for i in range(5)}
    evidence[1] = ('filled', 0)
    options = [(stones[0], -78)]
    assert plan2.easy_slots(layout, evidence, options) == options
    evidence[3] = ('unknown', None)
    assert plan2.easy_slots(layout, evidence, options) == []


def test_auto_cli_captures_bed_pair_before_pile_and_aims_own_close(tmp_path, monkeypatch):
    scan, layout = scene()
    pile = SimpleNamespace(**vars(scan))
    pile.tbc = np.array([-350., 50., 600.])
    pile.B = np.tile([-350., 50., -145.], (200, 1))
    close = SimpleNamespace(**vars(pile))
    close.tbc = pile.tbc - [0, 0, 200]
    candidate = dict(id=6, x=-350., y=50., angle=0., long_y=True, search_z=-145.)
    class Detector:
        def propose(self, s, z):
            assert s is pile
            return [candidate]
        def match(self, far, near, candidates):
            assert far is pile and near is close and candidates == [candidate]
            return [dict(id=6, reason='ambiguous depth')]

    monkeypatch.setattr(pile_runtime, 'open_detector', lambda folder: Detector())
    monkeypatch.setattr(run2.plan, 'load_plan', lambda path: layout)
    monkeypatch.setattr(run2, 'connect', lambda sim: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(run2.run, 'workspace_box', lambda robot: {k: [-1500, 1500] for k in 'xyz'})
    monkeypatch.setattr(run2.run, 'run', lambda *a, **kw: pytest.fail('preview attempted pickup'))
    seen = []
    def acquire(view, planner, ctx, folder, index):
        seen.append(view)
        return {'bed': scan, 'pile': pile, 'close': close}[view[0]]
    monkeypatch.setattr(run2, 'acquire_live', acquire)
    poses = tmp_path/'poses.json'
    poses.write_text(json.dumps({k: {'x': 0, 'y': 0, 'z': 0, 'q': [1,0,0,0], 'conf': [0]*4}
                                 for k in ('row_pick', 'stack_view_high')}))
    assert run2.main(['--live', '--positions', str(poses), '--handeye', str(stack.first_file(stack.HANDEYE_CANDIDATES)),
                      '--marker-xy', '0', '0', '--joint-mm', '3',
                      '--max-views', '5', '--output', str(tmp_path)]) == 2
    assert seen == [('bed','current'), ('bed','survey-a'), ('bed','survey-b'),
                    ('pile','stack_view_high'), ('close','candidate')]
    report = json.loads(next(tmp_path.glob('live-*/report.json')).read_text())
    assert report['views'][-1]['rejections'] == ['pile #6: ambiguous depth']
    assert report['bed_model']['views'] == 3
    model = np.load(next(tmp_path.glob('live-*/bed-model.npz')))
    assert np.isnan(model['top_z_mm'][model['sample_count'] == 0]).all()
    assert model['sample_count'].sum() > 0
