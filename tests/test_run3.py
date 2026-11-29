"""run3 is the frozen 29 Nov night pipeline: it must keep loading and pick the frozen depth-first detector."""
import numpy as np

from src.paving import depth_first3, run3


def test_run3_parses_and_defaults_to_depth_first_live():
    src = open(run3.__file__).read()
    assert "from .depth_first3 import DepthFirstDetector" in src
    assert "'depth-first' if live else 'geometry'" in src


def test_frozen_top_level_ignores_scattered_noise():
    rng = np.random.default_rng(0)
    xy = rng.uniform(0, 600, size=(20000, 2))
    z = np.zeros(len(xy))
    noise = rng.random(len(xy)) < 0.08          # scattered readings 65 mm too high, no connected patch
    z[noise] = 65.0
    P = np.c_[xy, z]
    top, _ = depth_first3.HeightMap(P, np.array([0.0, 0.0, 1.0])).top_level()
    assert abs(top) < 10
