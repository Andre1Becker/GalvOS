#!/usr/bin/env python3
"""Create a deterministic readable V1 schematic with approved NE555 blocks."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import argparse
import re
import sys
import uuid

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from hardware.tests.check_v1_ne555_delta import (
    CircuitSnapshot,
    EXPECTED_TIMER_REFS,
    load_sexpr_snapshot,
    load_xml_snapshot,
)
from hardware.tools.kicad_schematic_geometry import (
    Document,
    graph_for,
    parse_document,
    parse_sexpr,
    pin_endpoints,
    segment_intersects_box,
    text_field_box,
)
from hardware.tools.create_visible_wire_schematic import (
    GRID,
    POWER_NET_NAMES,
    RouteResult,
    _hidden_label_source,
    _field_records,
    _junction_source,
    _junctions_for_segments,
    _merge_collinear_segments,
    _point_on_segment,
    _split_segments_at_points,
    _wire_segments,
    _wire_source,
    route_tree,
    segments_conflict,
    translate_object,
)


OUTPUT_PROJECT = "Laser Controller_v1_readable_ne555"
NUMBER = r"[-+]?\d+(?:\.\d+)?"
UUID_NAMESPACE = uuid.UUID("e81d16a6-a8cb-52cc-9378-259380c32d3c")
GPIO_TIMER_PINS = frozenset(
    {("U1", "J1_20"), ("U1", "J2_10"), ("U1", "J2_9")}
)

PLACEMENTS = {
    # Power and rail entry.
    "J2": ("50.80", "50.80"),
    "D1": ("81.28", "50.80"),
    "C1": ("111.76", "50.80"),
    "R3": ("142.24", "50.80"),
    "J3": ("50.80", "91.44"),
    "C8": ("111.76", "91.44"),
    "R26": ("172.72", "71.12"),
    # MCU, storage, fans, and sensors.
    "J1": ("190.50", "190.50"),
    "U1": ("304.80", "203.20"),
    "J5": ("546.10", "152.40"),
    "J7": ("546.10", "203.20"),
    "R5": ("139.70", "203.20"),
    "U6": ("76.20", "127.00"),
    "U7": ("76.20", "165.10"),
    "U8": ("76.20", "203.20"),
    "U9": ("76.20", "241.30"),
    "U10": ("76.20", "279.40"),
    "R27": ("355.60", "172.72"),
    "R28": ("355.60", "203.20"),
    "R29": ("355.60", "233.68"),
    # DAC and analogue galvo chain.
    "U2": ("203.20", "355.60"),
    "R11": ("274.32", "340.36"),
    "R13": ("274.32", "370.84"),
    "X_Knoten1": ("325.12", "340.36"),
    "Y_Knoten1": ("325.12", "370.84"),
    "C3": ("355.60", "330.20"),
    "C4": ("355.60", "381.00"),
    "R7": ("401.32", "322.58"),
    "R9": ("449.58", "322.58"),
    "R10": ("401.32", "342.90"),
    "R12": ("449.58", "342.90"),
    "R14": ("401.32", "368.30"),
    "R15": ("401.32", "388.62"),
    "R17": ("449.58", "368.30"),
    "R25": ("449.58", "388.62"),
    "C2": ("505.46", "317.50"),
    "U12": ("533.40", "355.60"),
    "R6": ("629.92", "340.36"),
    "R16": ("629.92", "370.84"),
    "U13": ("726.44", "355.60"),
    # RGB channels.
    "R1": ("365.76", "431.80"),
    "R2": ("365.76", "469.90"),
    "R4": ("365.76", "508.00"),
    "U15": ("447.04", "431.80"),
    "U16": ("447.04", "469.90"),
    "U17": ("447.04", "508.00"),
    "C5": ("485.14", "431.80"),
    "C6": ("485.14", "469.90"),
    "C7": ("485.14", "508.00"),
    "R18": ("543.56", "424.18"),
    "R19": ("581.66", "439.42"),
    "R20": ("543.56", "462.28"),
    "R21": ("581.66", "477.52"),
    "R22": ("543.56", "500.38"),
    "R23": ("581.66", "515.62"),
    "U4": ("698.50", "431.80"),
    "U5": ("698.50", "469.90"),
    "U3": ("698.50", "508.00"),
    # Scan-fail and watchdog.
    "C_SCANX1": ("76.20", "535.94"),
    "C_SCANY1": ("106.68", "535.94"),
    "R_TRIGPU_SCAN1": ("147.32", "535.94"),
    "D_TRIGCL_SCAN1": ("180.34", "553.72"),
    "U_SCAN1": ("243.84", "535.94"),
    "C_SCANCONT1": ("294.64", "553.72"),
    "R_SCANT1": ("327.66", "523.24"),
    "C_SCANT1": ("368.30", "553.72"),
    "C_TRIGC_WD1": ("416.56", "535.94"),
    "R_TRIGPU_WD1": ("454.66", "535.94"),
    "D_TRIGCL_WD1": ("487.68", "553.72"),
    "U_WD1": ("551.18", "535.94"),
    "C_WDCONT1": ("601.98", "553.72"),
    "R_WD1": ("635.00", "523.24"),
    "C_WD1": ("675.64", "553.72"),
    "R_SSRCTRL1": ("718.82", "535.94"),
    "J_SSR1": ("779.78", "535.94"),
}

ANALOG_NET_MAP = {
    "Net-(C_SCANX1-Pad2)": "Net-(R7-Pad2)",
    "Net-(C_SCANY1-Pad2)": "Net-(R14-Pad2)",
}

TIMER_ANCHOR_PINS = GPIO_TIMER_PINS | frozenset(
    {("R7", "2"), ("R14", "2")}
)

POWER_FLAG_POSITIONS = {
    "+15V": (Decimal("228.60"), Decimal("30.48")),
    "+3V3": (Decimal("284.48"), Decimal("30.48")),
    "-15V": (Decimal("340.36"), Decimal("30.48")),
    "/+5V_MCU": (Decimal("396.24"), Decimal("30.48")),
    "5V GND Buck": (Decimal("452.12"), Decimal("30.48")),
    "AGND (from Galvo Board)": (Decimal("508.00"), Decimal("30.48")),
    "Buck +5V": (Decimal("563.88"), Decimal("30.48")),
}


@dataclass(frozen=True)
class SExprObject:
    kind: str
    source: str


@dataclass(frozen=True)
class BuildReport:
    routed_signal_nets: int
    unrouted_signal_nets: frozenset[str]
    junctions: int
    power_labels: int


def _kind(source: str) -> str:
    match = re.match(r"\(\s*([^\s()]+)", source)
    if match is None:
        raise ValueError("malformed S-expression object")
    return match.group(1)


def _direct_children(source: str) -> list[SExprObject]:
    children: list[SExprObject] = []
    depth = 0
    child_start = None
    in_string = False
    escaped = False
    for index, char in enumerate(source):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "(":
            if depth == 1:
                child_start = index
            depth += 1
        elif char == ")":
            if depth <= 0:
                raise ValueError("unbalanced closing parenthesis")
            if depth == 2 and child_start is not None:
                child = source[child_start : index + 1]
                children.append(SExprObject(_kind(child), child))
                child_start = None
            depth -= 1
    if in_string or depth != 0:
        raise ValueError("unbalanced S-expression")
    return children


def _child(node, kind: str):
    for item in node[1:]:
        if isinstance(item, list) and item and item[0] == kind:
            return item
    return None


def _property(node, name: str) -> str | None:
    for item in node[1:]:
        if (
            isinstance(item, list)
            and len(item) > 2
            and item[0] == "property"
            and item[1] == name
        ):
            return str(item[2])
    return None


def _placed_symbols(document: Document) -> dict[str, object]:
    result = {}
    for obj in document.objects:
        if obj.kind != "symbol":
            continue
        reference = _property(parse_sexpr(obj.source), "Reference")
        if reference and not reference.startswith("#"):
            result[reference] = obj
    return result


def _replace_property(source: str, name: str, value: str) -> str:
    pattern = re.compile(rf'(\(property\s+"{re.escape(name)}"\s+")[^"]*(")')
    rendered, count = pattern.subn(lambda match: match.group(1) + value + match.group(2), source, count=1)
    if count != 1:
        raise ValueError(f"symbol is missing {name} property")
    return rendered


def _remap_uuids(source: str, reference: str) -> str:
    def replace(match: re.Match[str]) -> str:
        old = match.group(1)
        new = uuid.uuid5(UUID_NAMESPACE, f"timer:{reference}:{old}")
        return f'(uuid "{new}")'

    return re.sub(r'\(uuid\s+"([^"]+)"\)', replace, source)


def _rewrite_imported_symbol(
    source: str, reference: str, timer_source: CircuitSnapshot
) -> str:
    component = timer_source.components[reference]
    source = re.sub(
        r'(\(lib_id\s+")[^"]+("\))',
        lambda match: match.group(1) + component.lib_id + match.group(2),
        source,
        count=1,
    )
    source = _replace_property(source, "Value", component.value)
    source = _replace_property(source, "Footprint", component.footprint)
    source = _remap_uuids(source, reference)
    source = re.sub(r'\(project\s+"[^"]+"', f'(project "{OUTPUT_PROJECT}"', source)
    return source


def _library_definitions(lib_symbols_source: str) -> dict[str, str]:
    definitions = {}
    for child in _direct_children(lib_symbols_source):
        if child.kind != "symbol":
            continue
        match = re.match(r'\(symbol\s+"([^"]+)"', child.source)
        if match:
            definitions[match.group(1)] = child.source
    return definitions


def _merge_library_definitions(
    v1_lib_symbols: str,
    donor_lib_symbols: str,
    donor_symbols: dict[str, object],
    timer_source: CircuitSnapshot,
) -> str:
    existing = _library_definitions(v1_lib_symbols)
    donor = _library_definitions(donor_lib_symbols)
    additions: list[str] = []
    for reference in sorted(EXPECTED_TIMER_REFS):
        target_lib_id = timer_source.components[reference].lib_id
        if target_lib_id in existing or any(
            re.match(rf'\(symbol\s+"{re.escape(target_lib_id)}"', item)
            for item in additions
        ):
            continue
        donor_node = parse_sexpr(donor_symbols[reference].source)
        donor_lib_id = str(_child(donor_node, "lib_id")[1])
        definition = donor.get(donor_lib_id)
        if definition is None:
            raise ValueError(f"donor library definition missing: {donor_lib_id}")
        if donor_lib_id != target_lib_id:
            donor_name = donor_lib_id.split(":", 1)[-1]
            target_name = target_lib_id.split(":", 1)[-1]
            definition = definition.replace(f'"{donor_lib_id}"', f'"{target_lib_id}"', 1)
            definition = definition.replace(f'"{donor_name}_', f'"{target_name}_')
        additions.append(definition)
    if not additions:
        return v1_lib_symbols
    insertion = "\n\t\t" + "\n\t\t".join(additions)
    return v1_lib_symbols[:-1] + insertion + "\n\t)"


def _point(node) -> tuple[Decimal, Decimal]:
    at = _child(node, "at")
    if at is None:
        raise ValueError("object has no at coordinate")
    return Decimal(str(at[1])), Decimal(str(at[2]))


def compose_source(
    v1_text: str, donor_text: str, timer_source: CircuitSnapshot
) -> str:
    """Return V1 plus approved placed timer components, without routing them."""
    document = parse_document(v1_text)
    donor_document = parse_document(donor_text)
    donor_symbols = _placed_symbols(donor_document)
    missing = EXPECTED_TIMER_REFS - donor_symbols.keys()
    if missing:
        raise ValueError(f"graphical donor missing timer symbols: {sorted(missing)}")

    v1_lib = next(obj for obj in document.objects if obj.kind == "lib_symbols")
    donor_lib = next(obj for obj in donor_document.objects if obj.kind == "lib_symbols")
    document.replace(
        v1_lib,
        _merge_library_definitions(
            v1_lib.source, donor_lib.source, donor_symbols, timer_source
        ),
    )

    timer_gpio_points = {
        pin_endpoints(document)[pin]
        for pin in GPIO_TIMER_PINS
    }
    for obj in document.objects:
        if obj.kind in {"image", "text"}:
            document.remove(obj)
        elif obj.kind == "no_connect" and _point(parse_sexpr(obj.source)) in timer_gpio_points:
            document.remove(obj)

    for reference in sorted(EXPECTED_TIMER_REFS):
        document.append(
            _rewrite_imported_symbol(
                donor_symbols[reference].source, reference, timer_source
            )
        )

    rendered = document.render()
    rendered = re.sub(
        r'\(project\s+"Laser Controller_v1_no_buck_converter"',
        f'(project "{OUTPUT_PROJECT}"',
        rendered,
    )
    return rendered


def merge_expected_nets(
    v1: CircuitSnapshot, timer_source: CircuitSnapshot
) -> dict[str, frozenset[tuple[str, str]]]:
    """Merge V1 membership with only the approved timer pins and anchors."""
    gpio_unconnected = {
        name
        for name, pins in v1.nets.items()
        if pins & GPIO_TIMER_PINS
    }
    merged = {
        name: set(pins)
        for name, pins in v1.nets.items()
        if name not in gpio_unconnected
    }
    original_pins = {pin for pins in v1.nets.values() for pin in pins}
    for source_name, source_pins in timer_source.nets.items():
        timer_pins = {pin for pin in source_pins if pin[0] in EXPECTED_TIMER_REFS}
        if not timer_pins:
            continue
        target_name = ANALOG_NET_MAP.get(source_name, source_name)
        target = merged.setdefault(target_name, set())
        target.update(timer_pins)
        target.update(
            pin for pin in source_pins if pin in original_pins and pin in TIMER_ANCHOR_PINS
        )
    return {name: frozenset(pins) for name, pins in merged.items()}


def _symbol_centers(document: Document) -> dict[str, tuple[Decimal, Decimal]]:
    centers = {}
    for reference, obj in _placed_symbols(document).items():
        centers[reference] = _point(parse_sexpr(obj.source))
    return centers


def _body_boxes(document: Document):
    """Approximate symbol bodies from centers and pin connection points."""
    centers = _symbol_centers(document)
    pins_by_ref: dict[str, list[tuple[Decimal, Decimal]]] = {}
    for (reference, _), point in pin_endpoints(document).items():
        pins_by_ref.setdefault(reference, []).append(point)
    boxes = {}
    inset = Decimal("2.40")
    minimum = Decimal("2.54")
    for reference, center in centers.items():
        points = pins_by_ref.get(reference, [])
        left_pins = [point[0] for point in points if point[0] < center[0]]
        right_pins = [point[0] for point in points if point[0] > center[0]]
        top_pins = [point[1] for point in points if point[1] < center[1]]
        bottom_pins = [point[1] for point in points if point[1] > center[1]]
        left = min(left_pins) + inset if left_pins else center[0] - minimum
        right = max(right_pins) - inset if right_pins else center[0] + minimum
        top = min(top_pins) + inset if top_pins else center[1] - minimum
        bottom = max(bottom_pins) - inset if bottom_pins else center[1] + minimum
        if left >= right:
            left, right = center[0] - minimum, center[0] + minimum
        if top >= bottom:
            top, bottom = center[1] - minimum, center[1] + minimum
        boxes[reference] = (left, top, right, bottom)
    return boxes


def _unhide_property(source: str, name: str) -> str:
    match = re.search(rf'\(property\s+"{re.escape(name)}"\s+', source)
    if match is None:
        raise ValueError(f"missing {name} property")
    depth = 0
    in_string = False
    escaped = False
    for index in range(match.start(), len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                end = index + 1
                prop = re.sub(
                    r"\s*\(hide\s+yes\)", "", source[match.start() : end]
                )
                return source[: match.start()] + prop + source[end:]
    raise ValueError(f"unbalanced {name} property")


def _normalize_component_fields(document: Document) -> Document:
    boxes = _body_boxes(document)
    for reference, obj in _placed_symbols(document).items():
        node = parse_sexpr(obj.source)
        at = _child(node, "at")
        center = Decimal(str(at[1])), Decimal(str(at[2]))
        symbol_angle = Decimal(str(at[3])) if len(at) > 3 else Decimal("0")
        field_angle = Decimal("90") if symbol_angle % 180 == 90 else Decimal("0")
        box = boxes[reference]
        positions = {
            "Reference": (center[0], box[1] - GRID),
            "Value": (center[0], box[3] + GRID),
        }
        source = obj.source
        for name, point in positions.items():
            pattern = re.compile(
                rf'(\(property\s+"{name}"\s+"[^"]*"\s+\(at\s+)'
                rf'{NUMBER}\s+{NUMBER}(?:\s+{NUMBER})?(\))'
            )
            replacement = (
                rf'\g<1>{point[0]} {point[1]} {field_angle}\g<2>'
            )
            source, count = pattern.subn(replacement, source, count=1)
            if count != 1:
                raise ValueError(f"{reference}: missing visible {name} field")
            source = _unhide_property(source, name)
        document.replace(obj, source)
    return parse_document(document.render())


def _field_boxes(document: Document):
    return [
        text_field_box(
            record.value,
            record.point[0],
            record.point[1],
            record.font[0],
            record.font[1],
            record.justify,
        )
        for record in _field_records(document)
    ]


def assert_no_wire_body_collisions(text: str) -> None:
    document = parse_document(text)
    boxes = _body_boxes(document)
    endpoints = pin_endpoints(document)
    violations = []
    for obj in document.objects:
        if obj.kind != "wire":
            continue
        for segment in _wire_segments(obj.source):
            for reference, box in boxes.items():
                if not segment_intersects_box(segment, box):
                    continue
                allowed = {
                    point
                    for (pin_reference, _), point in endpoints.items()
                    if pin_reference == reference
                }
                if segment[0] in allowed or segment[1] in allowed:
                    # A route may touch the body boundary at its own pin, but
                    # it must not traverse the body's interior.
                    inner = (
                        box[0] + Decimal("0.01"),
                        box[1] + Decimal("0.01"),
                        box[2] - Decimal("0.01"),
                        box[3] - Decimal("0.01"),
                    )
                    if not segment_intersects_box(segment, inner):
                        continue
                violations.append(
                    f"wire {segment} crosses {reference} body"
                )
    if violations:
        raise ValueError("; ".join(sorted(set(violations))))


def _boxes_overlap(left, right) -> bool:
    return (
        left[0] <= right[2]
        and left[2] >= right[0]
        and left[1] <= right[3]
        and left[3] >= right[1]
    )


def _power_label_box(name: str, point, angle: int = 0):
    width = GRID * Decimal(max(6, len(name) + 2)) / Decimal("2")
    half_height = GRID
    normalized = angle % 360
    if normalized == 0:
        return (
            point[0] - width,
            point[1] - half_height,
            point[0],
            point[1] + half_height,
        )
    if normalized == 180:
        return (
            point[0],
            point[1] - half_height,
            point[0] + width,
            point[1] + half_height,
        )
    if normalized == 90:
        return (
            point[0] - half_height,
            point[1] - width,
            point[0] + half_height,
            point[1],
        )
    return (
        point[0] - half_height,
        point[1],
        point[0] + half_height,
        point[1] + width,
    )


def _power_label_routes(
    expected_nets,
    endpoints,
    centers,
    fixed_boxes,
    blocked_wires=(),
    body_boxes=None,
):
    objects = []
    segments = []
    label_boxes = []
    label_index = 0
    body_boxes = body_boxes or {}

    def label_clear(label_box, pin, attachment) -> bool:
        if any(
            _boxes_overlap(label_box, box)
            for box in [*fixed_boxes, *label_boxes]
        ):
            return False
        if any(
            label_box[0] < other[0] < label_box[2]
            and label_box[1] < other[1] < label_box[3]
            for other_pin, other in endpoints.items()
            if other_pin != pin
        ):
            return False
        return not any(
            segment_intersects_box(segment, label_box)
            and attachment not in segment
            for segment in [*blocked_wires, *segments]
        )

    def route_hits_fixed(candidate_segments, pin, point) -> bool:
        own_body = body_boxes.get(pin[0])
        for segment in candidate_segments:
            for box in fixed_boxes:
                if not segment_intersects_box(segment, box):
                    continue
                if box == own_body and point in segment:
                    inner = (
                        box[0] + Decimal("0.01"), box[1] + Decimal("0.01"),
                        box[2] - Decimal("0.01"), box[3] - Decimal("0.01"),
                    )
                    if not segment_intersects_box(segment, inner):
                        continue
                return True
        return False

    for name, pins in sorted(expected_nets.items()):
        if name not in POWER_NET_NAMES:
            continue
        for pin in sorted(pins):
            point = endpoints[pin]
            center = centers[pin[0]]
            dx, dy = point[0] - center[0], point[1] - center[1]
            if abs(dx) >= abs(dy):
                outward = (
                    Decimal("1") if dx >= 0 else Decimal("-1"),
                    Decimal("0"),
                )
                sides = (outward[0], -outward[0])
            else:
                outward = (
                    Decimal("0"),
                    Decimal("1") if dy >= 0 else Decimal("-1"),
                )
                preferred = Decimal("-1") if point[0] < Decimal("420") else Decimal("1")
                sides = (preferred, -preferred)

            chosen = None
            label_clearance = GRID * Decimal(max(3, (len(name) + 3) // 2))
            if chosen is None:
                for side in sides:
                    angle = 180 if side > 0 else 0
                    escape_directions = tuple(
                        dict.fromkeys(
                            (
                                outward,
                                (side, Decimal("0")),
                                (-side, Decimal("0")),
                                (Decimal("0"), Decimal("1")),
                                (Decimal("0"), Decimal("-1")),
                            )
                        )
                    )
                    for escape_direction in escape_directions:
                        for distance in (4, 8, 12, 16, 24, 32, 40, 48):
                            for lane in (
                                0, 2, -2, 4, -4, 6, -6, 8, -8,
                                12, -12, 16, -16, 20, -20, 24, -24,
                            ):
                                escape = (
                                    point[0] + escape_direction[0] * GRID * 3,
                                    point[1] + escape_direction[1] * GRID * 3,
                                )
                                anchor = (
                                    point[0] + side * (label_clearance + GRID * distance),
                                    escape[1] + GRID * lane,
                                )
                                points = (point, escape, (anchor[0], escape[1]), anchor)
                                simplified = []
                                for candidate_point in points:
                                    if simplified and candidate_point == simplified[-1]:
                                        continue
                                    simplified.append(candidate_point)
                                    while len(simplified) >= 3:
                                        first, middle, last = simplified[-3:]
                                        if not (
                                            first[0] == middle[0] == last[0]
                                            or first[1] == middle[1] == last[1]
                                        ):
                                            break
                                        simplified.pop(-2)
                                candidate_segments = tuple(
                                    (start, end)
                                    for start, end in zip(simplified, simplified[1:])
                                    if start != end
                                )
                                label_box = _power_label_box(name, anchor, angle)
                                if not label_clear(label_box, pin, anchor):
                                    continue
                                if route_hits_fixed(candidate_segments, pin, point):
                                    continue
                                if any(
                                    _point_on_segment(other, segment)
                                    for other_pin, other in endpoints.items()
                                    if other_pin != pin
                                    for segment in candidate_segments
                                ):
                                    continue
                                if any(
                                    segments_conflict(segment, obstacle)
                                    for segment in candidate_segments
                                    for obstacle in [*blocked_wires, *segments]
                                ):
                                    continue
                                if any(
                                    segment_intersects_box(segment, box)
                                    for segment in candidate_segments
                                    for box in label_boxes
                                ):
                                    continue
                                chosen = (anchor, angle, candidate_segments, label_box)
                                break
                            if chosen is not None:
                                break
                        if chosen is not None:
                            break
                    if chosen is not None:
                        break

            if chosen is None:
                raise ValueError(f"{name} {pin}: no collision-free power-label route")
            anchor, angle, candidate_segments, label_box = chosen
            objects.append(
                _label_source(
                    name,
                    label_index,
                    anchor,
                    hidden=False,
                    global_scope=True,
                    angle=angle,
                )
            )
            segments.extend(candidate_segments)
            label_boxes.append(label_box)
            label_index += 1
    return objects, segments, label_boxes, label_index


def assert_no_power_label_collisions(text: str) -> None:
    document = parse_document(text)
    fixed = [
        (box[0] + Decimal("0.01"), box[1] + Decimal("0.01"),
         box[2] - Decimal("0.01"), box[3] - Decimal("0.01"))
        for box in [*_body_boxes(document).values(), *_field_boxes(document)]
    ]
    labels = []
    for obj in document.objects:
        if obj.kind not in {"global_label", "text"}:
            continue
        if obj.kind == "global_label" and "(hide yes)" in obj.source:
            continue
        node = parse_sexpr(obj.source)
        name = str(node[1])
        if name not in POWER_NET_NAMES:
            continue
        point = _point(node)
        at = _child(node, "at")
        angle = int(Decimal(str(at[3]))) if at is not None and len(at) > 3 else 0
        labels.append((name, point, _power_label_box(name, point, angle)))
    violations = []
    for index, (name, point, box) in enumerate(labels):
        if any(_boxes_overlap(box, fixed_box) for fixed_box in fixed):
            violations.append(
                f"power label {name!r} at {point} overlaps symbol or field"
            )
        for other_name, _, other_box in labels[index + 1 :]:
            if _boxes_overlap(box, other_box):
                violations.append(
                    f"power labels {name!r} and {other_name!r} overlap"
                )
        for obj in document.objects:
            if obj.kind != "wire":
                continue
            for segment in _wire_segments(obj.source):
                if point in segment:
                    continue
                if segment_intersects_box(segment, box):
                    violations.append(f"wire crosses power label {name!r}")
    if violations:
        raise ValueError("; ".join(sorted(set(violations))))


def assert_no_field_body_collisions(text: str) -> None:
    document = parse_document(text)
    bodies = _body_boxes(document)
    fields = []
    for record in _field_records(document):
        symbol_node = parse_sexpr(record.symbol.source)
        reference = _property(symbol_node, "Reference") or ""
        box = text_field_box(
            record.value,
            record.point[0],
            record.point[1],
            record.font[0],
            record.font[1],
            record.justify,
        )
        fields.append((reference, record.name, box))
    violations = []
    for reference, name, box in fields:
        for other_reference, body in bodies.items():
            if other_reference != reference and _boxes_overlap(box, body):
                violations.append(
                    f"{reference} {name} field overlaps {other_reference} body"
                )
    for index, (reference, name, box) in enumerate(fields):
        for other_reference, other_name, other_box in fields[index + 1 :]:
            if _boxes_overlap(box, other_box):
                violations.append(
                    f"{reference} {name} overlaps {other_reference} {other_name}"
                )
    if violations:
        raise ValueError("; ".join(violations))


def _move_components(document: Document) -> None:
    symbols = _placed_symbols(document)
    missing = set(symbols) - PLACEMENTS.keys()
    extra = PLACEMENTS.keys() - set(symbols)
    if missing or extra:
        raise ValueError(
            f"placement map mismatch; missing={sorted(missing)}, extra={sorted(extra)}"
        )
    for reference, obj in symbols.items():
        old = _point(parse_sexpr(obj.source))
        new = tuple(Decimal(value) for value in PLACEMENTS[reference])
        document.replace(obj, translate_object(obj.source, new[0] - old[0], new[1] - old[1]))


def _uuid(kind: str, key: str) -> str:
    return str(uuid.uuid5(UUID_NAMESPACE, f"{kind}:{key}"))


def _label_source(
    name: str,
    index: int,
    point,
    *,
    hidden: bool,
    global_scope: bool = False,
    angle: int = 0,
) -> str:
    hide = "\n\t\t\t(hide yes)" if hidden else ""
    kind = "global_label" if global_scope else "label"
    shape = "\n\t\t(shape passive)" if global_scope else ""
    text = name if global_scope else name.lstrip("/")
    return (
        f'({kind} "{text}"{shape}\n'
        f"\t\t(at {point[0]} {point[1]} {angle})\n"
        "\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1 1)\n\t\t\t)"
        f"{hide}\n\t\t)\n"
        f'\t\t(uuid "{_uuid("label", f"{name}:{index}:{point}")}")\n\t)'
    )


def _no_connect_source(pin: tuple[str, str], point) -> str:
    return (
        f"(no_connect (at {point[0]} {point[1]})"
        f' (uuid "{_uuid("no-connect", f"{pin[0]}:{pin[1]}")}"))'
    )


def _explicit_no_connect_pins(document: Document) -> frozenset[tuple[str, str]]:
    pins_by_point = {point: pin for pin, point in pin_endpoints(document).items()}
    return frozenset(
        pins_by_point[point]
        for obj in document.objects
        if obj.kind == "no_connect"
        and (point := _point(parse_sexpr(obj.source))) in pins_by_point
    )


def _power_flag_source(template: str, index: int, point) -> str:
    reference = f"#FLG9{index:03d}"
    old = _point(parse_sexpr(template))
    source = translate_object(template, point[0] - old[0], point[1] - old[1])
    source = _replace_property(source, "Reference", reference)
    source = re.sub(r'\(reference\s+"#[^"]+"\)', f'(reference "{reference}")', source)
    return _remap_uuids(source, reference)


def _repair_route_ports(
    route: RouteResult,
    ports: list[tuple[Decimal, Decimal]],
    prior: list[RouteResult],
    blocked_points: set[tuple[Decimal, Decimal]],
    blocked_boxes: list[tuple[Decimal, Decimal, Decimal, Decimal]],
) -> RouteResult:
    segments = list(route.segments)
    for port in ports:
        if any(_point_on_segment(port, segment) for segment in segments):
            continue
        anchors = sorted(
            {point for segment in segments for point in segment},
            key=lambda point: (
                abs(point[0] - port[0]) + abs(point[1] - port[1]),
                point,
            ),
        )
        repaired = False
        for anchor in anchors:
            branch = route_tree(
                f"{route.net}:repair",
                [port, anchor],
                prior,
                blocked_points=blocked_points,
                blocked_boxes=blocked_boxes,
            )
            if branch.conflicts or not any(
                _point_on_segment(port, segment) for segment in branch.segments
            ):
                continue
            segments.extend(branch.segments)
            repaired = True
            break
        if not repaired:
            return RouteResult(route.net, tuple(segments), route.junctions, route.conflicts + 1)
    normalized = _merge_collinear_segments(tuple(sorted(set(segments))))
    return RouteResult(
        route.net,
        normalized,
        _junctions_for_segments(normalized, route.junctions),
        route.conflicts,
    )


def _split_wires_at_pins(
    document: Document, pin_points: set[tuple[Decimal, Decimal]]
) -> Document:
    segments = []
    for obj in document.objects:
        if obj.kind == "wire":
            segments.extend(_wire_segments(obj.source))
            document.remove(obj)
    split = _split_segments_at_points(tuple(sorted(set(segments))), pin_points)
    for index, segment in enumerate(split):
        document.append(_wire_source("final", index, segment))
    return parse_document(document.render())


def build_text(
    v1_text: str,
    donor_text: str,
    v1_snapshot: CircuitSnapshot,
    timer_source: CircuitSnapshot,
) -> tuple[str, BuildReport]:
    """Compose, place, and visibly route the approved V1 plus timer circuit."""
    composed = compose_source(v1_text, donor_text, timer_source)
    document = parse_document(composed)
    explicit_no_connect_pins = _explicit_no_connect_pins(document)
    power_flag_template = next(
        obj.source
        for obj in document.objects
        if obj.kind == "symbol"
        and (_child(parse_sexpr(obj.source), "lib_id") or [None, None])[1]
        == "power:PWR_FLAG"
    )
    removable = {
        "wire",
        "junction",
        "label",
        "global_label",
        "hierarchical_label",
        "bus",
        "bus_entry",
        "rectangle",
        "no_connect",
    }
    for obj in document.objects:
        if obj.kind == "paper":
            document.replace(obj, '(paper "A1")')
        elif obj.kind in removable:
            document.remove(obj)
        elif obj.kind == "symbol":
            reference = _property(parse_sexpr(obj.source), "Reference") or ""
            if reference.startswith("#"):
                document.remove(obj)

    staged = parse_document(document.render())
    _move_components(staged)
    staged = parse_document(staged.render())
    staged = _normalize_component_fields(staged)

    expected_nets = merge_expected_nets(v1_snapshot, timer_source)
    endpoints = pin_endpoints(staged)
    missing_pins = {
        pin for pins in expected_nets.values() for pin in pins if pin not in endpoints
    }
    if missing_pins:
        raise ValueError(f"placed schematic is missing pins: {sorted(missing_pins)}")

    boxes = _body_boxes(staged)
    blocked_boxes = list(boxes.values()) + _field_boxes(staged)
    blocked_segments: list[tuple[tuple[Decimal, Decimal], tuple[Decimal, Decimal]]] = []
    blocked_points = set(endpoints.values())
    routes: list[RouteResult] = []
    power_labels = 0
    unrouted: set[str] = set()
    signal_nets = {
        name: pins
        for name, pins in expected_nets.items()
        if len(pins) >= 2
        and name not in POWER_NET_NAMES
        and not name.startswith("unconnected-(")
    }
    for name in sorted(
        signal_nets,
        key=lambda net: (
            0
            if net.startswith(
                (
                    "/SCAN",
                    "/WD",
                    "/SSR",
                    "/GPIO14",
                    "/GPIO38",
                    "/GPIO39",
                    "/FAN",
                    "Net-(J1-",
                    "Net-(U1-GPIO18",
                    "Net-(R7-Pad2",
                    "Net-(R14-Pad2",
                )
            )
            else 1,
            max(point[0] for point in (endpoints[pin] for pin in signal_nets[net]))
            - min(point[0] for point in (endpoints[pin] for pin in signal_nets[net]))
            + max(point[1] for point in (endpoints[pin] for pin in signal_nets[net]))
            - min(point[1] for point in (endpoints[pin] for pin in signal_nets[net])),
            net,
        ),
    ):
        ports = sorted({endpoints[pin] for pin in signal_nets[name]})
        route = route_tree(
            name,
            ports,
            routes,
            blocked_segments=blocked_segments,
            blocked_points=blocked_points,
            blocked_boxes=blocked_boxes,
        )
        route = _repair_route_ports(
            route,
            ports,
            routes,
            blocked_points,
            blocked_boxes,
        )
        if route.conflicts or not all(
            any(_point_on_segment(port, segment) for segment in route.segments)
            for port in ports
        ):
            unrouted.add(name)
            continue
        routes.append(route)
        for index, segment in enumerate(route.segments):
            staged.append(_wire_source(name, index, segment))
        for index, point in enumerate(sorted(route.junctions)):
            staged.append(_junction_source(name, index, point))
        if name.startswith("/"):
            staged.append(_hidden_label_source(name, ports[0]))

    power_objects, power_segments, _, power_labels = _power_label_routes(
        expected_nets,
        endpoints,
        _symbol_centers(staged),
        list(boxes.values()) + _field_boxes(staged),
        [segment for route in routes for segment in route.segments],
        boxes,
    )
    for index, segment in enumerate(power_segments):
        staged.append(_wire_source("power", index, segment))
    for source in power_objects:
        staged.append(source)

    present_power_nets = sorted(set(expected_nets) & POWER_FLAG_POSITIONS.keys())
    for index, name in enumerate(present_power_nets, start=1):
        point = POWER_FLAG_POSITIONS[name]
        label_point = (point[0] + GRID * 2, point[1])
        staged.append(_power_flag_source(power_flag_template, index, point))
        staged.append(
            _wire_source(name, 10_000 + index, (point, label_point))
        )
        staged.append(
            _label_source(
                name,
                10_000 + index,
                label_point,
                hidden=False,
                global_scope=True,
                angle=180,
            )
        )
        power_labels += 1

    for pin in sorted(explicit_no_connect_pins):
        staged.append(_no_connect_source(pin, endpoints[pin]))

    staged = _split_wires_at_pins(
        parse_document(staged.render()), set(endpoints.values())
    )
    rendered = "\n".join(line.rstrip() for line in staged.render().splitlines()) + "\n"
    if not unrouted:
        assert_no_wire_body_collisions(rendered)
        assert_no_power_label_collisions(rendered)
    return rendered, BuildReport(
        len(routes), frozenset(unrouted), sum(len(route.junctions) for route in routes), power_labels
    )


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--donor", required=True, type=Path)
    parser.add_argument("--v1-netlist", required=True, type=Path)
    parser.add_argument("--timer-netlist", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv[1:])
    try:
        rendered, report = build_text(
            args.source.read_text(encoding="utf-8"),
            args.donor.read_text(encoding="utf-8"),
            load_xml_snapshot(args.v1_netlist),
            load_sexpr_snapshot(args.timer_netlist),
        )
        if report.unrouted_signal_nets:
            raise ValueError(
                "unrouted signal nets: "
                + ", ".join(sorted(report.unrouted_signal_nets))
            )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(
        f"PASS: generated V1 with {len(EXPECTED_TIMER_REFS)} approved timer parts; "
        f"{report.routed_signal_nets} signal nets, {report.junctions} junctions"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
