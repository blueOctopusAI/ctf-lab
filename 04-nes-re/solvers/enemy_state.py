#!/usr/bin/env python3
"""
Phase 5: Super Uwol Enemy AI Decoder

Decodes enemy behavior data from superuwol.nes (NROM, 32KB PRG + 8KB CHR).

ENEMY DATA TABLE ($F9BE):
  12 bytes per room = 3 enemies × 4 bytes each.
  Format: [type, boundary_A, boundary_B, speed]

  Byte 0: Enemy type — 0=inactive, 1-4=patrol, 8=zigzag
  Byte 1: Packed boundary A — high nibble=X_A pixel, (low nibble<<4)=Y_A pixel
  Byte 2: Packed boundary B — high nibble=X_B pixel, (low nibble<<4)=Y_B pixel
  Byte 3: Speed/behavior parameter

MOVEMENT TYPES:
  Patrol (1-4): Linear bounce between boundary points.
    Movement axis determined by which boundaries differ.
    Velocity negates on reaching boundary (ping-pong).
    Type number selects animation sprite, not movement.

  Zigzag (8): Alternating axis movement. Moves along one axis,
    pauses, switches to other axis. Creates serpentine path.

  Chaser (entity 3 only): Tracks nearest player. Initialized at
    screen center by sub_BABA. Not in per-room data table.

ROM ADDRESSES:
  Enemy behavior data: $F9BE (PRG offset $79CE)
  Entity position table: $F64E (PRG offset $765E)
  Enemy update routine: sub_BADB ($BADB)
  Chaser init: sub_BABA ($BABA)
"""

import sys
import os

INES_HEADER = 16
PRG_BASE = 0x8000

ENEMY_TABLE_ADDR = 0xF9BE
ENEMY_TABLE_OFFSET = ENEMY_TABLE_ADDR - PRG_BASE + INES_HEADER
ENEMY_BYTES_PER_ROOM = 12

ENTITY_TABLE_ADDR = 0xF64E
ENTITY_TABLE_OFFSET = ENTITY_TABLE_ADDR - PRG_BASE + INES_HEADER
ENTITY_BYTES_PER_ROOM = 16

TYPE_NAMES = {
    0: 'inactive',
    1: 'patrol-A',
    2: 'patrol-B',
    3: 'patrol-C',
    4: 'patrol-D',
    8: 'zigzag',
}

SCREEN_W = 256
SCREEN_H = 192  # 12 tiles × 16 pixels


def read_rom(path):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'NES\x1a':
        raise ValueError("Not a valid iNES ROM")
    return data


def decode_boundary(byte_val):
    """Unpack patrol boundary byte into (X_pixel, Y_pixel)."""
    x = byte_val & 0xF0
    y = (byte_val & 0x0F) << 4
    return x, y


def decode_enemy(rom, room_num, enemy_idx):
    """Decode one enemy entry. Returns dict."""
    offset = ENEMY_TABLE_OFFSET + room_num * ENEMY_BYTES_PER_ROOM + enemy_idx * 4
    etype = rom[offset]
    b_a = rom[offset + 1]
    b_b = rom[offset + 2]
    speed = rom[offset + 3]

    xa, ya = decode_boundary(b_a)
    xb, yb = decode_boundary(b_b)

    # Determine movement axis
    if xa == xb and ya == yb:
        axis = 'stationary'
    elif ya == yb:
        axis = 'horizontal'
    elif xa == xb:
        axis = 'vertical'
    else:
        axis = 'diagonal'

    return {
        'type': etype,
        'type_name': TYPE_NAMES.get(etype, f'type-{etype}'),
        'boundary_a': (xa, ya),
        'boundary_b': (xb, yb),
        'speed': speed,
        'axis': axis,
        'raw': (etype, b_a, b_b, speed),
    }


def decode_room_enemies(rom, room_num):
    """Decode all 3 enemies for a room."""
    enemies = []
    for i in range(3):
        enemies.append(decode_enemy(rom, room_num, i))
    return enemies


def get_entity_start(rom, room_num, entity_idx):
    """Get entity start tile offset from position table."""
    offset = ENTITY_TABLE_OFFSET + room_num * ENTITY_BYTES_PER_ROOM + entity_idx
    return rom[offset]


def render_patrol_ascii(enemy, width=40, height=14):
    """Render patrol path as ASCII art."""
    xa, ya = enemy['boundary_a']
    xb, yb = enemy['boundary_b']

    # Scale to ASCII grid
    def sx(x): return int(x / SCREEN_W * (width - 1))
    def sy(y): return int(y / SCREEN_H * (height - 1))

    grid = [[' ' for _ in range(width)] for _ in range(height)]

    # Draw boundaries
    ax, ay = sx(xa), sy(ya)
    bx, by_ = sx(xb), sy(yb)

    # Draw path
    if enemy['axis'] == 'horizontal':
        row = ay
        for col in range(min(ax, bx), max(ax, bx) + 1):
            if 0 <= row < height and 0 <= col < width:
                grid[row][col] = '-'
    elif enemy['axis'] == 'vertical':
        col = ax
        for row in range(min(ay, by_), max(ay, by_) + 1):
            if 0 <= row < height and 0 <= col < width:
                grid[row][col] = '|'
    elif enemy['axis'] == 'diagonal':
        steps = max(abs(bx - ax), abs(by_ - ay))
        if steps > 0:
            for s in range(steps + 1):
                col = ax + int((bx - ax) * s / steps)
                row = ay + int((by_ - ay) * s / steps)
                if 0 <= row < height and 0 <= col < width:
                    grid[row][col] = '/'

    # Mark endpoints
    if 0 <= ay < height and 0 <= ax < width:
        grid[ay][ax] = 'A'
    if 0 <= by_ < height and 0 <= bx < width:
        grid[by_][bx] = 'B'

    return '\n'.join('  |' + ''.join(row) + '|' for row in grid)


def print_room_enemies(rom, room_num, verbose=False):
    """Print enemy analysis for a room."""
    enemies = decode_room_enemies(rom, room_num)
    floor = room_num >> 4
    room_in_floor = room_num & 0x0F

    print(f"\nRoom 0x{room_num:02X} (Floor {floor}, Room {room_in_floor})")
    print("-" * 50)

    active = 0
    for i, e in enumerate(enemies, 1):
        if e['type'] == 0:
            print(f"  Enemy {i}: inactive")
            continue

        active += 1
        xa, ya = e['boundary_a']
        xb, yb = e['boundary_b']
        start_pos = get_entity_start(rom, room_num, i)
        sr, sc = start_pos // 16, start_pos % 16

        print(f"  Enemy {i}: {e['type_name']} (type {e['type']})")
        print(f"    Start: tile ${start_pos:02X} = ({sr},{sc})")
        print(f"    Boundary A: X={xa:3d} Y={ya:3d}  (tile ~{xa//16},{ya//16})")
        print(f"    Boundary B: X={xb:3d} Y={yb:3d}  (tile ~{xb//16},{yb//16})")
        print(f"    Movement: {e['axis']}, speed={e['speed']}")
        print(f"    Raw bytes: ${e['raw'][0]:02X} ${e['raw'][1]:02X} "
              f"${e['raw'][2]:02X} ${e['raw'][3]:02X}")

        if verbose:
            print(f"    Patrol path:")
            print(render_patrol_ascii(e))

    # Check chaser
    has_enemies = rom[ENTITY_TABLE_OFFSET - 0x02AC + room_num]  # $04A2 lookup
    print(f"  Chaser (entity 3): active when enemies present")
    print(f"  Total active patrol enemies: {active}")


def main():
    if len(sys.argv) < 2:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        rom_path = os.path.join(script_dir, '..', 'superuwol.nes')
        if not os.path.exists(rom_path):
            print(f"Usage: {sys.argv[0]} <rom_path> [room_hex]")
            sys.exit(1)
    else:
        rom_path = sys.argv[1]

    rom = read_rom(rom_path)
    verbose = '--verbose' in sys.argv or '-v' in sys.argv

    if len(sys.argv) >= 3 and sys.argv[2] not in ('-v', '--verbose'):
        room_num = int(sys.argv[2], 16)
        print(f"{'='*50}")
        print(f"Super Uwol — Enemy AI Decoder")
        print(f"{'='*50}")
        print_room_enemies(rom, room_num, verbose=True)
    else:
        print(f"{'='*50}")
        print(f"Super Uwol — Enemy AI Decoder")
        print(f"{'='*50}")
        print(f"\nEnemy data at: ${ENEMY_TABLE_ADDR:04X}")
        print(f"Format: 3 enemies × 4 bytes per room")
        print(f"Types: 0=off, 1-4=patrol, 8=zigzag")

        # Summary table
        print(f"\n{'Room':>6} {'E1 Type':>8} {'E1 Axis':>10} "
              f"{'E2 Type':>8} {'E2 Axis':>10} "
              f"{'E3 Type':>8} {'E3 Axis':>10}")
        print("-" * 72)

        type_counts = {}
        axis_counts = {}

        for room_num in range(55):
            enemies = decode_room_enemies(rom, room_num)
            parts = []
            for e in enemies:
                parts.append(f"{e['type_name']:>8} {e['axis']:>10}")
                if e['type'] > 0:
                    type_counts[e['type_name']] = type_counts.get(e['type_name'], 0) + 1
                    axis_counts[e['axis']] = axis_counts.get(e['axis'], 0) + 1

            floor = room_num >> 4
            room_in_floor = room_num & 0x0F
            print(f"  0x{room_num:02X} {' '.join(parts)}")

        # Stats
        print(f"\nEnemy Type Distribution:")
        for name, count in sorted(type_counts.items(), key=lambda x: -x[1]):
            print(f"  {name:12s}: {count:3d}")

        print(f"\nMovement Axis Distribution:")
        for name, count in sorted(axis_counts.items(), key=lambda x: -x[1]):
            print(f"  {name:12s}: {count:3d}")

        # Detail for first few rooms
        print(f"\n{'='*50}")
        print(f"DETAILED VIEW (first 4 rooms)")
        print(f"{'='*50}")
        for room_num in range(4):
            print_room_enemies(rom, room_num, verbose=verbose)


if __name__ == '__main__':
    main()
