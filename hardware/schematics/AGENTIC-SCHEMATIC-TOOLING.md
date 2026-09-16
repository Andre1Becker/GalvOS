# Agentic schematic tooling

## Target format

The canonical GalvOS schematic is a **KiCad 10** schematic. Preserve KiCad 10
compatibility and treat the native `.kicad_sch` file as the source of truth.

## Preferred tool

Use [`kicad-sch-api`](https://github.com/circuit-synth/kicad-sch-api) as the
preferred basis for agentic schematic placement and connection routing. It is
the closest fit for this project because it provides native schematic-file
editing, connectivity analysis, component bounds, and orthogonal Manhattan
wire routing with basic obstacle avoidance. Its MCP server is the preferred
interface when an agent needs direct schematic tools.

The project currently advertises tested support for KiCad 7 and 8. Do not
assume that this guarantees KiCad 10 compatibility. Before using it on the
canonical schematic:

1. Work on a disposable copy.
2. Perform a no-op load/save round trip and inspect the complete diff.
3. Open or render the result with the installed KiCad 10 release.
4. Run KiCad 10 ERC and the repository's schematic-preservation checks.
5. Adopt the generated file only if electrical content, UUIDs, hierarchy,
   formatting needed by KiCad, and drawing presentation are preserved.

If that validation fails, use KiCad's official KiCad 10 IPC API through
`kicad-python` for mutations and implement the same placement and routing
policy at that layer. The official API is the compatibility fallback, but it
does not by itself provide a human-readable schematic layout algorithm.

## Drawing policy

Agentic schematic edits must optimize human readability as well as electrical
connectivity:

- arrange functional blocks before routing;
- keep the main signal flow left to right;
- present supplies above circuits and returns below them;
- use only horizontal and vertical wire segments on the KiCad grid;
- keep local connections short and avoid wire crossings;
- use exact-name net labels between functional blocks instead of long wires;
- use buses and hierarchical labels when they make repeated signals clearer;
- run ERC and visually inspect a KiCad 10 render after material changes.

`kicad-skip` is suitable for inspecting or making targeted changes to an
existing schematic, but it is not the preferred routing engine. SKiDL is
useful for describing electrical connectivity in code, but it is not the
source of truth for the human-readable graphical schematic.
