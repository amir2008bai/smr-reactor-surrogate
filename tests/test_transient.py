"""Consistency between the two independent solvers.

The steady model integrates the balances along catalyst mass; the transient
model integrates a spatially discretised PDE in time. They share kinetics and
thermodynamics but nothing else, so their agreement at long time is the
strongest single check in this repository.

The comparison is made downstream of the reaction front (z >= 3 m) because the
first-order upwind scheme smears the inlet front over two or three cells. That
smearing is a property of the scheme, not of the chemistry, and is documented in
MODEL_CARD.md.
"""

from __future__ import annotations

import unittest

import numpy as np

from smr import load_case, simulate
from smr.transient import simulate_transient


class TestTransientAgainstSteady(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.case = load_case("cases/smr_1d.yaml")
        cls.steady = simulate(cls.case)
        # t_end is long enough for the outlet to reach thermal steady state
        # (measured: T converges to within 0.5 K of the steady solve by ~2500 s;
        # at 1200 s the bed is still heating and the outlet T is ~20 K short).
        cls.tr = simulate_transient(cls.case, t_end=3000.0, nz=21, n_save=4)

    def test_transient_succeeds(self):
        self.assertTrue(self.tr.success, self.tr.message)

    def test_outlet_kpis_agree(self):
        y_st = self.steady.mole_fractions()
        self.assertAlmostEqual(self.tr.Y[-1, -1, 0], y_st[-1, 0], delta=0.005)
        self.assertAlmostEqual(self.tr.Y[-1, -1, 4], y_st[-1, 4], delta=0.005)
        self.assertAlmostEqual(float(self.tr.T[-1, -1]), float(self.steady.T[-1]), delta=5.0)

    def test_downstream_profile_agrees(self):
        y_st = self.steady.mole_fractions()
        interp = np.stack(
            [np.interp(self.tr.z, self.steady.z, y_st[:, k]) for k in range(6)], axis=1
        )
        t_st = np.interp(self.tr.z, self.steady.z, self.steady.T)
        mask = self.tr.z >= 3.0
        self.assertLess(np.abs(self.tr.Y[-1][mask] - interp[mask]).max(), 0.03)
        self.assertLess(np.abs(self.tr.T[-1][mask] - t_st[mask]).max(), 40.0)

    def test_heating_is_monotone_in_time(self):
        t_out = self.tr.T[:, -1]
        self.assertTrue(np.all(np.diff(t_out) >= -1e-6))

    def test_transient_is_the_expensive_one(self):
        # The whole point of the reference is that it is slow enough for a
        # surrogate to pay off. Guard against someone "optimising" it away.
        self.assertGreater(self.tr.elapsed_s, 0.3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
