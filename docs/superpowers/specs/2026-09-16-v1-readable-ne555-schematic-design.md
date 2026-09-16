# V1 Readable Schematic with NE555 Blocks Design

## Purpose

Create a separate KiCad 10 schematic derived from the existing V1 schematic,
with a drawing that people can follow without tracing wires through symbols or
hidden text. Add the scan-fail and hardware-watchdog NE555 circuits described
by the repository netlists. The V1 source schematic remains unchanged.

## Source artifacts

- Immutable V1 source:
  `hardware/schematics/Laser Controller_v1_no_buck_converter.kicad_sch`
- Machine-readable circuit source for the two implemented timer blocks:
  `hardware/schematics/KiCad NetList - Laser Controller.net`
- Graphical donor for the timer symbol instances and embedded library
  definitions, which are not present in an exported netlist:
  `hardware/schematics/Laser Controllerv2_only_for_pcb_test.kicad_sch`
- Human-readable functional cross-check:
  `hardware/netlist.txt`
- Existing deterministic wire-routing implementation to reuse:
  `hardware/tools/create_visible_wire_schematic.py`
- Existing schematic geometry, preservation, connectivity, and presentation
  checks under `hardware/tools/` and `hardware/tests/`

The V1 source currently exports as 58 components and 80 nets. GPIO14,
GPIO38, and GPIO39 are unconnected in that source and are available for the
timer circuits.

## Output ownership

All generated artifacts belong under:

`hardware/snapshots/2026-09-16-v1-readable-ne555/`

The output schematic is named:

`Laser Controller_v1_readable_ne555.kicad_sch`

Its directly exported PDF is named:

`GalvOS_V1_Readable_NE555_Schematic.pdf`

No existing schematic, PCB, KiCad project, PDF, Gerber, firmware file, or
manufacturing artifact may be changed by the generator.

## Electrical scope

The output must preserve every original V1 component and its value,
footprint, library identity, custom properties, pin numbers, and pin-to-net
membership. Existing V1 connectivity may only change where the three formerly
unconnected MCU pins become members of the timer circuits.

Add both complete timer functions from the machine-readable KiCad netlist:

1. **Scan-fail detector**
   - NE555 timer `U_SCAN1` and its timing, trigger, control, and clamp
     components.
   - Trigger input derived from the DAC signal as specified by the source
     netlist.
   - Timer output on MCU GPIO39 exactly as specified by the source netlist.

2. **Hardware watchdog**
   - NE555 timer `U_WD1` and its timing, trigger, control, clamp, and
     SSR-control components.
   - MCU heartbeat input on GPIO14.
   - Reset/control input on GPIO38.
   - Watchdog output through the defined series resistor to the two-pin SSR
     control connector.

The complete timer subgraphs, including component values, footprints, pin
numbers, power domains, ground membership, protection parts, level interface,
and SSR connector, must match their definitions in the machine-readable
KiCad netlist. `hardware/netlist.txt` is a functional cross-check; where it is
older, abbreviated, or ambiguous, the machine-readable KiCad netlist governs.

This transfer does not qualify the timer circuits, SSR shutdown path, or laser
safety. Existing hardware reviews and draft restrictions continue to apply.

## Drawing layout

Use one landscape sheet large enough to keep the functional regions distinct.
The exact standard page size may be A1 or larger if required to satisfy all
collision and routing constraints without shrinking text.

Arrange the drawing in these functional regions:

1. Power inputs and rail distribution
2. MCU, SD card, fans, and temperature sensors
3. DAC, analogue amplifier, and galvo output
4. RGB optocouplers and laser output
5. Scan-fail, watchdog, and SSR control

Within each region:

- place sources and external inputs on the left;
- place processing components in the center;
- place outputs and connectors on the right;
- place positive supplies above their loads and returns below them;
- reserve blank horizontal and vertical routing corridors before adding wires.

## Wire routing contract

- Draw every signal connection with visible wires.
- Use only horizontal and vertical wire segments on the 1.27 mm KiCad grid.
- Do not route a wire through a symbol body, Reference field, Value field,
  pin text, section heading, or explanatory text.
- Use explicit junctions for intentional branches.
- Avoid ambiguous crossings. Two unrelated wires may cross only when the
  visual result is unambiguous and no collision-free lane exists; separate
  routing lanes are preferred.
- Keep local connections short.
- Route long connections through reserved lanes at region boundaries.
- Keep parallel lanes at least one grid step apart.
- Power symbols may express repeated power-domain membership. Signal labels
  may retain machine net names internally when KiCad requires them, but the
  drawing must not depend on separated matching visible labels for signal
  connectivity.

## Text and symbol contract

- Reference and Value fields must be visible, horizontal, and readable at the
  exported full-page PDF scale.
- Place Reference above Value unless a documented collision-free side
  placement is clearer for a particular symbol.
- Preserve correct component references and values from the source artifacts.
- Do not expose generated names such as `Net-(...)` as drawing annotations.
- Remove or relocate stale text and images that obscure the circuit.
- Do not change symbol pin identity to improve appearance.

## Implementation approach

Create a V1-specific deterministic generator that reuses the existing KiCad
S-expression parser, geometry model, routing primitives, collision checks,
wire normalization, and UUID strategy. Keep V1 placement data and the timer
subgraph definition in the V1 generator so the proven generic geometry and
routing code remains shared.

Build the output from a copy of the V1 source. Import only the timer symbols,
supporting components, and required embedded library definitions from the V2
graphical donor. Derive and validate their electrical relationships against
the machine-readable netlist. Generate stable UUIDs for new schematic
objects. Running the generator twice with identical inputs must produce
byte-identical output and the same verification report.

Do not use `kicad-sch-api` for this revision unless a disposable KiCad 10
round-trip proves exact compatibility first. The repository's existing
KiCad-10-tested generator is the primary implementation path.

## Verification

Completion requires fresh evidence for all of the following:

1. The original V1 schematic SHA-256 remains unchanged.
2. The generated output is deterministic across two independent runs.
3. All 58 original components and all unaffected original pin-to-net
   memberships are preserved exactly.
4. The generated electrical delta contains exactly the approved timer
   subgraphs and the GPIO14, GPIO38, and GPIO39 connections.
5. The imported timer component values, footprints, pins, and net memberships
   match the machine-readable KiCad netlist.
6. Every multi-pin signal net has a continuous visible orthogonal wire graph.
7. Automated geometry checks report no wire/symbol, wire/field, field/symbol,
   or visible-text collisions.
8. The complete hardware unit-test suite passes.
9. KiCad 10 opens or renders the output, exports its PDF, and reports zero ERC
   violations unless a source-netlist issue is documented instead of hidden.
10. Full-page and detailed PDF inspection confirm that wires, junctions,
    references, values, pin names, and all five functional regions are
    readable.

Any electrical mismatch, unresolved collision, missing timer connection, or
KiCad 10 parse/ERC failure blocks adoption of the generated copy.

## Deliverables and non-claims

Deliver:

- the separate KiCad 10 schematic copy;
- its PDF export;
- the deterministic V1 generator;
- focused automated tests and preservation checks;
- a dated verification report containing hashes, counts, commands, and visual
  inspection results.

Do not update the V1 source, canonical V2 files, PCB, Gerbers, or firmware.
The result is a readable engineering schematic copy. It is not a fabrication
release, production approval, or laser-safety qualification.
