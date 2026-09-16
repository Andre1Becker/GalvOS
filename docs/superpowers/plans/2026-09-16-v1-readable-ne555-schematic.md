# V1 Readable NE555 Schematic Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Generate a separate, human-readable KiCad 10 copy of the V1 schematic and add the complete scan-fail and watchdog NE555 subgraphs from the repository netlist.

**Architecture:** A V1-specific deterministic composer copies the immutable V1 schematic, imports only approved timer symbols and embedded library definitions from the V2 graphical donor, and validates the electrical delta against the exported KiCad netlist. It then reuses the existing geometry and orthogonal routing primitives to place five functional regions, route continuous visible signal graphs, normalize fields and junctions, and emit stable KiCad 10 output.

**Tech Stack:** Python 3 standard library, existing KiCad S-expression helpers, KiCad 10.0.6 CLI, unittest, Poppler PDF rendering tools

**Spec:** `docs/superpowers/specs/2026-09-16-v1-readable-ne555-schematic-design.md`

## Global Constraints

- The immutable source is `hardware/schematics/Laser Controller_v1_no_buck_converter.kicad_sch`.
- Generated files live only under `hardware/snapshots/2026-09-16-v1-readable-ne555/`.
- The target format is KiCad 10.
- Preserve all 58 original V1 components and all unaffected original pin-to-net memberships.
- Add only the approved scan-fail and hardware-watchdog timer subgraphs.
- Use the `.net` export as electrical authority and the V2 schematic only as a graphical symbol donor.
- Route signal wires orthogonally on the 1.27 mm grid without symbol, field, or visible-text collisions.
- Do not modify any existing schematic, PCB, project, manufacturing artifact, or firmware file.
- The result remains an engineering copy without fabrication or laser-safety approval.

---

### Task 1: Electrical delta model and gate

**Files:**
- Create: `hardware/tests/check_v1_ne555_delta.py`
- Create: `hardware/tests/test_v1_ne555_delta.py`

**Interfaces:**
- Consumes: KiCad XML netlists exported from V1, the generated candidate, and `KiCad NetList - Laser Controller.net`.
- Produces: `CircuitSnapshot`, `load_xml_snapshot(path: Path)`, `load_sexpr_snapshot(path: Path)`, and `check_delta(v1, candidate, timer_source) -> DeltaReport`.

`EXPECTED_TIMER_REFS` is the exact set
`{C_SCANCONT1, C_SCANT1, C_SCANX1, C_SCANY1, C_TRIGC_WD1, C_WD1,
C_WDCONT1, D_TRIGCL_SCAN1, D_TRIGCL_WD1, J_SSR1, R_SCANT1,
R_SSRCTRL1, R_TRIGPU_SCAN1, R_TRIGPU_WD1, R_WD1, U_SCAN1, U_WD1}`.

- [ ] **Step 1: Write failing tests for the approved electrical delta**

```python
class V1NE555DeltaTests(unittest.TestCase):
    def test_accepts_original_v1_plus_exact_timer_subgraphs(self):
        report = check_delta(self.v1(), self.candidate(), self.timer_source())
        self.assertEqual(report.original_components, 58)
        self.assertEqual(report.timer_refs, EXPECTED_TIMER_REFS)

    def test_rejects_changed_original_pin_membership(self):
        candidate = self.candidate(move_pin=("U2", "1", "/WRONG"))
        with self.assertRaisesRegex(ValueError, "original V1 pin membership"):
            check_delta(self.v1(), candidate, self.timer_source())

    def test_rejects_missing_or_extra_timer_component(self):
        with self.assertRaisesRegex(ValueError, "timer component set"):
            check_delta(self.v1(), self.candidate(drop="U_WD1"), self.timer_source())
```

- [ ] **Step 2: Run the focused tests and confirm they fail because the checker does not exist**

Run: `python -m unittest hardware.tests.test_v1_ne555_delta -v`

Expected: FAIL with an import error for `hardware.tests.check_v1_ne555_delta`.

- [ ] **Step 3: Implement the smallest XML and legacy S-expression netlist comparison gate**

Implement immutable component and net snapshots. Allow GPIO14, GPIO38, and GPIO39 to change from V1 unconnected nets only. Select the timer graph by starting at `U_SCAN1` and `U_WD1`, traversing their non-power nets, and including the explicitly connected protection, level-interface, SSR, timing, control, and decoupling parts. Compare references, values, footprints, pins, and normalized net memberships.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest hardware.tests.test_v1_ne555_delta -v`

Expected: PASS.

- [ ] **Step 5: Commit the electrical gate**

```bash
git add hardware/tests/check_v1_ne555_delta.py hardware/tests/test_v1_ne555_delta.py
git commit -m "test(hw): define V1 NE555 electrical delta"
```

### Task 2: Deterministic V1 and timer schematic composition

**Files:**
- Create: `hardware/tools/create_v1_readable_ne555_schematic.py`
- Create: `hardware/tests/test_create_v1_readable_ne555_schematic.py`
- Reuse: `hardware/tools/kicad_schematic_geometry.py`
- Reuse: `hardware/tools/create_visible_wire_schematic.py`

**Interfaces:**
- Consumes: V1 `.kicad_sch`, V2 donor `.kicad_sch`, timer `.net`, and exported V1 XML.
- Produces: `compose_source(v1_text: str, donor_text: str, timer_refs: frozenset[str]) -> str`, `build(inputs: BuildInputs) -> BuildReport`, and the copied `.kicad_sch`.

- [ ] **Step 1: Write failing composition tests**

```python
class V1ReadableNE555ComposerTests(unittest.TestCase):
    def test_imports_only_approved_timer_symbols(self):
        rendered = compose_source(self.v1_fixture(), self.donor_fixture(), EXPECTED_TIMER_REFS)
        self.assertEqual(component_refs(rendered), V1_REFS | EXPECTED_TIMER_REFS)

    def test_removes_no_connects_from_timer_gpio_pins(self):
        rendered = compose_source(self.v1_fixture(), self.donor_fixture(), EXPECTED_TIMER_REFS)
        self.assertFalse(no_connect_at_pin(rendered, "U1", "J1_20"))
        self.assertFalse(no_connect_at_pin(rendered, "U1", "J2_10"))
        self.assertFalse(no_connect_at_pin(rendered, "U1", "J2_9"))

    def test_generation_is_byte_deterministic(self):
        first, first_report = self.build_fixture()
        second, second_report = self.build_fixture()
        self.assertEqual(first, second)
        self.assertEqual(first_report, second_report)
```

- [ ] **Step 2: Run focused tests and confirm the missing composer failure**

Run: `python -m unittest hardware.tests.test_create_v1_readable_ne555_schematic -v`

Expected: FAIL because the V1 composer module does not exist.

- [ ] **Step 3: Implement deterministic donor extraction and UUID remapping**

Parse both schematics with `parse_document()`. Copy only approved placed symbols and their referenced `lib_symbols` definitions. Remap imported UUIDs with a fixed UUIDv5 namespace, rewrite instance paths for `Laser Controller_v1_readable_ne555`, remove the three obsolete MCU `no_connect` markers, and remove source images and stale explanatory text that obscure the circuit.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest hardware.tests.test_create_v1_readable_ne555_schematic -v`

Expected: PASS.

- [ ] **Step 5: Commit deterministic composition**

```bash
git add hardware/tools/create_v1_readable_ne555_schematic.py hardware/tests/test_create_v1_readable_ne555_schematic.py
git commit -m "feat(hw): compose V1 schematic with NE555 blocks"
```

### Task 3: Functional placement and collision-aware visible routing

**Files:**
- Modify: `hardware/tools/create_v1_readable_ne555_schematic.py`
- Modify: `hardware/tests/test_create_v1_readable_ne555_schematic.py`
- Modify: `hardware/tests/check_schematic_presentation.py`
- Modify: `hardware/tests/test_schematic_presentation.py`

**Interfaces:**
- Consumes: composed symbol set and authoritative candidate net membership.
- Produces: `place_functional_regions(document: Document) -> PlacementReport`, `route_visible_nets(document: Document, nets: NetMap) -> RoutingReport`, and presentation profile `v1-readable-ne555`.

- [ ] **Step 1: Write failing placement and collision tests**

```python
def test_places_five_regions_in_signal_flow_order(self):
    rendered, report = self.build_fixture()
    self.assertEqual(set(report.regions), {"power", "io", "analog", "rgb", "safety"})
    self.assertTrue(report.left_to_right("U1", "U2", "U12", "U13"))
    self.assertTrue(report.left_to_right("U1", "U_WD1", "J_SSR1"))

def test_routes_without_drawing_collisions(self):
    rendered, _ = self.build_fixture()
    objects = parse_root_objects(rendered)
    check_wire_symbol_collisions(objects)
    check_field_wire_collisions(objects)
    check_field_symbol_collisions(objects)
    check_visible_text_collisions(objects)
```

- [ ] **Step 2: Run focused tests and verify the expected placement/profile failures**

Run: `python -m unittest hardware.tests.test_create_v1_readable_ne555_schematic hardware.tests.test_schematic_presentation -v`

Expected: FAIL because the placement, routing, and V1 presentation profile are absent.

- [ ] **Step 3: Implement explicit functional placement**

Define a 1.27 mm grid-aligned placement map for the original 58 components and imported timer parts. Use one landscape sheet large enough to preserve normal text sizes. Put power above, returns below, inputs left, processors center, and outputs right. Normalize visible Reference and Value fields after placement.

- [ ] **Step 4: Implement collision-aware routing using existing primitives**

Reuse `route_tree()`, `_detour_route()`, `_normalize_wires()`, junction creation, stable UUID generation, and hidden single-label naming from `create_visible_wire_schematic.py`. Add symbol, field, and visible-text bounding boxes to the blocked geometry so route candidates cannot cross them. Reserve region-edge lanes for long nets and keep separate nets one grid step apart.

- [ ] **Step 5: Add the `v1-readable-ne555` presentation profile**

Extend `check_schematic_presentation.py` with the new page rule, five region membership sets, required left-to-right chains, and collision checks. Preserve existing `canonical` and `visible-copy` behavior.

- [ ] **Step 6: Run focused layout tests**

Run: `python -m unittest hardware.tests.test_create_v1_readable_ne555_schematic hardware.tests.test_schematic_presentation hardware.tests.test_visible_connectivity -v`

Expected: PASS.

- [ ] **Step 7: Commit layout and routing**

```bash
git add hardware/tools/create_v1_readable_ne555_schematic.py hardware/tests/test_create_v1_readable_ne555_schematic.py hardware/tests/check_schematic_presentation.py hardware/tests/test_schematic_presentation.py
git commit -m "feat(hw): route readable V1 schematic"
```

### Task 4: Generate KiCad 10 artifacts and verify electrical identity

**Files:**
- Create: `hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch`
- Create: `hardware/snapshots/2026-09-16-v1-readable-ne555/GalvOS_V1_Readable_NE555_Schematic.pdf`
- Create: `hardware/reviews/2026-09-16-v1-readable-ne555.md`

**Interfaces:**
- Consumes: completed generator and all verification gates.
- Produces: final schematic, PDF, and reproducible evidence report.

- [ ] **Step 1: Record immutable source hashes and export baseline XML**

```bash
proof_dir=$(mktemp -d /tmp/galvos-v1-readable-ne555.XXXXXX)
sha256sum 'hardware/schematics/Laser Controller_v1_no_buck_converter.kicad_sch' > "$proof_dir/source.sha256"
kicad-cli sch export netlist --format kicadxml -o "$proof_dir/v1.xml" \
  'hardware/schematics/Laser Controller_v1_no_buck_converter.kicad_sch'
```

- [ ] **Step 2: Generate twice and compare byte output**

Run the generator once to the required snapshot path and once to `$proof_dir/second.kicad_sch`, then run `cmp` on the two outputs.

Expected: `cmp` exits 0.

- [ ] **Step 3: Export the candidate netlist and run electrical gates**

```bash
kicad-cli sch export netlist --format kicadxml -o "$proof_dir/candidate.xml" \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch'
python hardware/tests/check_v1_ne555_delta.py \
  "$proof_dir/v1.xml" "$proof_dir/candidate.xml" \
  'hardware/schematics/KiCad NetList - Laser Controller.net'
python hardware/tests/check_visible_connectivity.py \
  "$proof_dir/candidate.xml" \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch'
```

Expected: both gates report PASS.

- [ ] **Step 4: Run presentation, full unit suite, and KiCad ERC**

```bash
python hardware/tests/check_schematic_presentation.py \
  --profile v1-readable-ne555 --block all \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch'
python -m unittest discover -s hardware/tests -p 'test_*.py'
kicad-cli sch erc --format json --severity-all --exit-code-violations \
  -o "$proof_dir/erc.json" \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch'
```

Expected: presentation and tests PASS; ERC exits 0 with zero violations.

- [ ] **Step 5: Export and inspect the PDF**

```bash
kicad-cli sch export pdf \
  -o 'hardware/snapshots/2026-09-16-v1-readable-ne555/GalvOS_V1_Readable_NE555_Schematic.pdf' \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/Laser Controller_v1_readable_ne555.kicad_sch'
pdftoppm -png -r 240 -singlefile \
  'hardware/snapshots/2026-09-16-v1-readable-ne555/GalvOS_V1_Readable_NE555_Schematic.pdf' \
  "$proof_dir/full"
```

Inspect the full page and detailed crops for all five regions. Any unreadable field, crossing through a symbol/text object, ambiguous junction, clipped item, or incorrect timer text returns to Task 3.

- [ ] **Step 6: Write the evidence report and recheck source immutability**

Record exact hashes, component/net counts, timer delta, routing statistics, ERC result, test count, PDF dimensions, inspection findings, commands, and engineering-only limitations. Re-run the source SHA-256 command and compare it with `source.sha256`.

- [ ] **Step 7: Commit final artifacts and evidence**

```bash
git add hardware/snapshots/2026-09-16-v1-readable-ne555 hardware/reviews/2026-09-16-v1-readable-ne555.md
git commit -m "feat(hw): add readable V1 NE555 schematic copy"
```

### Task 5: Final independent verification

**Files:**
- Verify only: all files from Tasks 1 through 4

**Interfaces:**
- Consumes: committed implementation and artifacts.
- Produces: fresh completion evidence without changing scope.

- [ ] **Step 1: Run `git diff --check` and inspect repository status**

Expected: no whitespace errors; unrelated pre-existing untracked files remain untouched.

- [ ] **Step 2: Repeat the complete Task 4 verification from committed files**

Expected: deterministic comparison, delta gate, visible connectivity, presentation, unit tests, ERC, PDF export, and immutable source hash all pass.

- [ ] **Step 3: Compare implementation against every specification acceptance condition**

Expected: every condition has direct evidence in the review; otherwise continue work without claiming completion.
