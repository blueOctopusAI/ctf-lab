# Challenge 4: NES Homebrew Reverse Engineering

**Source:** Super Uwol by The Mojon Twins (free NES homebrew, 40KB) | **Difficulty:** Capstone | **Approach:** AI-accelerated blind static analysis

## The Challenge

Reverse engineer the core subsystems of a NES platformer from a 40KB ROM: movement physics, collision detection, level data encoding, and enemy AI state machines.

No source code. No symbols. No community references until the verification phase.

**Thesis:** "I reverse engineered a platformer's physics, collision, level encoding, and enemy AI from raw 6502 assembly using AI — then verified against the open source."

## Results

**91% accuracy** — 32/35 findings exactly correct, 3 partial, 0 wrong.

| Subsystem | Grade | Key Finding |
|-----------|-------|-------------|
| ROM Structure | A | All vectors, NMI pipeline, controller read correctly mapped |
| Physics | A | All 9 constants matched exactly (gravity=4, terminal=64, etc.) |
| Collision | A- | Tile system decoded, one tile type misidentified (spike vs coin) |
| Level Encoding | A | 48-byte room format perfectly decoded, all 55 rooms rendered |
| Enemy AI | A- | Patrol bounce system correct, saw enemy misidentified as zigzag |

Every numeric constant extracted from the ROM matched the source code exactly. Errors were in behavioral interpretation, not value extraction.

## The Target

**Super Uwol** — A single-screen platformer where Uwol collects items, avoids enemies, and navigates through 55 pyramid rooms. Features variable-height jumping, enemy patrol patterns, a player-tracking chaser, and compact 2-bit level encoding.

- **Format:** NROM (mapper 0), 32KB PRG-ROM + 8KB CHR-ROM
- **Source:** [retrobrews/nes-games](https://github.com/retrobrews/nes-games) (free homebrew collection)
- **Verification:** [mojontwins/SuperUwol_NES](https://github.com/mojontwins/SuperUwol_NES) (open source, used ONLY in Phase 6)

## What We're Given

- `superuwol.nes` — 40KB NES ROM (not committed to repo)
- 6502 instruction set reference
- NES hardware documentation (PPU, APU, controller registers)

## The Process

### Phase 0: Custom Tooling

Built from scratch — no Ghidra, no IDA, no da65:

- **`extract_header.py`** — iNES header parser. Validates magic bytes, extracts mapper/mirroring/battery metadata, splits into PRG-ROM + CHR-ROM, reads interrupt vectors.

- **`disassemble.py`** — Pure-Python 6502 recursive descent disassembler (338 lines, zero dependencies). 151 official opcodes, 13 addressing modes. Traces from Reset/NMI/IRQ vectors, auto-labels subroutines, annotates hardware registers, separates code from data. Output: 12,283 lines, 129 subroutines, 903 labels.

### Phase 1: ROM Structure Mapping → [analysis/01-rom-structure.md](analysis/01-rom-structure.md)

Traced from Reset vector ($8000) through NMI handler ($80C5), mapped the 7-stage rendering pipeline, controller read routine with 3-read voting, entity update system (13 entities), and software data stack.

### Phase 2: Physics Engine → [analysis/02-physics.md](analysis/02-physics.md)

Extracted all physics constants from sub_AB4D: gravity (4 sub-px/frame), terminal velocity (64), jump velocity (-16 initial, -64 max), horizontal accel/friction (4), max speed (32), screen wrap (4096 sub-px). Built **`physics_sim.py`** — simulates jump arcs using extracted constants.

### Phase 3: Collision Detection → [analysis/03-collision.md](analysis/03-collision.md)

Decoded tile collision (Y-axis: ceiling type 6 only, floor type ≥4; X-axis: both edges checked), sprite collision (12×12 bounding box via sub_8D81), two-hit damage system (100 frames invincibility), and coin/item collection mechanics.

### Phase 4: Level Data Encoding → [analysis/04-level-encoding.md](analysis/04-level-encoding.md)

Decoded the room format: 48 bytes per room, 2 bits per tile, low bits first. 55 rooms across 4 palette groups. Entity positions in separate table (16 bytes/room). Built **`level_decoder.py`** — decodes any room to ASCII art from raw ROM bytes.

### Phase 5: Enemy AI → [analysis/05-enemy-ai.md](analysis/05-enemy-ai.md)

Mapped two enemy systems: patrol enemies (types 1-4, linear bounce between packed boundary coordinates) and the chaser (entity 3, tracks nearest player from screen center). Enemy data: 12 bytes/room = 3 enemies × 4 bytes. Built **`enemy_state.py`** — decodes enemy behaviors for all 55 rooms.

### Phase 6: Verification → [analysis/06-verification.md](analysis/06-verification.md)

Cross-referenced against the [open source](https://github.com/mojontwins/SuperUwol_NES). **91% exact accuracy.** Every physics constant matched. Errors were in interpreting tile type 1 (spike, not coin), jump thrust mechanism (constant 8/frame, not decreasing curve), and type 8 enemy behavior (saw, not zigzag).

## Key Skills Demonstrated

- Full NES ROM reverse engineering without symbols or documentation
- Custom 6502 disassembler from scratch (recursive descent, auto-labeling)
- Physics engine extraction with all 9 constants verified exact
- Data format RE: 2-bit packed level encoding, 55 rooms decoded
- Enemy AI pattern identification from raw assembly
- AI-accelerated binary analysis at real game scale (8,523 instructions)
- Rigorous verification with honest error reporting

## Structure

```
04-nes-re/
  README.md
  .gitignore                     # ROM, disassembly excluded
  analysis/
    01-rom-structure.md          # NMI, vectors, architecture
    02-physics.md                # Gravity, jump, movement constants
    03-collision.md              # Tile/sprite collision systems
    04-level-encoding.md         # 48-byte room format, 55 rooms
    05-enemy-ai.md               # Patrol, chaser, zigzag behaviors
    06-verification.md           # Scorecard vs open source (91%)
  solvers/
    extract_header.py            # iNES header parser
    disassemble.py               # 6502 recursive descent disassembler
    physics_sim.py               # Jump arc simulator from ROM constants
    level_decoder.py             # Room decoder → ASCII art
    enemy_state.py               # Enemy behavior decoder
```

## Run

```bash
# Parse ROM header
python3 solvers/extract_header.py superuwol.nes

# Full disassembly (12,283 lines → disasm.asm)
python3 solvers/disassemble.py superuwol.nes --output disasm.asm

# Physics simulation (jump arcs from ROM constants)
python3 solvers/physics_sim.py

# Decode all 55 rooms to ASCII art
python3 solvers/level_decoder.py superuwol.nes

# Decode specific room (hex)
python3 solvers/level_decoder.py superuwol.nes 00

# Enemy AI analysis for all rooms
python3 solvers/enemy_state.py superuwol.nes

# Enemy detail for specific room
python3 solvers/enemy_state.py superuwol.nes 03
```
