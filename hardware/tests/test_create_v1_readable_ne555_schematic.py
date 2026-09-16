"""Behavior tests for composing the V1 schematic with approved timers."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import subprocess
import tempfile
import unittest

from hardware.tests.check_v1_ne555_delta import (
    EXPECTED_TIMER_REFS,
    load_sexpr_snapshot,
)
from hardware.tests.check_v1_ne555_delta import load_xml_snapshot
from hardware.tools.create_visible_wire_schematic import POWER_NET_NAMES, _wire_segments
from hardware.tools.create_v1_readable_ne555_schematic import (
    assert_no_field_body_collisions,
    assert_no_power_label_collisions,
    assert_no_wire_body_collisions,
    build_text,
    compose_source,
    merge_expected_nets,
)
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


def explicit_no_connect_pins(text: str):
    document = parse_document(text)
    by_point = {point: pin for pin, point in pin_endpoints(document).items()}
    pins = set()
    for obj in document.objects:
        if obj.kind != "no_connect":
            continue
        at = child(parse_sexpr(obj.source), "at")
        point = (Decimal(str(at[1])), Decimal(str(at[2])))
        if point in by_point:
            pins.add(by_point[point])
    return frozenset(pins)


class V1ReadableNE555ComposerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v1_text = V1.read_text(encoding="utf-8")
        cls.donor_text = DONOR.read_text(encoding="utf-8")
        cls.timer_source = load_sexpr_snapshot(NETLIST)
        cls.tempdir = tempfile.TemporaryDirectory()
        baseline = Path(cls.tempdir.name) / "v1.xml"
        subprocess.run(
            [
                "kicad-cli",
                "sch",
                "export",
                "netlist",
                "--format",
                "kicadxml",
                "-o",
                str(baseline),
                str(V1),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        cls.v1_snapshot = load_xml_snapshot(baseline)

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def compose(self):
        return compose_source(self.v1_text, self.donor_text, self.timer_source)

    def build(self):
        if not hasattr(type(self), "_cached_build"):
            type(self)._cached_build = build_text(
                self.v1_text,
                self.donor_text,
                self.v1_snapshot,
                self.timer_source,
            )
        return type(self)._cached_build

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

    def test_merged_nets_replace_only_three_unconnected_gpio_nets(self):
        merged = merge_expected_nets(self.v1_snapshot, self.timer_source)
        self.assertEqual(
            merged["/GPIO14"],
            frozenset({("U1", "J1_20"), ("C_TRIGC_WD1", "1")}),
        )
        self.assertEqual(
            merged["Net-(R7-Pad2)"],
            frozenset(
                {("R7", "2"), ("X_Knoten1", "2"), ("C_SCANX1", "2")}
            ),
        )
        self.assertNotIn("unconnected-(U1-GPIO14-PadJ1_20)", merged)

    def test_build_routes_every_signal_without_symbol_body_crossings(self):
        rendered, report = self.build()
        self.assertEqual(report.unrouted_signal_nets, frozenset())
        assert_no_wire_body_collisions(rendered)
        assert_no_field_body_collisions(rendered)
        assert_no_power_label_collisions(rendered)

        components = placed_components(rendered)
        power_flags = [
            obj
            for obj in parse_document(rendered).objects
            if obj.kind == "symbol"
            and str(child(parse_sexpr(obj.source), "lib_id")[1]) == "power:PWR_FLAG"
        ]
        self.assertEqual(len(power_flags), 7)
        positions = {
            reference: tuple(child(node, "at")[1:3])
            for reference, node in components.items()
        }
        self.assertLess(float(positions["U1"][0]), float(positions["U_WD1"][0]))
        self.assertLess(float(positions["U_WD1"][0]), float(positions["J_SSR1"][0]))

    def test_build_unhides_every_required_reference_and_value(self):
        rendered, _ = self.build()
        for reference, node in placed_components(rendered).items():
            with self.subTest(reference=reference):
                for name in ("Reference", "Value"):
                    prop = next(
                        item
                        for item in node[1:]
                        if isinstance(item, list)
                        and item[:2] == ["property", name]
                    )
                    self.assertFalse(
                        any(
                            isinstance(item, list)
                            and item
                            and item[0] == "hide"
                            for item in prop
                        ),
                        f"{reference} {name} remains hidden",
                    )

    def test_build_preserves_only_source_explicit_no_connect_intent(self):
        rendered, _ = self.build()
        expected = explicit_no_connect_pins(self.v1_text) - {
            ("U1", "J1_20"),
            ("U1", "J2_10"),
            ("U1", "J2_9"),
        }
        self.assertEqual(explicit_no_connect_pins(rendered), expected)

    def test_power_annotations_render_once_as_visible_global_labels(self):
        rendered, report = self.build()
        document = parse_document(rendered)
        global_power_labels = []
        global_power_angles = set()
        local_power_labels = []
        detached_power_text = []
        for obj in document.objects:
            if obj.kind not in {"global_label", "label", "text"}:
                continue
            node = parse_sexpr(obj.source)
            if str(node[1]) not in POWER_NET_NAMES:
                continue
            if obj.kind == "text":
                detached_power_text.append(str(node[1]))
            elif obj.kind == "label":
                local_power_labels.append(obj)
            else:
                global_power_labels.append(obj)
                at = child(node, "at")
                global_power_angles.add(int(Decimal(str(at[3]))))
        self.assertEqual(detached_power_text, [])
        self.assertEqual(local_power_labels, [])
        self.assertEqual(len(global_power_labels), report.power_labels)
        self.assertLessEqual(global_power_angles, {0, 180})
        self.assertTrue(
            all("(hide yes)" not in obj.source for obj in global_power_labels)
        )
        connected_points = set(pin_endpoints(document).values())
        for obj in document.objects:
            if obj.kind != "wire":
                continue
            for segment in _wire_segments(obj.source):
                connected_points.update(segment)
        for obj in global_power_labels:
            at = child(parse_sexpr(obj.source), "at")
            point = (Decimal(str(at[1])), Decimal(str(at[2])))
            self.assertIn(point, connected_points)

    def test_full_build_is_byte_deterministic(self):
        first = build_text(
            self.v1_text,
            self.donor_text,
            self.v1_snapshot,
            self.timer_source,
        )
        second = build_text(
            self.v1_text,
            self.donor_text,
            self.v1_snapshot,
            self.timer_source,
        )
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()
