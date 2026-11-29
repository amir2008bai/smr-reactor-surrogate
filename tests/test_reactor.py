"""Validation suite for the SMR reactor model.

The point of these tests is not coverage. Each one is a statement about the
physics that must stay true for the model to be trustworthy at all:

* atoms are conserved,
* the kinetic solution converges to the thermodynamic equilibrium,
* the equilibrium solver reproduces published conversions,
* refinement of the numerics does not move the answer,
* hydrogen is produced and pressure falls monotonically.

Run with: python -m unittest discover -s tests -v
"""

from __future__ import annotations

import dataclasses
import unittest

import numpy as np

from smr import Feed, Geometry, Heating, load_case, simulate
from smr.config import Case, Numerics
from smr.equilibrium import equilibrium_conversion
from smr.kinetics import equilibrium_constants


class TestEquilibriumSolver(unittest.TestCase):
    """Thermodynamic ceiling against published values."""

    def test_atmospheric_conversion_matches_literature(self):
        # 800 C, 1 atm, S/C = 3: equilibrium methane conversion is ~99 %.
        x = equilibrium_conversion(1073.15, 1.013, 3.0)
        self.assertGreater(x, 0.97)
        self.assertLess(x, 1.0)

    def test_pressure_suppresses_conversion(self):
        low = equilibrium_conversion(1073.15, 1.013, 3.0)
        high = equilibrium_conversion(1073.15, 20.0, 3.0)
        self.assertGreater(low, high)
        self.assertAlmostEqual(high, 0.73, delta=0.06)

    def test_temperature_helps(self):
        cold = equilibrium_conversion(973.15, 20.0, 3.0)
        hot = equilibrium_conversion(1173.15, 20.0, 3.0)
        self.assertGreater(hot, cold)

    def test_steam_ratio_helps(self):
        lean = equilibrium_conversion(1073.15, 20.0, 2.0)
        rich = equilibrium_conversion(1073.15, 20.0, 4.0)
        self.assertGreater(rich, lean)

    def test_wgs_constant_ordering(self):
        _, K2, _ = equilibrium_constants(1073.15)
        self.assertGreater(K2, 1.0)  # water-gas shift favours products below ~1100 K


class TestReactorModel(unittest.TestCase):
    """Behaviour of the steady-state plug-flow solution."""

    @classmethod
    def setUpClass(cls):
        cls.case = load_case("cases/smr_1d.yaml")
        cls.result = simulate(cls.case)

    def test_run_succeeds(self):
        self.assertTrue(self.result.success, self.result.message)
        self.assertGreater(len(self.result.z), 10)

    def test_atoms_are_conserved(self):
        for atom, rel in self.result.element_balance.items():
            self.assertLess(rel, 1e-9, f"{atom} balance broken: {rel:.2e}")

    def test_methane_is_consumed(self):
        self.assertGreater(self.result.x_ch4, 0.5)
        self.assertLess(self.result.x_ch4, 0.999)
        self.assertTrue(np.all(np.diff(self.result.F[:, 0]) <= 1e-9))

    def test_hydrogen_is_produced(self):
        self.assertGreater(self.result.y_h2, 1.5)
        self.assertTrue(np.all(np.diff(self.result.F[:, 4]) >= -1e-9))

    def test_pressure_falls(self):
        self.assertTrue(np.all(np.diff(self.result.P) <= 0))
        self.assertGreater(self.result.dp_bar, 0.01)

    def test_temperature_within_wall_temperature(self):
        self.assertLessEqual(self.result.t_max, self.case.heating.t_wall + 1e-6)
        self.assertGreater(self.result.t_max, self.case.feed.t_in)

    def test_approach_to_equilibrium(self):
        # With this much catalyst the effluent must be close to equilibrium at
        # its own outlet temperature, otherwise the kinetics are suspect.
        x_eq = equilibrium_conversion(
            float(self.result.T[-1]), float(self.result.P[-1]), self.case.feed.steam_to_carbon
        )
        self.assertLess(abs(self.result.x_ch4 - x_eq), 0.12,
                        f"kinetic X={self.result.x_ch4:.3f} vs equilibrium {x_eq:.3f}")

    def test_numerical_convergence(self):
        refined = dataclasses.replace(
            self.case, numerics=Numerics(rtol=1e-10, atol=1e-14, method="BDF", n_sections=101)
        )
        other = simulate(refined)
        self.assertLess(abs(other.x_ch4 - self.result.x_ch4), 2e-4)
        self.assertLess(abs(float(other.T[-1]) - float(self.result.T[-1])), 0.5)

    def test_fingerprint_is_stable(self):
        again = load_case("cases/smr_1d.yaml")
        self.assertEqual(again.fingerprint(), self.case.fingerprint())

    def test_more_steam_gives_more_conversion(self):
        rich = dataclasses.replace(
            self.case,
            feed=dataclasses.replace(self.case.feed, steam_to_carbon=4.0),
        )
        self.assertGreater(simulate(rich).x_ch4, self.result.x_ch4 - 1e-3)


class TestModelSensitivity(unittest.TestCase):
    """The model must respond to inputs in the direction a chemical engineer expects."""

    @classmethod
    def setUpClass(cls):
        cls.case = load_case("cases/smr_1d.yaml")

    def _case(self, **feed_changes):
        return Case(
            name="unit",
            geometry=self.case.geometry,
            feed=dataclasses.replace(self.case.feed, **feed_changes),
            heating=self.case.heating,
            numerics=self.case.numerics,
        )

    def test_hotter_wall_gives_more_conversion(self):
        cold = self._case()
        hot = Case(
            name="unit",
            geometry=self.case.geometry,
            feed=self.case.feed,
            heating=Heating(mode="wall", t_wall=1250.0, h_wall=300.0),
            numerics=self.case.numerics,
        )
        self.assertGreater(simulate(hot).x_ch4, simulate(cold).x_ch4 - 1e-6)


if __name__ == "__main__":
    unittest.main(verbosity=2)
