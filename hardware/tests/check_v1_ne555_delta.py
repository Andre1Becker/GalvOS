#!/usr/bin/env python3
"""Verify that a candidate is V1 plus the approved NE555 subgraphs only."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hardware.tools.kicad_schematic_geometry import parse_sexpr


PinRef = tuple[str, str]

EXPECTED_TIMER_REFS = frozenset(
    {
        "C_SCANCONT1",
        "C_SCANT1",
        "C_SCANX1",
        "C_SCANY1",
        "C_TRIGC_WD1",
        "C_WD1",
        "C_WDCONT1",
        "D_TRIGCL_SCAN1",
        "D_TRIGCL_WD1",
        "J_SSR1",
        "R_SCANT1",
        "R_SSRCTRL1",
        "R_TRIGPU_SCAN1",
        "R_TRIGPU_WD1",
        "R_WD1",
        "U_SCAN1",
        "U_WD1",
    }
)

ALLOWED_V1_PIN_ADDITIONS = frozenset(
    {("U1", "J1_20"), ("U1", "J2_10"), ("U1", "J2_9")}
)
ANALOG_NET_MAP = {
    "Net-(C_SCANX1-Pad2)": "Net-(R7-Pad2)",
    "Net-(C_SCANY1-Pad2)": "Net-(R14-Pad2)",
}
TIMER_ANCHOR_PINS = ALLOWED_V1_PIN_ADDITIONS | frozenset(
    {("R7", "2"), ("R14", "2")}
)


@dataclass(frozen=True)
class Component:
    value: str
    footprint: str
    lib_id: str = ""


@dataclass
class CircuitSnapshot:
    components: dict[str, Component]
    nets: dict[str, frozenset[PinRef]]

    def pin_nets(self) -> dict[PinRef, str]:
        result: dict[PinRef, str] = {}
        for name, pins in self.nets.items():
            for pin in pins:
                if pin in result:
                    raise ValueError(f"pin {pin} appears in multiple nets")
                result[pin] = name
        return result


@dataclass(frozen=True)
class DeltaReport:
    original_components: int
    timer_refs: frozenset[str]
    candidate_components: int
    candidate_nets: int


def _children(node, kind: str):
    return [
        child
        for child in node[1:]
        if isinstance(child, list) and child and child[0] == kind
    ]


def _child(node, kind: str):
    matches = _children(node, kind)
    return matches[0] if matches else None


def _atom(node, kind: str) -> str:
    value = _child(node, kind)
    return str(value[1]) if value is not None and len(value) > 1 else ""


def load_xml_snapshot(path: Path) -> CircuitSnapshot:
    root = ET.parse(path).getroot()
    components: dict[str, Component] = {}
    for node in root.findall("./components/comp"):
        reference = node.attrib["ref"]
        components[reference] = Component(
            node.findtext("value", default=""),
            node.findtext("footprint", default=""),
            (
                f"{node.find('libsource').attrib.get('lib', '')}:"
                f"{node.find('libsource').attrib.get('part', '')}"
                if node.find("libsource") is not None
                else ""
            ),
        )
    nets = {
        net.attrib["name"]: frozenset(
            (node.attrib["ref"], node.attrib["pin"]) for node in net.findall("node")
        )
        for net in root.findall("./nets/net")
    }
    return CircuitSnapshot(components, nets)


def load_sexpr_snapshot(path: Path) -> CircuitSnapshot:
    root = parse_sexpr(path.read_text(encoding="utf-8"))
    components_node = _child(root, "components")
    nets_node = _child(root, "nets")
    if components_node is None or nets_node is None:
        raise ValueError("legacy netlist is missing components or nets")
    components = {}
    for node in _children(components_node, "comp"):
        libsource = _child(node, "libsource")
        lib_id = (
            f"{_atom(libsource, 'lib')}:{_atom(libsource, 'part')}"
            if libsource is not None
            else ""
        )
        components[_atom(node, "ref")] = Component(
            _atom(node, "value"), _atom(node, "footprint"), lib_id
        )
    nets = {
        _atom(net, "name"): frozenset(
            (_atom(node, "ref"), _atom(node, "pin"))
            for node in _children(net, "node")
        )
        for net in _children(nets_node, "net")
    }
    return CircuitSnapshot(components, nets)


def _original_groups(snapshot: CircuitSnapshot, original_refs: frozenset[str]):
    return {
        pin: frozenset(member for member in pins if member[0] in original_refs)
        for pins in snapshot.nets.values()
        for pin in pins
        if pin[0] in original_refs
    }


def _expected_net_memberships(
    v1: CircuitSnapshot,
    timer_source: CircuitSnapshot,
    expected_timer_refs: frozenset[str],
) -> frozenset[frozenset[PinRef]]:
    gpio_unconnected = {
        name
        for name, pins in v1.nets.items()
        if pins & ALLOWED_V1_PIN_ADDITIONS
    }
    merged = {
        name: set(pins)
        for name, pins in v1.nets.items()
        if name not in gpio_unconnected
    }
    original_pins = {pin for pins in v1.nets.values() for pin in pins}
    for source_name, source_pins in timer_source.nets.items():
        timer_pins = {
            pin for pin in source_pins if pin[0] in expected_timer_refs
        }
        if not timer_pins:
            continue
        target_name = ANALOG_NET_MAP.get(source_name, source_name)
        target = merged.setdefault(target_name, set())
        target.update(timer_pins)
        target.update(
            pin
            for pin in source_pins
            if pin in original_pins and pin in TIMER_ANCHOR_PINS
        )
    return frozenset(frozenset(pins) for pins in merged.values())


def check_delta(
    v1: CircuitSnapshot,
    candidate: CircuitSnapshot,
    timer_source: CircuitSnapshot,
    expected_timer_refs: frozenset[str] = EXPECTED_TIMER_REFS,
) -> DeltaReport:
    original_refs = frozenset(v1.components)
    missing_original = original_refs - candidate.components.keys()
    changed_components = {
        ref
        for ref in original_refs & candidate.components.keys()
        if v1.components[ref] != candidate.components[ref]
    }
    if missing_original or changed_components:
        details = sorted(missing_original | changed_components)
        raise ValueError(f"original V1 component identity changed: {details}")

    added_refs = frozenset(candidate.components) - original_refs
    if added_refs != expected_timer_refs:
        raise ValueError(
            "timer component set differs: "
            f"expected {sorted(expected_timer_refs)}, got {sorted(added_refs)}"
        )

    for ref in expected_timer_refs:
        if ref not in timer_source.components:
            raise ValueError(f"timer source missing component {ref}")
        if candidate.components[ref] != timer_source.components[ref]:
            raise ValueError(f"timer component identity changed: {ref}")

    before_groups = _original_groups(v1, original_refs)
    after_groups = _original_groups(candidate, original_refs)
    for pin, before in before_groups.items():
        if pin in ALLOWED_V1_PIN_ADDITIONS:
            continue
        if after_groups.get(pin) != before:
            raise ValueError(f"original V1 pin membership changed at {pin}")

    expected_memberships = _expected_net_memberships(
        v1, timer_source, expected_timer_refs
    )
    candidate_memberships = frozenset(candidate.nets.values())
    if candidate_memberships != expected_memberships:
        missing = sorted(expected_memberships - candidate_memberships)
        extra = sorted(candidate_memberships - expected_memberships)
        raise ValueError(
            "candidate exact net memberships differ: "
            f"missing {missing}, extra {extra}"
        )

    return DeltaReport(
        len(original_refs),
        expected_timer_refs,
        len(candidate.components),
        len(candidate.nets),
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("v1_xml", type=Path)
    parser.add_argument("candidate_xml", type=Path)
    parser.add_argument("timer_netlist", type=Path)
    args = parser.parse_args(argv[1:])
    try:
        report = check_delta(
            load_xml_snapshot(args.v1_xml),
            load_xml_snapshot(args.candidate_xml),
            load_sexpr_snapshot(args.timer_netlist),
        )
    except (ET.ParseError, OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(
        "PASS: V1 preserved with exact NE555 delta; "
        f"{report.original_components} original + {len(report.timer_refs)} timer components, "
        f"{report.candidate_nets} nets"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
