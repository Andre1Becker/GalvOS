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
)
from hardware.tools.kicad_schematic_geometry import (
    Document,
    parse_document,
    parse_sexpr,
    pin_endpoints,
)


OUTPUT_PROJECT = "Laser Controller_v1_readable_ne555"
UUID_NAMESPACE = uuid.UUID("e81d16a6-a8cb-52cc-9378-259380c32d3c")
GPIO_TIMER_PINS = frozenset(
    {("U1", "J1_20"), ("U1", "J2_10"), ("U1", "J2_9")}
)


@dataclass(frozen=True)
class SExprObject:
    kind: str
    source: str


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


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--donor", required=True, type=Path)
    parser.add_argument("--timer-netlist", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv[1:])
    try:
        rendered = compose_source(
            args.source.read_text(encoding="utf-8"),
            args.donor.read_text(encoding="utf-8"),
            load_sexpr_snapshot(args.timer_netlist),
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    except (OSError, ValueError) as error:
        print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"PASS: composed V1 with {len(EXPECTED_TIMER_REFS)} approved timer parts")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
