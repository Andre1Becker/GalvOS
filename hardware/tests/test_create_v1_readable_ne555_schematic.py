"""Behavior tests for composing the V1 schematic with approved timers."""

from __future__ import annotations

from pathlib import Path
import unittest

from hardware.tests.check_v1_ne555_delta import (
    EXPECTED_TIMER_REFS,
    load_sexpr_snapshot,
)
from hardware.tools.create_v1_readable_ne555_schematic import compose_source
from hardware.tools.kicad_schematic_geometry import (
    parse_document,
    parse_sexpr,
    pin_endpoints,
)


ROOT = Path(__file__).resolve().parents[2]
V1 = ROOT / "hardware/schematics/Laser Controller_v1_no_buck_converter.kicad_sch"
DONOR = ROOT / "hardware/schematics/Laser Controllerv2_only_for_pcb_test.kicad_sch"
NETLIST = ROOT / "hardware/schematics/KiCad NetList - Laser Controller.net"


def child(node, kind: str):
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == kind:
            return item
    return None


def property_value(node, name: str):
    for item in node[1:]:
        if (
            isinstance(item, list)
            and len(item) > 2
            and item[0] == "property"
            and item[1] == name
        ):
            return str(item[2])
    return None


def placed_components(text: str):
    result = {}
    for obj in parse_document(text).objects:
        if obj.kind != "symbol":
            continue
        node = parse_sexpr(obj.source)
        reference = property_value(node, "Reference")
        if reference and not reference.startswith("#"):
            result[reference] = node
    return result


class V1ReadableNE555ComposerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1_text = V1.read_text(encoding="utf-8")
        cls.donor_text = DONOR.read_text(encoding="utf-8")
        cls.timer_source = load_sexpr_snapshot(NETLIST)

    def compose(self):
        return compose_source(self.v1_text, self.donor_text, self.timer_source)

    def test_imports_only_approved_timer_symbols(self):
        original = set(placed_components(self.v1_text))
        rendered = set(placed_components(self.compose()))
        self.assertEqual(rendered, original | EXPECTED_TIMER_REFS)

    def test_imported_component_identity_matches_netlist(self):
        rendered = placed_components(self.compose())
        for reference in EXPECTED_TIMER_REFS:
            with self.subTest(reference=reference):
                node = rendered[reference]
                expected = self.timer_source.components[reference]
                self.assertEqual(property_value(node, "Value"), expected.value)
                self.assertEqual(property_value(node, "Footprint"), expected.footprint)
                self.assertEqual(str(child(node, "lib_id")[1]), expected.lib_id)

    def test_removes_no_connects_from_timer_gpio_pins(self):
        rendered = self.compose()
        document = parse_document(rendered)
        endpoints = pin_endpoints(document)
        gpio_points = {
            endpoints[("U1", "J1_20")],
            endpoints[("U1", "J2_10")],
            endpoints[("U1", "J2_9")],
        }
        no_connects = set()
        for obj in document.objects:
            if obj.kind != "no_connect":
                continue
            at = child(parse_sexpr(obj.source), "at")
            no_connects.add((str(at[1]), str(at[2])))
        self.assertTrue(
            gpio_points.isdisjoint(
                {(type(next(iter(gpio_points))[0])(x), type(next(iter(gpio_points))[1])(y)) for x, y in no_connects}
            )
        )

    def test_removes_obscuring_source_images(self):
        rendered = parse_document(self.compose())
        self.assertNotIn("image", {obj.kind for obj in rendered.objects})

    def test_composition_is_byte_deterministic(self):
        self.assertEqual(self.compose(), self.compose())


if __name__ == "__main__":
    unittest.main()
