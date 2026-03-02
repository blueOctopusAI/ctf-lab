# Phase 4: Level Data Encoding

## Overview

Super Uwol stores level data as compact 2-bit tile arrays. Each room is a 16×12 tile grid (192 tiles) packed into 48 bytes. Entity positions and enemy behaviors are stored in separate tables.

## Room Numbering

```
room_number = floor * 16 + room_within_floor
floor       = room_number >> 4    (0-3)
room_variant = room_number & 3    (affects door graphics)
```

55 valid rooms: $00-$36 across 4 floors (14-16 per floor).

## Data Tables

| Table | Address | Per-Room | Total | Content |
|-------|---------|----------|-------|---------|
| Room geometry | $EBFE | 48 bytes | ~2640 | 2-bit tile subtypes |
| Entity positions | $F64E | 16 bytes | ~880 | Tile offsets for player + 13 entities |
| Enemy behaviors | $F9BE | 12 bytes | ~660 | 3 enemies × 4 bytes each |
| Palette pointers | $E4B1 | 2 bytes | 8 | 4 floor palette pointers |
| Room visit flags | $04A2 | 1 byte | — | RAM; tracks which rooms have been cleared |

## Room Geometry Encoding (sub_900A at $900A)

### Address Calculation

```
data_addr = $EBFE + room_number * 48
```

Computed in the ROM as: `room * 32 + $EBFE + room * 16` (using sub_CCB1 for the `*16` multiplication).

### 2-Bit Tile Packing

Each byte stores 4 tiles, **low bits first**:

```
byte = (tile3 << 6) | (tile2 << 4) | (tile1 << 2) | tile0

Read order: bits[1:0], bits[3:2], bits[5:4], bits[7:6]
```

4 tiles/byte × 48 bytes = 192 tiles = 16 columns × 12 rows.

### Tile Subtypes

| Subtype | Bits | Tile Value | Collision | Description |
|---------|------|------------|-----------|-------------|
| 0 | 00 | 0 | None | Empty space |
| 1 | 01 | 2 | One-way + $70 flag | Platform edge (enables edge-jumping) |
| 2 | 10 | 4 | One-way from above | One-way solid platform |
| 3 | 11 | 6 | Full solid | Walls, floors, ceilings |

The tile value stored is `subtype * 2` (ASL A at $910F).

### Tile Graphics ($9114-$916B)

After storing the collision value, each non-empty tile gets a graphic drawn:

| Subtype | Graphic | Context |
|---------|---------|---------|
| 0 | (none) | Skipped |
| 1 | $07 | Coin/platform sprite |
| 2 | $06 | Solid block sprite |
| 3 | Context-dependent | Row 0: variant + $0C (top door) |
| | | Row 11: variant + $08 (bottom door) |
| | | Mid + left wall: variant + $18 or $1C |

The variant (`room_number & 3`) selects different visual themes per floor section.

## Entity Position Table

### Address Calculation

```
entity_addr = $F64E + room_number * 16
```

Computed as: `room * 16 + $F64E` (sub_CCB1 then add base).

### Format

16 bytes per room:

| Offset | Entity | Purpose |
|--------|--------|---------|
| 0 | Player | Start position (tile offset 0-191) |
| 1-3 | Enemies 1-3 | Enemy spawn positions |
| 4-13 | Items 4-13 | Coin/item positions |
| 14-15 | (padding) | Unused (always $00) |

Each byte is a **tile map offset** (0 = unused, 1-191 = position). Convert to row/col:

```
row = offset / 16
col = offset % 16
```

### Entity Placement in Tile Map (sub_C120)

After room geometry loads, sub_C120 iterates entities 13→1 and writes each into the collision tile map at $0382:

```
tile_map[entity_pos] = (entity_index << 4) | 0x03
```

- **Low nibble**: tile type 3 (collectible item)
- **High nibble**: entity index (used to track which entity to deactivate on collection)
- **$C6**: coin counter, incremented for each placed entity

Room completion: when $C6 reaches 0 (all entities collected), the room is cleared.

## Enemy Behavior Table (sub_B7A0 at $B7A0)

### Address Calculation

```
enemy_addr = $F9BE + room_number * 12
```

Computed as: `room * 4 + $F9BE + room * 8` (sub_CC98 for `*4`, sub_CCA3 for `*8`).

### Format

12 bytes per room = 3 enemies × 4 bytes:

```
[enemy_type, param1, param2, param3]
```

| Type | Name | Params |
|------|------|--------|
| 0 | None/inactive | — |
| 1 | Horizontal patrol | Patrol boundaries, speed |
| 2 | Vertical patrol | Patrol boundaries, speed |
| 3 | Diagonal | Movement pattern, speed |
| 4 | Chaser/complex | Extended parameters |

Enemies are assigned to entity indices 1-3 and get AI behaviors from sub_BADB.

## Room Loading Call Chain

```
sub_C471 (room init, called from main loop)
  ├─ sub_8E03     — Clear tile map / prepare PPU
  ├─ sub_8271     — Load palette (pointer from $E4B1 table)
  ├─ sub_900A     — Decode room geometry (48 bytes → 192 tiles)
  │    └─ sub_8EE5 — Render each tile to PPU nametable
  ├─ sub_B7A0     — Spawn enemies (behavior data from $F9BE)
  ├─ sub_C120     — Place entity items in tile map (positions from $F64E)
  ├─ sub_AA74     — Initialize player position
  ├─ sub_A978     — Setup HUD elements
  └─ sub_A653     — Draw HUD (score, lives, timer)
```

## Example: Room $00 (Floor 0, Room 0)

```
################   Row 0: ceiling (all solid)
........@.......   Row 1: player start at col 8
...E........E...   Row 2: enemies at cols 3, 12
....E......o....   Row 3: enemy at col 4, coin at col 11
..###o....o###..   Row 4: platforms with coins
................   Row 5: empty
.....o....o.....   Row 6: floating coins
...oo#....#oo...   Row 7: coins around solid blocks
..#--#....#--#..   Row 8: one-way platforms between walls
................   Row 9: empty
#..............#   Row 10: side walls
#######..#######   Row 11: floor with 2-tile gap
```

- 12 collectible entities (3 enemies + 9 coins)
- Symmetric layout — classic single-screen platformer design
- Floor gap at (11, 7-8) leads to next room below

## Room Statistics

| Floor | Rooms | Avg Enemies | Avg Coins | Avg Solid% |
|-------|-------|-------------|-----------|------------|
| 0 | 16 | 3.0 | 4.8 | 22.2% |
| 1 | 16 | 2.9 | 4.3 | 21.6% |
| 2 | 16 | 2.8 | 4.1 | 23.4% |
| 3 | 7 | 3.0 | 5.4 | 22.3% |

## Key Code Locations

| Address | Description |
|---------|-------------|
| $900A-$9190 | Room geometry decoder (2-bit tile loop) |
| $9193-$9454 | Post-decode: PPU nametable rendering |
| $C120-$C199 | Entity placement (coins/items into tile map) |
| $B7A0-$BAB4 | Enemy spawning (behavior data loading) |
| $8EE5 | Tile graphics renderer (writes to PPU) |
| $EBFE | Room geometry data start (48 bytes/room) |
| $F64E | Entity position table (16 bytes/room) |
| $F9BE | Enemy behavior table (12 bytes/room) |
| $E4B1 | Floor palette pointer table (4 × 2 bytes) |
