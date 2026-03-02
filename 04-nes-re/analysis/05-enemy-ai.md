# Phase 5: Enemy AI State Machines

## Overview

Super Uwol has two enemy systems:
1. **Patrol enemies** (entities 1-3): Bounce between fixed boundaries, loaded from per-room data
2. **Chaser** (entity 3): Tracks the nearest player, initialized at screen center

Entity update flows through sub_BADB ($BADB), which dispatches by entity index and type.

## Enemy Variables (Zero Page, indexed by Y = entity_index)

| Address | Description |
|---------|-------------|
| $0076,Y | X position (pixel) |
| $007A,Y | Y position (pixel) |
| $007E,Y | X patrol boundary A (pixel) |
| $0081,Y | Y patrol boundary A (pixel) |
| $0084,Y | X patrol boundary B (pixel) |
| $0087,Y | Y patrol boundary B (pixel) |
| $008A,Y | X velocity (signed byte) |
| $008D,Y | Y velocity (signed byte) |
| $0090,Y | Enemy type (behavior code) |
| $0094,Y | Animation frame index |
| $0097,Y | Direction flag |
| $009A,Y | Pause timer (counts down) |
| $009D,Y | Behavior counter |

## Enemy Data Format (sub_B7A0)

Per-room enemy table at **$F9BE** + room_number × 12. Three enemies × 4 bytes each:

```
[type, boundary_A, boundary_B, speed]
```

### Byte 0: Enemy Type ($0090,Y)

| Type | Name | Movement |
|------|------|----------|
| 0 | Inactive | No movement, skipped |
| 1-4 | Patrol | Linear bounce between boundaries |
| 8 | Zigzag | Alternating axis movement |

Types 1-4 all use identical movement code but different animation sprites (animation index = `(type - 1) * 2`).

### Bytes 1-2: Patrol Boundaries (Packed)

Each byte packs two pixel coordinates using nibbles:

```
byte & $F0 → X boundary (pixel, keeps high nibble)
byte << 4  → Y boundary (pixel, shifts low nibble up)
```

Byte 1 (boundary A): `$007E,Y = byte1 & $F0` / `$0081,Y = byte1 << 4`
Byte 2 (boundary B): `$0084,Y = byte2 & $F0` / `$0087,Y = byte2 << 4`

### Byte 3: Speed Parameter

Used with sub_8CFF to compute initial velocity from boundary distances:
```
x_vel = scale(boundary_B_X - boundary_A_X, speed)
y_vel = scale(boundary_B_Y - boundary_A_Y, speed)
```

The movement axis is determined by which boundaries differ — NOT by the type byte.

## Patrol Enemy Behavior ($BB0D-$BC08)

### Movement Loop

Each frame:

1. **Read position** — Load X ($0076,Y) and Y ($007A,Y)
2. **Integrate velocity** — Add $008A,Y to X via sub_CC62 (position integration), same for Y
3. **Boundary check X** — Compare position to $007E,Y and $0084,Y
4. **Boundary bounce** — If position == boundary: negate velocity (`EOR #$FF; ADC #$01`)
5. **Boundary check Y** — Same for $0081,Y and $0087,Y
6. **Render sprite** — Compute animation frame, push to rendering stack

### Velocity Negation Pattern

```asm
; Two's complement negate at $BBB3-$BBB6:
EOR #$FF        ; invert all bits
CLC
ADC #$01        ; add 1 = negate
```

This creates a ping-pong movement: enemy moves right until hitting boundary B, then reverses to move left until hitting boundary A, repeating forever.

### Timer State ($009A,Y)

When `$009A,Y != 0` and frame toggle (`$28`) is 0: skip movement update (pause state). The enemy freezes for the timer duration, creating intermittent movement patterns.

## Zigzag Enemy (Type 8, $B9AC-$BA98)

More complex than simple patrol:

1. **Read current velocity** → check sign bit (ASL A → carry)
2. **Decrement magnitude** — `velocity = abs(velocity) - 1` each frame
3. **Axis switch** — When velocity reaches 0:
   - If X velocity was active (non-zero): switch to Y axis
   - If Y velocity was active: switch to X axis
4. **Direction from boundaries** — Compare position to boundary midpoint:
   - Position > midpoint → velocity = $FC (-4, move toward boundary A)
   - Position < midpoint → velocity = $04 (+4, move toward boundary B)
5. **Set behavior counter** — $0097,Y = 1, $009D,Y = $0A (10 frames between axis switches)

This creates a serpentine/zigzag path: the enemy moves horizontally, pauses, moves vertically, pauses, etc., always moving toward the less-visited boundary.

## Chaser (Entity 3, $BC69-$BDFF)

Entity 3 is special — it's not loaded from the per-room enemy table but initialized by sub_BABA:

### Initialization (sub_BABA)

```
X position = $78 (120 pixels, screen center)
Y position = $58 (88 pixels, upper center)
X speed = $0780 (slow approach)
Y speed = $0580 (slow approach)
X/Y acceleration = 0
```

### Target Selection ($BC79-$BCF7)

| Mode | Target Logic |
|------|-------------|
| 1P ($0492 == 1) | Always tracks P1: $71=$4D, $72=$4E |
| Coop ($0492 == 2) | Tracks nearest player by distance comparison |
| 2P versus ($0492 == 3) | Alternates by room number parity |

In coop, if the target player is dead ($51) or invincible ($50), the chaser switches to the other player.

### Movement ($BCFB-$BDFF)

Smoother than patrol enemies — uses acceleration toward target:

1. Compare chaser position ($79) to target ($71/$72)
2. Accelerate toward target (not instant snap)
3. Speed stored in $A1-$A8 (X/Y velocity and acceleration)
4. Only active when room has enemies ($049F != 0)

### Rendering ($BC33-$BC66)

```
animation_frame = ($0094,Y + facing) * 2 + $EA6F
```

Uses the same animation table at $EA6F as patrol enemies, with facing direction added.

## Entity Dispatch (sub_BADB Entry)

```
$BADB: entity_index = 0        ; start with entity 0
$BADD: entity_index = A        ; or from caller
  if entity_index >= 4: RTS (only processes 0-3)
  if $0090,Y == 0: JMP skip (inactive entity)
  if entity_index >= 3: JMP chaser (entity 3)
  if paused ($0494): JMP render-only
  [movement update]
  [boundary checks]
  [render]
  entity_index -= 1
  if entity_index > 0: loop
```

## Example: Room $00 Enemies

From enemy data at $F9BE: `01 D3 23 01 | 02 39 C9 02 | 00 E9 E3 01`

| Enemy | Type | Boundary A | Boundary B | Speed | Movement |
|-------|------|-----------|-----------|-------|----------|
| 1 | 1 (patrol) | X=$D0 Y=$30 | X=$20 Y=$30 | 1 | Horizontal (Y same) |
| 2 | 2 (patrol) | X=$30 Y=$90 | X=$C0 Y=$90 | 2 | Horizontal (Y same) |
| 3 | 0 (none) | X=$E0 Y=$90 | X=$E0 Y=$30 | 1 | Inactive |

Enemy 1 patrols horizontally at Y=$30 (row 3) between X=$20-$D0 (columns 2-13).
Enemy 2 patrols horizontally at Y=$90 (row 9) between X=$30-$C0 (columns 3-12).
Enemy 3 is inactive — the chaser (entity 3) handles this room instead.

## Key Code Locations

| Address | Description |
|---------|-------------|
| $BADB-$BADD | Enemy update entry point |
| $BAE4-$BAF2 | Entity index dispatch (0-3 check) |
| $BAF7-$BC08 | Patrol enemy movement + boundary bounce |
| $BB0D-$BB24 | X position integration |
| $BB3C-$BB68 | Y position integration |
| $BB72-$BBB8 | X boundary check + velocity negate |
| $BBBB-$BC08 | Y boundary check + velocity negate |
| $BC33-$BC66 | Enemy sprite rendering |
| $BC69-$BDFF | Chaser (entity 3) — target selection + movement |
| $B949-$B9A9 | Type 1-4 spawn: animation setup + velocity init |
| $B9AC-$BA98 | Type 8 spawn: zigzag velocity setup |
| $BABA-$BADA | Chaser initialization (sub_BABA) |
| $B7A0-$BAB4 | Enemy spawn loop (reads $F9BE table) |
| $F9BE | Enemy behavior data table (12 bytes/room) |
