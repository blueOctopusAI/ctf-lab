# Phase 1: ROM Structure Mapping

## ROM Layout

| Section | Size | Content |
|---------|------|---------|
| iNES Header | 16 bytes | Magic `NES\x1a`, mapper 0 (NROM), horizontal mirroring |
| PRG-ROM | 32,768 bytes | Code + data, mapped to $8000-$FFFF |
| CHR-ROM | 8,192 bytes | Graphics tiles (128 sprites) |

## Interrupt Vectors ($FFFA-$FFFF)

| Vector | Address | Handler |
|--------|---------|---------|
| NMI | $80C5 | Rendering pipeline (60Hz) |
| RESET | $8000 | Initialization |
| IRQ | $8256 | Unused (RTI) |

## Disassembly Stats

- **17,260 bytes** code (52.7%)
- **15,508 bytes** data (47.3%)
- **8,523** instructions
- **129** subroutines
- **903** labels

## Reset Handler ($8000-$80C2)

Standard NES initialization sequence:

1. `SEI` — disable interrupts
2. `LDX #$FF; TXS` — initialize stack pointer
3. Disable PPU rendering (`STX $2001`)
4. Wait for 2 VBlanks (PPU stabilization)
5. Fill palette with color $0F (black): 32 bytes to $2007
6. Clear nametables: 4096 bytes of zeros to $2007
7. Clear RAM: zero $0000-$07FF
8. Initialize subsystems via JSR calls
9. Enable NMI + set background pattern table (`STA $2000`)

## NMI Handler ($80C5-$8255) — The Rendering Pipeline

Fires every VBlank (~60Hz NTSC). Handles all PPU updates within the ~2273-cycle VBlank window:

1. **OAM DMA** ($80CB): Write $02 to $4014 — transfers 256 bytes of sprite data to PPU
2. **Palette update** ($80D1-$8109): If `$06` (dirty flag) is set, streams palette data from pointers `$07/$08` (BG) and `$09/$0A` (sprites) to PPUADDR $3F00
3. **VRAM buffer streaming** ($8110-$81BC): Processes a command buffer pointed to by `$04/$05`. Commands encode: length, PPU address, data bytes, increment direction. Handles both horizontal and vertical VRAM writes.
4. **Scroll reset** ($81BD-$81D2): Writes `$0B`/`$0C` (scroll X/Y) to PPUSCROLL, reconfigures PPUCTRL from shadow register `$15`
5. **PPUMASK restore** ($81D3): Restores rendering flags from shadow register `$17`
6. **Frame counter** ($81D6-$81FD): Increments `$01` (frame counter), computes `$02 = frame % 6` (animation sub-counter), toggles `$28` (even/odd frame flag)
7. **Controller reading** ($81FE-$8255): Calls sub_84C2 for each player slot, stores results in `$0F`/`$10`, computes edge-detection in `$13`/`$14`

After NMI returns, the main thread resumes game logic (synchronized by checking `$00` vblank flag).

## Controller Read Routine (sub_84C2 at $84C2)

Reads NES controller with **3-read voting** for debounce:

```
Strobe: write $01 then $00 to $4016
Read 8 bits: LDA $4016,Y; LSR A; ROR $result
Repeat 3 times, take 2-of-3 majority vote
```

**Bit mapping** (ROR shifts first-read into bit 0):

| Bit | Mask | Button |
|-----|------|--------|
| 0 | $01 | A |
| 1 | $02 | B |
| 2 | $04 | Select |
| 3 | $08 | Start |
| 4 | $10 | Up |
| 5 | $20 | Down |
| 6 | $40 | Left |
| 7 | $80 | Right |

Results stored in: `$0F`/`$10` (current), `$11`/`$12` (previous), `$13`/`$14` (newly pressed edges).

The game loop copies these to `$31` (P1) and `$32` (P2) at $C50D-$C517.

## Game Architecture

### Boot Sequence

```
RESET ($8000)
  └─ Init hardware, clear RAM
  └─ JSR sub_CB33 — Main game entry
       ├─ Title screen / menu
       └─ Room loop:
            ├─ JSR sub_900A — Load room data
            ├─ JSR sub_B7A0 — Spawn enemies
            ├─ JSR sub_A653 — Draw HUD
            └─ Per-frame loop (loc_C508):
                 ├─ Read controllers → $31/$32
                 ├─ Handle pause ($0494/$0495)
                 ├─ Countdown timer ($3E → $0493)
                 ├─ JSR sub_C19A — Entity update (all entities)
                 ├─ JSR sub_C3A0 — Door/exit checks
                 └─ Check death/room complete → transition
```

### Entity Update (sub_C19A at $C19A)

Iterates entities 0-12 (`$2F` = entity index). For each active entity (`$00AB,Y != 0`):

1. Unpack position from entity table (high nibble = Y, low nibble shifted = X)
2. Look up animation frame from table at $EA7F (6-frame cycle)
3. Call entity-specific update routine
4. Render sprite

Entity 0 = player 1 (calls sub_C63B → sub_AB4D for physics).

## Key Zero-Page Variables

| Addr | Name | Description |
|------|------|-------------|
| $00 | vblank_flag | Set by NMI, cleared by main thread |
| $01 | frame_counter | Increments every NMI |
| $02 | anim_subcounter | frame_counter % 6 |
| $04/$05 | vram_buf_ptr | VRAM update command buffer pointer |
| $06 | palette_dirty | Triggers palette DMA in NMI |
| $0B/$0C | scroll_x/y | Background scroll position |
| $15 | ppuctrl_shadow | Shadow register for $2000 |
| $17 | ppumask_shadow | Shadow register for $2001 |
| $28 | frame_toggle | Alternates 0/1 each frame |
| $29 | game_frame | Game-logic frame counter |
| $2E | eff_controller | Effective input for current entity |
| $2F | entity_index | Current entity being updated (0-12) |
| $31/$32 | p1/p2_input | Controller state for each player |
| $C5 | anim_frame | Animation frame index (0-5) |
| $C7/$C8 | entity_tbl_ptr | Pointer to entity position table |
| $CC/$CD | soft_stack_ptr | Software data stack pointer |

## Key RAM Variables

| Addr | Description |
|------|-------------|
| $00AB-$00B7 | Entity active flags (13 entities) |
| $00B8-$00C4 | Entity timers |
| $0380 | Sprite counter (for OAM allocation) |
| $0492 | Game mode (1=1P, 2=coop, 3=2P versus) |
| $0493 | Room timer (counts down from 100) |
| $0494/$0495 | Pause state / debounce |
| $0496 | Frame result (death, room complete, etc.) |
| $0499 | Current room number |
| $049C | Room gameplay state (0=normal) |
| $04E4/$04E5 | Current entity X/Y pixel position |
| $04EA-$04ED | Per-player life counters |

## Software Stack

The game uses a software data stack at `$CC/$CD` (pointer) for arithmetic operations:

- **sub_CE38/CE3A**: Push 16-bit value (A=low, X=high)
- **sub_CE24**: Push 8-bit value
- **sub_CED1**: Pop 16-bit, subtract input, return result
- **loc_CC7A**: Pop/advance stack pointer

This stack is used extensively in physics calculations, coordinate conversions, and collision math.

## Coordinate Conversion Subroutines

| Routine | Operation | Used For |
|---------|-----------|----------|
| sub_CCB1 | Multiply A by 16 (ASL×4) → A:X | Pixel → sub-pixel position |
| sub_CCCC | Divide A:X by 16 (ROR×4, sign-extending) → A | Sub-pixel → pixel position |
| sub_CC98 | Multiply A by 4 (ASL×2) → A:X | Tile → sub-pixel? |
| sub_CCA3 | Multiply A by 8 (ASL×3) → A:X | Various coordinate math |
