# Phase 3: Collision Detection

## Overview

Super Uwol uses two collision systems:
1. **Tile collision** — Player vs level geometry (platforms, walls, floors)
2. **Sprite collision** — Player vs enemies (bounding box overlap)

Plus a third interaction type:
3. **Tile pickup** — Player position triggers coin/item collection from the tile map

## Tile Map

The room tile map lives in RAM at **$0382**, stored as a flat array indexed by `(row * 16 + column)`. Each byte encodes:

- **High nibble** (bits 7-4): Entity/owner index (which entity placed it, for coin tracking)
- **Low nibble** (bits 3-0): Tile type

### Tile Types

| Type | Name | Behavior |
|------|------|----------|
| 0 | Empty | No collision |
| 1 | Coin | Collectible — picked up on contact, awards 25 points |
| 2 | Platform edge | One-way platform — sets $70 (can-jump flag) when standing on it |
| 3 | Enemy item | Deactivates entity, sets timer $B8,Y = $18 |
| 4-5 | One-way solid | Blocks from above (landing), pass-through from below |
| 6 | Full solid | Blocks from all directions (walls, floors, ceilings) |

### One-Way Platform Logic

Types 4-5 are pass-through platforms: the player can jump through them from below (upward collision checks only test for type 6), but landing on them from above triggers a floor collision (downward checks test for type >= 4). This is a classic single-screen platformer pattern.

## Tile Collision — Y Axis ($ABCC-$AD1C)

### Pixel-to-Tile Conversion

```
tile_col = pixel_X >> 4          // $6C
tile_col_right = (pixel_X + 7) >> 4  // $6E (right edge, player is 8px wide)
```

The collision checks BOTH the left-edge column and right-edge column to handle the player straddling two tiles.

### Tile Lookup Formula

```
tile_addr = $0382 + (tile_row * 16) + tile_col
tile_type = RAM[tile_addr] & $0F
```

The row is multiplied by 16 via sub_CCB1 (ASL×4), then column added, then base $0382 (via adding $03 to high byte and using Y=$82 offset).

### Upward Collision (Ceiling Bonk) — $ABEC-$AC62

Triggered when Y velocity < 0 (moving up):

```
tile_row = pixel_Y >> 4       // top of sprite
Check tile at (tile_row, tile_col_left)  AND (tile_row, tile_col_right)
If either tile type == 6 (full solid):
    y_velocity = 0            // stop upward movement
    pixel_Y = (tile_row + 1) << 4  // snap to tile boundary below
```

Only type 6 (full solid) blocks upward movement. One-way platforms (4-5) are transparent from below.

### Downward Collision (Landing) — $AC65-$AD07

Triggered when Y velocity >= 1 (moving down):

```
foot_row = (pixel_Y + 15) >> 4   // bottom of sprite (16px tall)
sub_pixel = (pixel_Y - 1) & $0F
If sub_pixel >= 8:               // haven't crossed tile boundary enough
    skip collision check

Check tile at (foot_row, tile_col_left) AND (foot_row, tile_col_right)
If either tile type >= 4 (solid/one-way):
    y_velocity = 0
    pixel_Y = (foot_row - 1) << 4   // snap to top of platform
```

After landing, also checks: if either foot tile is type 2, set `$70 = 1` (can-jump-from-air flag, enables edge-jumping).

### On-Ground Check ($AD1E-$AD80)

Runs every frame to update `$4B` (on-ground flag):

```
below_row = (pixel_Y + 16) >> 4   // one tile below feet
Check tile at (below_row, tile_col_left) AND (below_row, tile_col_right)
$4B = (either tile type >= 4) ? 1 : 0
```

This flag is required for jump initiation.

## Tile Collision — X Axis ($AEEE-$AFB2)

Runs after horizontal position update. Skipped if X velocity is zero.

### Moving Right (X velocity > 0)

```
leading_col = (pixel_X + 7) >> 4     // right edge
wall_pixel = (leading_col - 1) << 4 + 8  // snap position
Check tile at (tile_row, leading_col) AND (tile_row_bottom, leading_col)
If solid: push player left to wall_pixel, zero X velocity
```

### Moving Left (X velocity < 0)

```
leading_col = pixel_X >> 4           // left edge
wall_pixel = (leading_col + 1) << 4  // snap position
Check tile at (tile_row, leading_col) AND (tile_row_bottom, leading_col)
If solid: push player right to wall_pixel, zero X velocity
```

Both check two rows (current tile row and the row below) to handle vertical tile boundaries.

## Sprite Collision — Player vs Enemy (sub_8D81 at $8D81)

### Bounding Box Check

The collision function takes 4 coordinates from the data stack:

```
Input on stack: [entity1_Y, entity1_X, entity2_Y, entity2_X]
```

Bounding box dimensions:
- **Width**: 12 pixels (checked with `+ $0C` offset)
- **Height**: 12 pixels effective (with 4px top margin via `+ $04`)

The check is AABB overlap:
```
overlap = (e1_Y + 4 < e2_Y + 12) && (e1_Y + 12 > e2_Y) &&
          (e1_X < e2_X + 12) && (e1_X + 12 > e2_X)
```

Returns: A = 1 (collision) or A = 0 (no collision)

### Collision Flow ($BE56-$BFA8)

For each enemy (entities 0-2 via `$2F` index):

1. Skip if player is invincible ($50 != 0) or dead ($51 != 0)
2. Push player position ($4D, $4E) and enemy position ($0076,Y / $007A,Y) onto data stack
3. Call sub_8D81 for bounding box check
4. If overlap detected:
   - Compute X/Y relative positions and velocities
   - Apply collision response (bounce physics)
   - Call sub_AAEF for damage handling

### Collision Response ($BE94-$BF9B)

On collision, the game computes bounce physics:
- X velocity ($43/$44) set based on relative X position (bounce away from enemy)
- Y velocity ($45/$46) set based on relative Y position (bounce upward)
- Sound effect 4 played (hit sound)
- Player given upward velocity (bounce)

### Damage System (sub_AAEF at $AAEF)

Two-hit system:

| State | $4F | $50 | $51 | Result |
|-------|-----|-----|-----|--------|
| Normal | 0 | 0 | 0 | Can be hit |
| First hit | $10 | $64 (100 frames) | 0 | Invincible, respawn enemy |
| Second hit | $10 | 0 | 1 | Dead, lose life ($04EA -= 1) |

- **First hit**: Sets invincibility timer ($50 = 100 frames ≈ 1.67 sec at 60fps)
- **Second hit** (while $4F still set): Player dies, life decremented
- During invincibility ($50 > 0): collision checks skipped entirely

Player 2 uses mirrored variables: $62/$63/$64 and $04EB.

## Coin Collection ($AFFA-$B048)

After position update, the player's tile position is checked:

```
tile = RAM[$0382 + (tile_row * 16) + tile_col]
if (tile & $0F) == 1:    // coin tile
    RAM[$0382 + offset] = 0   // remove coin from map
    play_sound(3)
    award_points(25)          // $19 = 25 decimal
    $C6 += 1                  // track coins collected
```

When all coins in a room are collected ($C6 == 0 after entity update), the room is complete.

## Key Code Locations

| Address | Description |
|---------|-------------|
| $ABCC-$ABD2 | Pixel-to-tile conversion (Y axis) |
| $ABEC-$AC62 | Upward collision (ceiling check, type 6 only) |
| $AC65-$AD07 | Downward collision (landing check, type >= 4) |
| $AD1E-$AD80 | On-ground flag update |
| $AEEE-$AFB2 | X-axis wall collision |
| $AFFA-$B048 | Coin pickup (tile type 1) |
| $B04B-$B0B7 | Enemy item pickup (tile type 3) |
| $BE56-$BFA8 | Player-vs-enemy collision (P1) |
| $BFC0-$C118 | Player-vs-enemy collision (P2) |
| $8D81-$8DEF | Bounding box overlap test (12×12px) |
| $AAEF-$AB1B | Damage handler (2-hit system, P1) |
| $AB1E-$AB4C | Damage handler (P2) |
