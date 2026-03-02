#!/usr/bin/env python3
"""
Phase 4: Super Uwol Level Decoder

Decodes room/level data from superuwol.nes (NROM, 32KB PRG + 8KB CHR).

ROOM DATA ENCODING (from sub_900A at $900A):
  Each room is a 16×12 tile grid (192 tiles), packed as 2-bit subtypes.
  4 tiles per byte (low bits first), 48 bytes per room.

  Data address:  $EBFE + room_number * 48
  Entity table:  $F64E + room_number * 16
  Enemy table:   $F9BE + room_number * 12
  Palette table: $E4B1 (4 two-byte pointers, indexed by room >> 4)

SUBTYPES (2 bits each):
  0 = empty       → tile value 0  (no collision)
  1 = platform    → tile value 2  (one-way + can-jump flag at $70)
  2 = one-way     → tile value 4  (blocks landing from above)
  3 = solid       → tile value 6  (full collision, walls/floor/ceiling)

ENTITY POSITIONS:
  16 bytes per room. Byte 0 = player start (tile offset).
  Bytes 1-13 = entity positions (tile map offset 0-191, or 0 if unused).
  Entities are placed as tile type 3 in the collision map with their
  index in the high nibble for tracking.

ENEMY BEHAVIOR (sub_B7A0 at $B7A0):
  12 bytes per room = 3 enemies × 4 bytes each.
  Format: [type, param1, param2, param3]
  Entity indices 1-3 get enemy AI behaviors.

ROOM NUMBERING:
  room_number = floor * 16 + room_within_floor
  floor = room_number >> 4 (0-3, the "world" or building floor)
  room_variant = room_number & 3 (affects door graphics)

ROM ADDRESSES:
  Room data:     $EBFE  (PRG offset $6C0E)
  Entity table:  $F64E  (PRG offset $765E)
  Enemy table:   $F9BE  (PRG offset $79CE)
  Palette ptrs:  $E4B1  (PRG offset $64C1)
"""

import sys
import os

# iNES header size
INES_HEADER = 16

# PRG-ROM is mapped to $8000-$FFFF
PRG_BASE = 0x8000

# ROM data addresses (converted to PRG offsets)
ROOM_DATA_ADDR = 0xEBFE
ENTITY_TABLE_ADDR = 0xF64E
ENEMY_TABLE_ADDR = 0xF9BE

ROOM_DATA_OFFSET = ROOM_DATA_ADDR - PRG_BASE + INES_HEADER
ENTITY_TABLE_OFFSET = ENTITY_TABLE_ADDR - PRG_BASE + INES_HEADER
ENEMY_TABLE_OFFSET = ENEMY_TABLE_ADDR - PRG_BASE + INES_HEADER

# Room dimensions
COLS = 16
ROWS = 12
TILES_PER_ROOM = COLS * ROWS  # 192
BYTES_PER_ROOM = TILES_PER_ROOM // 4  # 48
ENTITY_BYTES_PER_ROOM = 16
ENEMY_BYTES_PER_ROOM = 12

# Tile subtypes (2 bits)
EMPTY = 0
PLATFORM = 1  # one-way + edge-jump flag
ONEWAY = 2    # one-way solid
SOLID = 3     # full collision

# ASCII tile characters
TILE_CHARS = {
    EMPTY: '.',
    PLATFORM: '=',
    ONEWAY: '-',
    SOLID: '#',
}

TILE_NAMES = {
    EMPTY: 'empty',
    PLATFORM: 'platform (edge-jump)',
    ONEWAY: 'one-way solid',
    SOLID: 'full solid',
}

# Enemy type names (from observation)
ENEMY_TYPES = {
    0: 'none',
    1: 'horizontal patrol',
    2: 'vertical patrol',
    3: 'diagonal',
    4: 'chaser',
}


def read_rom(rom_path):
    """Read ROM file and return PRG-ROM data."""
    with open(rom_path, 'rb') as f:
        data = f.read()

    # Validate iNES header
    if data[:4] != b'NES\x1a':
        raise ValueError("Not a valid iNES ROM file")

    prg_size = data[4] * 16384
    if prg_size != 32768:
        raise ValueError(f"Expected 32KB PRG-ROM, got {prg_size}")

    return data


def decode_room_tiles(rom_data, room_number):
    """Decode 48 bytes of 2-bit tile data into a 12×16 grid.

    Each byte holds 4 tiles, low bits first:
      byte = (tile3 << 6) | (tile2 << 4) | (tile1 << 2) | tile0
    """
    offset = ROOM_DATA_OFFSET + room_number * BYTES_PER_ROOM
    tiles = []

    for i in range(BYTES_PER_ROOM):
        byte = rom_data[offset + i]
        tiles.append(byte & 0x03)
        tiles.append((byte >> 2) & 0x03)
        tiles.append((byte >> 4) & 0x03)
        tiles.append((byte >> 6) & 0x03)

    # Reshape into 12×16 grid
    grid = []
    for row in range(ROWS):
        grid.append(tiles[row * COLS:(row + 1) * COLS])

    return grid


def decode_entities(rom_data, room_number):
    """Decode entity position table. Returns (player_pos, entity_positions).

    Byte 0: player start tile offset
    Bytes 1-13: entity tile offsets (0 = unused)
    """
    offset = ENTITY_TABLE_OFFSET + room_number * ENTITY_BYTES_PER_ROOM
    data = rom_data[offset:offset + ENTITY_BYTES_PER_ROOM]

    player_pos = data[0]
    entities = []
    for i in range(1, 14):
        if i < len(data) and data[i] != 0:
            entities.append((i, data[i]))

    return player_pos, entities


def decode_enemies(rom_data, room_number):
    """Decode enemy behavior table. 3 enemies × 4 bytes each.

    Format: [type, param1, param2, param3]
    """
    offset = ENEMY_TABLE_OFFSET + room_number * ENEMY_BYTES_PER_ROOM
    enemies = []
    for i in range(3):
        base = offset + i * 4
        etype = rom_data[base]
        p1 = rom_data[base + 1]
        p2 = rom_data[base + 2]
        p3 = rom_data[base + 3]
        enemies.append((etype, p1, p2, p3))
    return enemies


def tile_offset_to_rc(offset):
    """Convert tile map offset to (row, col)."""
    return offset // COLS, offset % COLS


def render_room_ascii(grid, player_pos, entities, room_number):
    """Render room as ASCII art with entities overlaid."""
    # Start with tile grid
    display = []
    for row in grid:
        display.append([TILE_CHARS[t] for t in row])

    # Place entities (coins/items)
    for eidx, epos in entities:
        r, c = tile_offset_to_rc(epos)
        if 0 <= r < ROWS and 0 <= c < COLS:
            if eidx <= 3:
                display[r][c] = 'E'  # enemy
            else:
                display[r][c] = 'o'  # coin/item

    # Place player start
    pr, pc = tile_offset_to_rc(player_pos)
    if 0 <= pr < ROWS and 0 <= pc < COLS:
        display[pr][pc] = '@'

    # Build output
    floor = room_number >> 4
    room_in_floor = room_number & 0x0F
    lines = []
    lines.append(f"  Room {room_number:02X} (Floor {floor}, Room {room_in_floor})")
    lines.append(f"  {''.join(str(c % 10) for c in range(COLS))}  col")
    for r, row in enumerate(display):
        lines.append(f"  {''.join(row)}  {r}")
    return '\n'.join(lines)


def count_entities(entities):
    """Count coins vs enemies in entity list."""
    enemies = sum(1 for idx, _ in entities if idx <= 3)
    coins = sum(1 for idx, _ in entities if idx > 3)
    return enemies, coins


def print_room_detail(rom_data, room_number):
    """Print detailed room information."""
    grid = decode_room_tiles(rom_data, room_number)
    player_pos, entities = decode_entities(rom_data, room_number)
    enemy_data = decode_enemies(rom_data, room_number)

    floor = room_number >> 4
    room_in_floor = room_number & 0x0F

    print(f"\n{'='*50}")
    print(f"ROOM 0x{room_number:02X} — Floor {floor}, Room {room_in_floor}")
    print(f"{'='*50}")

    # Tile stats
    tile_counts = {t: 0 for t in range(4)}
    for row in grid:
        for t in row:
            tile_counts[t] += 1

    print(f"\nTile counts:")
    for t in range(4):
        print(f"  {TILE_CHARS[t]} {TILE_NAMES[t]:25s}: {tile_counts[t]:3d}")

    # Player
    pr, pc = tile_offset_to_rc(player_pos)
    print(f"\nPlayer start: tile offset ${player_pos:02X} = ({pr}, {pc})")

    # Entities
    num_enemies, num_coins = count_entities(entities)
    print(f"Entities: {num_enemies} enemies, {num_coins} coins/items")
    for eidx, epos in entities:
        r, c = tile_offset_to_rc(epos)
        label = "enemy" if eidx <= 3 else "coin"
        print(f"  Entity {eidx:2d}: offset ${epos:02X} = ({r:2d},{c:2d}) [{label}]")

    # Enemy behaviors
    print(f"\nEnemy behaviors:")
    for i, (etype, p1, p2, p3) in enumerate(enemy_data, 1):
        tname = ENEMY_TYPES.get(etype, f'type-{etype}')
        print(f"  Enemy {i}: type={etype} ({tname}), "
              f"params=${p1:02X} ${p2:02X} ${p3:02X}")

    # ASCII map
    print(f"\nMap (# = solid, - = one-way, = = platform, "
          f". = empty, @ = player, o = coin, E = enemy):")
    print(render_room_ascii(grid, player_pos, entities, room_number))


def find_valid_rooms(rom_data):
    """Find rooms that have plausible data (not all empty or all solid)."""
    valid = []
    for room_num in range(64):  # max 4 floors × 16 rooms
        grid = decode_room_tiles(rom_data, room_num)
        flat = [t for row in grid for t in row]
        # A valid room has a mix of tile types and solid borders
        has_solid = any(t == SOLID for t in flat)
        has_empty = any(t == EMPTY for t in flat)
        # Check top and bottom rows have solids (borders)
        top_solid = any(t == SOLID for t in grid[0])
        bot_solid = any(t == SOLID for t in grid[11])
        if has_solid and has_empty and top_solid and bot_solid:
            valid.append(room_num)
    return valid


def render_all_floors(rom_data, rooms_per_row=4):
    """Render overview of all valid rooms grouped by floor."""
    valid_rooms = find_valid_rooms(rom_data)

    for floor in range(4):
        floor_rooms = [r for r in valid_rooms if (r >> 4) == floor]
        if not floor_rooms:
            continue

        print(f"\n{'='*60}")
        print(f"FLOOR {floor} — {len(floor_rooms)} rooms")
        print(f"{'='*60}")

        for room_num in floor_rooms:
            grid = decode_room_tiles(rom_data, room_num)
            player_pos, entities = decode_entities(rom_data, room_num)
            print(render_room_ascii(grid, player_pos, entities, room_num))
            print()


def main():
    if len(sys.argv) < 2:
        # Default to the ROM in the project directory
        script_dir = os.path.dirname(os.path.abspath(__file__))
        rom_path = os.path.join(script_dir, '..', 'superuwol.nes')
        if not os.path.exists(rom_path):
            print(f"Usage: {sys.argv[0]} <rom_path> [room_hex]")
            print(f"  rom_path: path to superuwol.nes")
            print(f"  room_hex: optional room number in hex (e.g., 00, 1A)")
            sys.exit(1)
    else:
        rom_path = sys.argv[1]

    rom_data = read_rom(rom_path)

    if len(sys.argv) >= 3:
        # Decode specific room
        room_num = int(sys.argv[2], 16)
        print_room_detail(rom_data, room_num)
    else:
        # Overview mode
        print("=" * 60)
        print("Super Uwol — Level Decoder from ROM Data")
        print("=" * 60)
        print(f"\nROM: {rom_path}")
        print(f"Room data at: ${ROOM_DATA_ADDR:04X} (PRG offset ${ROOM_DATA_OFFSET:04X})")
        print(f"Entity table: ${ENTITY_TABLE_ADDR:04X}")
        print(f"Enemy table:  ${ENEMY_TABLE_ADDR:04X}")
        print(f"\nEncoding: 48 bytes/room, 2 bits/tile, 16×12 grid")
        print(f"Subtypes: 0=empty, 1=platform, 2=one-way, 3=solid")

        valid_rooms = find_valid_rooms(rom_data)
        print(f"\nFound {len(valid_rooms)} valid rooms")

        # Print first 8 rooms in detail, rest as overview
        detail_count = min(4, len(valid_rooms))
        for room_num in valid_rooms[:detail_count]:
            print_room_detail(rom_data, room_num)

        # Print remaining rooms as compact maps
        if len(valid_rooms) > detail_count:
            print(f"\n{'='*50}")
            print(f"REMAINING ROOMS (compact view)")
            print(f"{'='*50}")
            for room_num in valid_rooms[detail_count:]:
                grid = decode_room_tiles(rom_data, room_num)
                player_pos, entities = decode_entities(rom_data, room_num)
                print(render_room_ascii(grid, player_pos, entities, room_num))
                print()

        # Summary table
        print(f"\n{'='*50}")
        print(f"ROOM SUMMARY")
        print(f"{'='*50}")
        print(f"{'Room':>6} {'Floor':>5} {'#':>4} {'Enemies':>7} {'Coins':>5} "
              f"{'Solid%':>6} {'Player':>8}")
        print("-" * 50)
        for room_num in valid_rooms:
            grid = decode_room_tiles(rom_data, room_num)
            player_pos, entities = decode_entities(rom_data, room_num)
            flat = [t for row in grid for t in row]
            solid_pct = sum(1 for t in flat if t >= SOLID) / len(flat) * 100
            num_enemies, num_coins = count_entities(entities)
            floor = room_num >> 4
            room_in_floor = room_num & 0x0F
            pr, pc = tile_offset_to_rc(player_pos)
            print(f"  0x{room_num:02X} {floor:5d} {room_in_floor:4d} "
                  f"{num_enemies:7d} {num_coins:5d} {solid_pct:5.1f}% "
                  f"({pr},{pc})")

        print(f"\nROM ADDRESSES:")
        print(f"  Room geometry:    ${ROOM_DATA_ADDR:04X}-"
              f"${ROOM_DATA_ADDR + len(valid_rooms) * BYTES_PER_ROOM:04X}")
        print(f"  Entity positions: ${ENTITY_TABLE_ADDR:04X}-"
              f"${ENTITY_TABLE_ADDR + len(valid_rooms) * ENTITY_BYTES_PER_ROOM:04X}")
        print(f"  Enemy behaviors:  ${ENEMY_TABLE_ADDR:04X}-"
              f"${ENEMY_TABLE_ADDR + len(valid_rooms) * ENEMY_BYTES_PER_ROOM:04X}")


if __name__ == '__main__':
    main()
