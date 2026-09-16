"""Behavior tests for the V1 plus NE555 electrical-delta gate."""

from __future__ import annotations

import unittest

from hardware.tests.check_v1_ne555_delta import (
    CircuitSnapshot,
    Component,
    check_delta,
)


def snapshot(*, changed_original: bool = False, missing_timer: bool = False):
    original_pin = ("U1", "1")
    components = {
        "U1": Component("MCU", "Package:MCU"),
        "R1": Component("10k", "Resistor:R"),
        "U_TIMER": Component("NE555D", "Package:SOIC-8"),
        "C_TIMER": Component("10nF", "Capacitor:C"),
    }
    if missing_timer:
        del components["C_TIMER"]
    nets = {
        "/SIGNAL": frozenset(
            {("R1", "1")} if changed_original else {original_pin, ("R1", "1")}
        ),
        "/TIMER": frozenset({("U_TIMER", "2"), ("C_TIMER", "1")}),
        "GND": frozenset({("U_TIMER", "1"), ("C_TIMER", "2")}),
    }
    if changed_original:
        nets["/WRONG"] = frozenset({original_pin})
    if missing_timer:
        nets["/TIMER"] = frozenset({("U_TIMER", "2")})
        nets["GND"] = frozenset({("U_TIMER", "1")})
    return CircuitSnapshot(components, nets)


class V1NE555DeltaTests(unittest.TestCase):
    TIMER_REFS = frozenset({"U_TIMER", "C_TIMER"})

    def v1(self):
        return CircuitSnapshot(
            {
                "U1": Component("MCU", "Package:MCU"),
                "R1": Component("10k", "Resistor:R"),
            },
            {"/SIGNAL": frozenset({("U1", "1"), ("R1", "1")})},
        )

    def timer_source(self):
        return CircuitSnapshot(
            {
                "U_TIMER": Component("NE555D", "Package:SOIC-8"),
                "C_TIMER": Component("10nF", "Capacitor:C"),
            },
            {
                "/TIMER": frozenset({("U_TIMER", "2"), ("C_TIMER", "1")}),
                "GND": frozenset({("U_TIMER", "1"), ("C_TIMER", "2")}),
            },
        )

    def test_accepts_original_v1_plus_exact_timer_subgraph(self):
        report = check_delta(
            self.v1(), snapshot(), self.timer_source(), self.TIMER_REFS
        )
        self.assertEqual(report.original_components, 2)
        self.assertEqual(report.timer_refs, self.TIMER_REFS)

    def test_rejects_changed_original_pin_membership(self):
        with self.assertRaisesRegex(ValueError, "original V1 pin membership"):
            check_delta(
                self.v1(),
                snapshot(changed_original=True),
                self.timer_source(),
                self.TIMER_REFS,
            )

    def test_rejects_missing_timer_component(self):
        with self.assertRaisesRegex(ValueError, "timer component set"):
            check_delta(
                self.v1(),
                snapshot(missing_timer=True),
                self.timer_source(),
                self.TIMER_REFS,
            )

    def test_rejects_changed_timer_library_identity(self):
        candidate = snapshot()
        candidate.components["U_TIMER"] = Component(
            "NE555D", "Package:SOIC-8", "Timer:TLC555"
        )
        timer_source = self.timer_source()
        timer_source.components["U_TIMER"] = Component(
            "NE555D", "Package:SOIC-8", "Timer:NE555D"
        )
        with self.assertRaisesRegex(ValueError, "timer component identity"):
            check_delta(self.v1(), candidate, timer_source, self.TIMER_REFS)

    def test_rejects_changed_timer_pin_membership(self):
        candidate = snapshot()
        candidate.nets["/TIMER"] = frozenset(
            {("U_TIMER", "3"), ("C_TIMER", "1")}
        )
        with self.assertRaisesRegex(ValueError, "exact net memberships"):
            check_delta(self.v1(), candidate, self.timer_source(), self.TIMER_REFS)


class V1NE555AnchorDeltaTests(unittest.TestCase):
    TIMER_REFS = frozenset({"U_TIMER", "C_TIMER"})

    def snapshots(self):
        components = {
            "U1": Component("MCU", "Package:MCU"),
            "R7": Component("10k", "Resistor:R"),
            "X_Knoten1": Component("0", "Connector:TestPoint"),
        }
        timer_components = {
            "U_TIMER": Component("NE555D", "Package:SOIC-8"),
            "C_TIMER": Component("10nF", "Capacitor:C"),
        }
        v1 = CircuitSnapshot(
            components,
            {
                "unconnected-(U1-GPIO14-PadJ1_20)": frozenset(
                    {("U1", "J1_20")}
                ),
                "unconnected-(U1-GPIO38-PadJ2_10)": frozenset(
                    {("U1", "J2_10")}
                ),
                "unconnected-(U1-GPIO39-PadJ2_9)": frozenset(
                    {("U1", "J2_9")}
                ),
                "Net-(R7-Pad2)": frozenset(
                    {("R7", "2"), ("X_Knoten1", "2")}
                ),
            },
        )
        timer = CircuitSnapshot(
            timer_components,
            {
                "/GPIO14": frozenset(
                    {("U1", "J1_20"), ("C_TIMER", "1")}
                ),
                "/GPIO38": frozenset(
                    {("U1", "J2_10"), ("U_TIMER", "4")}
                ),
                "/GPIO39": frozenset(
                    {("U1", "J2_9"), ("U_TIMER", "3")}
                ),
                "Net-(C_SCANX1-Pad2)": frozenset(
                    {("R7", "2"), ("X_Knoten1", "2"), ("C_TIMER", "2")}
                ),
            },
        )
        candidate = CircuitSnapshot(
            components | timer_components,
            {
                "/GPIO14": timer.nets["/GPIO14"],
                "/GPIO38": timer.nets["/GPIO38"],
                "/GPIO39": timer.nets["/GPIO39"],
                "Net-(R7-Pad2)": timer.nets["Net-(C_SCANX1-Pad2)"],
            },
        )
        return v1, timer, candidate

    def test_rejects_each_missing_gpio_anchor(self):
        v1, timer, candidate = self.snapshots()
        for net_name, anchor in {
            "/GPIO14": ("U1", "J1_20"),
            "/GPIO38": ("U1", "J2_10"),
            "/GPIO39": ("U1", "J2_9"),
        }.items():
            with self.subTest(net=net_name):
                nets = dict(candidate.nets)
                nets[net_name] = frozenset(nets[net_name] - {anchor})
                with self.assertRaisesRegex(ValueError, "exact net memberships"):
                    check_delta(
                        v1,
                        CircuitSnapshot(candidate.components, nets),
                        timer,
                        self.TIMER_REFS,
                    )

    def test_rejects_disconnected_scan_anchor_member(self):
        v1, timer, candidate = self.snapshots()
        nets = dict(candidate.nets)
        nets["Net-(R7-Pad2)"] = frozenset(
            {("R7", "2"), ("X_Knoten1", "2")}
        )
        nets["Net-(C_SCANX1-Pad2)"] = frozenset({("C_TIMER", "2")})
        with self.assertRaisesRegex(ValueError, "exact net memberships"):
            check_delta(
                v1,
                CircuitSnapshot(candidate.components, nets),
                timer,
                self.TIMER_REFS,
            )

    def test_rejects_extra_timer_pin_membership(self):
        v1, timer, candidate = self.snapshots()
        nets = dict(candidate.nets)
        nets["/GPIO14"] = frozenset(
            {*nets["/GPIO14"], ("U_TIMER", "99")}
        )
        with self.assertRaisesRegex(ValueError, "exact net memberships"):
            check_delta(
                v1,
                CircuitSnapshot(candidate.components, nets),
                timer,
                self.TIMER_REFS,
            )


if __name__ == "__main__":
    unittest.main()
