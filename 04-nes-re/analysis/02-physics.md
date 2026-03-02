# Phase 2: Physics / Movement

## Coordinate System

16-bit fixed-point, **16 sub-units per pixel**:

- `sub_CCB1`: pixel → position (multiply by 16 via ASL×4)
- `sub_CCCC`: position → pixel (divide by 16 via ROR×4)

Position is stored as two bytes (low, high). High byte is the pixel value; low byte's top 4 bits are sub-pixel precision. Example: pixel 144 ($90) → position $0900.

## Player Variables (Zero Page)

| Addr | Type | Description |
|------|------|-------------|
| $3F/$40 | 16-bit pos | X position (sub-pixel units) |
| $41/$42 | 16-bit pos | Y position (sub-pixel units) |
| $43/$44 | 16-bit signed vel | X velocity (sub-pixel units/frame) |
| $45/$46 | 16-bit signed vel | Y velocity (sub-pixel units/frame) |
| $47 | byte | Facing direction (0=right, 8=left) |
| $48 | bool | Jump thrust active (0=no, 1=yes) |
| $49 | counter | Jump timer (0→15, increments each frame) |
| $4A | bool | Jump button latch (prevents re-trigger while held) |
| $4B | bool | On-ground flag (set by collision detection) |
| $4D | byte | X pixel position (derived from $3F/$40) |
| $4E | byte | Y pixel position (derived from $41/$42) |
| $50 | counter | Input lockout timer (counts down) |
| $51 | bool | Complete input disable (death/transition) |
| $6C | byte | Tile column (X pixel / 16) |
| $6D | byte | Tile row (Y pixel / 16) |
| $70 | bool | Can-jump flag (coyote time or platform edge) |

## Controls

| Button | Mask | Action |
|--------|------|--------|
| D-pad Right | $80 | Move right |
| D-pad Left | $40 | Move left |
| A button | $01 | Jump |
| Down / B | $20 / $02 | Enter door/exit |

## Physics Constants

| Constant | Sub-pixel units | Pixels | Real (60fps) |
|----------|----------------|--------|--------------|
| Gravity acceleration | +4/frame | +0.25 px/frame² | 900 px/sec² |
| Terminal velocity | +64/frame | +4 px/frame | 240 px/sec |
| Initial jump velocity | -16 ($FFF0) | -1 px/frame | 60 px/sec up |
| Max upward velocity | -64 ($FFC0) | -4 px/frame | 240 px/sec up |
| Horizontal acceleration | ±4/frame | ±0.25 px/frame² | 900 px/sec² |
| Max horizontal speed | ±32 | ±2 px/frame | 120 px/sec |
| Friction deceleration | ±4/frame | ±0.25 px/frame² | same as accel |
| Screen width (wrap) | 4096 ($1000) | 256 px | — |

## Gravity (sub_AB4D at $AB67)

Every frame:
```
if y_velocity < 64:
    y_velocity += 4      // gravity acceleration
else:
    y_velocity = 64       // terminal velocity cap

y_position += y_velocity  // integrate
```

Traced from $AB67-$AB97. The gravity acceleration and terminal velocity check use a 16-bit signed comparison pattern (CMP lo / LDA hi / SBC hi / BVC-EOR / BPL).

## Jump Mechanic ($AD82-$AE13)

### Initiation ($AD8B-$ADB7)

Triggered by A button ($01). Three conditions must be met:
1. `$4A == 0` — button wasn't already held (edge detection)
2. `$48 == 0` — not already in jump state (no double-jump)
3. `$4B == 1` OR `$70 != 0` — on ground OR coyote-time window

When all conditions pass:
```
$48 = 1           // enter jump state
$49 = 0           // reset thrust timer
play_sfx(2)       // jump sound effect
y_velocity = -16  // initial upward velocity ($FFF0)
```

### Sustained Thrust ($ADB9-$AE0B)

While `$48 == 1` (jump button held), thrust is applied each frame:
```
thrust = max(8 - (timer/4) - (timer/8), 1)
y_velocity -= thrust
if y_velocity < -64:
    y_velocity = -64   // cap upward speed
timer += 1
if timer == 16:
    $48 = 0            // thrust phase over
```

**Thrust curve** (sub-pixel units per frame):

| Frames | timer/4 | timer/8 | Thrust = 8 - t/4 - t/8 | Clamped |
|--------|---------|---------|------------------------|---------|
| 0-3 | 0 | 0 | 8 | 8 |
| 4-7 | 1 | 0 | 7 | 7 |
| 8-11 | 2 | 1 | 5 | 5 |
| 12-15 | 3 | 1 | 4 | 4 |

Total thrust over 16 frames: 4×8 + 4×7 + 4×5 + 4×4 = **96 sub-pixel units**

### Variable Height

Releasing A button immediately sets `$48 = 0`, stopping all thrust. This creates a **variable-height jump**: tap A for a short hop, hold A for a full jump. The gravity continues regardless, so early release means the arc peaks sooner and lower.

## Horizontal Movement ($AE1A-$AEB3)

### Acceleration ($AE1A-$AE69)

```
if left_pressed:
    facing = LEFT (8)
    if x_velocity >= -32:     // not at max left speed
        x_velocity -= 4       // accelerate left
elif right_pressed:
    facing = RIGHT (0)
    if x_velocity < 32:       // not at max right speed
        x_velocity += 4       // accelerate right
else:
    // friction
    if x_velocity >= 1:       // moving right
        x_velocity -= 4
        if x_velocity < 0: x_velocity = 0  // clamp
    elif x_velocity < 0:      // moving left
        x_velocity += 4
        if x_velocity > 0: x_velocity = 0  // clamp
```

### Position Integration ($AEB3-$AEBE)

```
x_position += x_velocity
```

### Screen-Edge Wrapping ($AEC0-$AEEC)

```
if x_position < 0:
    x_position += 4096    // wrap to right edge
if x_position >= 4096:
    x_position -= 4096    // wrap to left edge
```

The character wraps around the screen horizontally — walking off the left side appears on the right, and vice versa. Classic single-screen platformer behavior.

## Y Position Bounds ($AB99-$ABB7)

```
if y_position >= 0x0C01:    // ~192 pixels (below visible area)
    y_position = (240 - y_offset) * 16   // reset to bottom
    $4F = 16                              // some state flag
    call sub_AAEF                         // handle fall-off
```

## Physics Call Chain

```
sub_C19A (entity update loop)
  └─ sub_C63B (player-specific dispatcher, called for entity 0)
       └─ sub_AB4D (player physics, at $AB4D)
            ├─ Read controller → $2E
            ├─ Gravity + Y velocity + Y position ($AB67-$ABB7)
            ├─ Coordinate conversions ($ABBA-$ABD2)
            ├─ Tile collision detection ($ABD4-$AD1C)  [Phase 3]
            ├─ Jump initiation/thrust ($AD82-$AE13)
            ├─ Horizontal movement ($AE1A-$AEB3)
            ├─ X position + screen wrapping ($AEB3-$AEEC)
            └─ X collision detection ($AEEE-$AFB2)  [Phase 3]
```

## Key Code Locations

| Address | Description |
|---------|-------------|
| $AB4D | Player physics entry point |
| $AB67-$AB8C | Gravity + terminal velocity |
| $AB8C-$AB97 | Y position integration |
| $AB99-$ABB7 | Y bounds check / fall-off |
| $AD82-$AD88 | Jump button check (A button, $01) |
| $AD9F-$ADB7 | Jump initiation (set velocity -16, play SFX) |
| $ADB9-$AE13 | Jump thrust curve + timer |
| $AE1A-$AE69 | Horizontal acceleration (left/right/friction) |
| $AEB3-$AEBE | X position integration |
| $AEC0-$AEEC | Screen-edge wrapping |
