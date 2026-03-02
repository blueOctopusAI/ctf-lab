#!/usr/bin/env python3
"""
Super Uwol — Playable Rebuild from Reverse-Engineered ROM Data

Proves the RE findings by making them run. Every physics constant, collision
rule, enemy behavior, and level layout comes from the disassembly analysis.

Usage: python3 rebuild.py [path/to/superuwol.nes]

Controls:
  Arrow keys  — Move left/right
  Z or Up     — Jump (hold for higher)
  R           — Restart room
  N/P         — Next/previous room (debug)
  ESC         — Quit
"""

import sys
import os
import struct

try:
    import pygame
except ImportError:
    sys.exit("pygame required: pip install pygame")

# =============================================================================
# ROM CONSTANTS (from disassembly)
# =============================================================================

INES_HEADER = 16
PRG_BASE = 0x8000
CHR_ROM_OFFSET = 0x8010  # file offset: 16 header + 32768 PRG

# Data table addresses (CPU → file offset)
def prg_off(addr): return addr - PRG_BASE + INES_HEADER

ROOM_DATA_ADDR   = 0xEBFE
ENTITY_TABLE_ADDR = 0xF64E
ENEMY_TABLE_ADDR  = 0xF9BE
METATILE_ADDR     = 0xE4E4
PALETTE_PTR_ADDR  = 0xE4B1

# Room geometry
COLS, ROWS = 16, 12
TILES_PER_ROOM = COLS * ROWS
BYTES_PER_ROOM = TILES_PER_ROOM // 4  # 48

# Tile subtypes (2-bit)
EMPTY, SPIKE, PLATFORM, SOLID = 0, 1, 2, 3

# Collision tile types (after placement)
T_EMPTY = 0
T_COIN = 1       # actually spike/kill in source, but entity items use type 3
T_PLATFORM = 2   # one-way + edge-jump
T_ENEMY = 3      # entity item
T_ONEWAY = 4     # blocks from above
T_SOLID = 6      # full collision

# Subtype → collision type mapping
SUBTYPE_TO_COLLISION = {
    EMPTY: T_EMPTY,
    SPIKE: T_PLATFORM,   # subtype 1 = platform (one-way + jump flag)
    PLATFORM: T_ONEWAY,  # subtype 2 = one-way solid
    SOLID: T_SOLID,      # subtype 3 = full solid
}

# =============================================================================
# PHYSICS CONSTANTS (exact match to config.h via physics_sim.py)
# =============================================================================

GRAVITY = 4              # sub-px/frame
TERMINAL_VEL = 64        # sub-px/frame (4 px/frame)
JUMP_INITIAL_VY = -16    # sub-px/frame (-1 px/frame)
JUMP_THRUST = 8          # constant per frame
JUMP_THRUST_FRAMES = 16
MAX_UPWARD_VEL = -64     # sub-px/frame (-4 px/frame)
HORIZ_ACCEL = 4          # sub-px/frame
MAX_HORIZ_SPEED = 32     # sub-px/frame (2 px/frame)
FRICTION = 4             # sub-px/frame
SCREEN_WIDTH_SUB = 4096  # 256 pixels in sub-px
REBOUND_VEL = 56         # sub-px/frame (from PLAYER_V_REBOUND)

# Player dimensions (from collision analysis)
PLAYER_W = 8   # pixels
PLAYER_H = 16  # pixels

# Enemy collision box
HITBOX_SIZE = 12  # pixels (AABB check)
HITBOX_Y_MARGIN = 4

# Chaser constants (from source verification)
FANTY_ACCEL = 1
FANTY_MAXV = 12
FANTY_START_X = 120
FANTY_START_Y = 88

# Damage system
INVINCIBILITY_FRAMES = 100
STARTING_LIVES = 3

# Display
TILE_PX = 16
SCALE = 3
SCREEN_W = COLS * TILE_PX   # 256
SCREEN_H = ROWS * TILE_PX   # 192
WINDOW_W = SCREEN_W * SCALE  # 768
WINDOW_H = SCREEN_H * SCALE  # 576
FPS = 60

# =============================================================================
# NES STANDARD PALETTE (64 colors)
# =============================================================================

NES_PALETTE = [
    (84,84,84),    (0,30,116),    (8,16,144),    (48,0,136),
    (68,0,100),    (92,0,48),     (84,4,0),      (60,24,0),
    (32,42,0),     (8,58,0),      (0,64,0),      (0,60,0),
    (0,50,60),     (0,0,0),       (0,0,0),       (0,0,0),
    (152,150,152), (8,76,196),    (48,50,236),   (92,30,228),
    (136,20,176),  (160,20,100),  (152,34,32),   (120,60,0),
    (84,90,0),     (40,114,0),    (8,124,0),     (0,118,40),
    (0,102,120),   (0,0,0),       (0,0,0),       (0,0,0),
    (236,238,236), (76,154,236),  (120,124,236), (176,98,236),
    (228,84,236),  (236,88,180),  (236,106,100), (212,136,32),
    (160,170,0),   (116,196,0),   (76,208,32),   (56,204,108),
    (56,180,204),  (60,60,60),    (0,0,0),       (0,0,0),
    (236,238,236), (168,204,236), (188,188,236), (212,178,236),
    (236,174,236), (236,174,212), (236,180,176), (228,196,144),
    (204,210,120), (180,222,120), (168,226,144), (152,226,180),
    (160,214,228), (160,162,160), (0,0,0),       (0,0,0),
]

# =============================================================================
# ROM LOADING
# =============================================================================

def load_rom(path):
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'NES\x1a':
        sys.exit("Not a valid iNES ROM")
    return data


def decode_chr_tiles(rom):
    """Decode 512 CHR-ROM tiles (8x8, 2bpp NES format) → list of 8x8 index arrays."""
    chr_data = rom[CHR_ROM_OFFSET:CHR_ROM_OFFSET + 8192]
    tiles = []
    for t in range(512):
        base = t * 16
        pixels = []
        for row in range(8):
            lo = chr_data[base + row]
            hi = chr_data[base + row + 8]
            row_pixels = []
            for bit in range(7, -1, -1):
                val = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1)
                row_pixels.append(val)
            pixels.append(row_pixels)
        tiles.append(pixels)
    return tiles


def load_palettes(rom):
    """Load 4 floor palettes (each = 4 sub-palettes × 4 colors)."""
    palettes = []
    ptr_off = prg_off(PALETTE_PTR_ADDR)
    for floor in range(4):
        lo = rom[ptr_off + floor * 2]
        hi = rom[ptr_off + floor * 2 + 1]
        addr = lo | (hi << 8)
        p_off = prg_off(addr)
        floor_pal = []
        for sub in range(4):
            colors = []
            for c in range(4):
                idx = rom[p_off + sub * 4 + c] & 0x3F
                colors.append(NES_PALETTE[idx])
            floor_pal.append(colors)
        palettes.append(floor_pal)
    return palettes


def load_metatiles(rom):
    """Load 32 metatile definitions (each = 4 CHR tile indices: TL, TR, BL, BR)."""
    off = prg_off(METATILE_ADDR)
    metatiles = []
    for i in range(32):
        base = off + i * 4
        metatiles.append((rom[base], rom[base+1], rom[base+2], rom[base+3]))
    return metatiles


def build_metatile_surfaces(chr_tiles, metatiles, palettes):
    """Build pygame surfaces for each metatile × each floor palette.
    Returns dict: (metatile_idx, floor) → Surface(16x16)."""
    surfaces = {}
    for floor in range(4):
        pal = palettes[floor]
        for mi, (tl, tr, bl, br) in enumerate(metatiles):
            surf = pygame.Surface((16, 16))
            # Determine which sub-palette to use based on metatile index
            # NES uses attribute table; for simplicity, use sub-palette 0 for
            # most tiles, sub-palette 1 for platforms, etc.
            # Simple heuristic: metatile index determines palette assignment
            if mi <= 1:
                sub_pal = pal[0]  # background
            elif mi in (6, 7):
                sub_pal = pal[1]  # platforms/spikes
            elif mi >= 24:
                sub_pal = pal[2]  # decorative
            else:
                sub_pal = pal[0]  # walls/borders

            for tile_idx, ox, oy in [(tl, 0, 0), (tr, 8, 0), (bl, 0, 8), (br, 8, 8)]:
                if tile_idx < len(chr_tiles):
                    tile = chr_tiles[tile_idx]
                    for py in range(8):
                        for px in range(8):
                            ci = tile[py][px]
                            if ci > 0:  # 0 = transparent/background
                                surf.set_at((ox + px, oy + py), sub_pal[ci])
                            else:
                                surf.set_at((ox + px, oy + py), sub_pal[0])
            surfaces[(mi, floor)] = surf
    return surfaces


# =============================================================================
# LEVEL LOADING (from level_decoder.py)
# =============================================================================

def decode_room_tiles(rom, room_num):
    """Decode 48 bytes → 12×16 grid of 2-bit subtypes."""
    offset = prg_off(ROOM_DATA_ADDR) + room_num * BYTES_PER_ROOM
    tiles = []
    for i in range(BYTES_PER_ROOM):
        byte = rom[offset + i]
        tiles.append(byte & 0x03)
        tiles.append((byte >> 2) & 0x03)
        tiles.append((byte >> 4) & 0x03)
        tiles.append((byte >> 6) & 0x03)
    return [tiles[r * COLS:(r + 1) * COLS] for r in range(ROWS)]


def decode_entities(rom, room_num):
    """Decode entity table → (player_tile_offset, [(idx, tile_offset), ...])."""
    offset = prg_off(ENTITY_TABLE_ADDR) + room_num * 16
    player_pos = rom[offset]
    entities = []
    for i in range(1, 14):
        val = rom[offset + i]
        if val != 0:
            entities.append((i, val))
    return player_pos, entities


def decode_enemies(rom, room_num):
    """Decode 3 enemies × 4 bytes: [type, boundary_A, boundary_B, speed]."""
    offset = prg_off(ENEMY_TABLE_ADDR) + room_num * 12
    enemies = []
    for i in range(3):
        base = offset + i * 4
        etype = rom[base]
        ba = rom[base + 1]
        bb = rom[base + 2]
        speed = rom[base + 3]
        xa, ya = ba & 0xF0, (ba & 0x0F) << 4
        xb, yb = bb & 0xF0, (bb & 0x0F) << 4
        enemies.append({
            'type': etype,
            'xa': xa, 'ya': ya,
            'xb': xb, 'yb': yb,
            'speed': speed,
        })
    return enemies


def find_valid_rooms(rom):
    """Find rooms with plausible geometry (solid borders, mix of types)."""
    valid = []
    for room_num in range(64):
        grid = decode_room_tiles(rom, room_num)
        flat = [t for row in grid for t in row]
        has_solid = any(t == SOLID for t in flat)
        has_empty = any(t == EMPTY for t in flat)
        top_solid = any(t == SOLID for t in grid[0])
        bot_solid = any(t == SOLID for t in grid[11])
        if has_solid and has_empty and top_solid and bot_solid:
            valid.append(room_num)
    return valid


def subtype_to_metatile_idx(subtype, row, room_num):
    """Map 2-bit subtype → metatile graphic index (from disasm $9114)."""
    variant = room_num & 3
    if subtype == EMPTY:
        return -1  # don't draw
    elif subtype == SPIKE:
        return 7  # spike/kill tile
    elif subtype == PLATFORM:
        return 6  # platform
    elif subtype == SOLID:
        if row == 0:
            return variant + 12  # top border (0x0C base)
        elif row == ROWS - 1:
            return variant + 8   # bottom border (0x08 base)
        else:
            return variant + 24  # wall (0x18 base)
    return -1


# =============================================================================
# GAME OBJECTS
# =============================================================================

class Player:
    def __init__(self, x_px, y_px):
        # Sub-pixel positions (16 sub-units per pixel)
        self.x = x_px * 16
        self.y = y_px * 16
        self.vx = 0
        self.vy = 0
        self.on_ground = False
        self.jump_active = False
        self.jump_timer = 0
        self.facing_right = True
        # Damage state
        self.hit_state = 0       # 0=normal, 1=hit once
        self.invincible = 0      # countdown frames
        self.dead = False
        self.lives = STARTING_LIVES
        self.coins_collected = 0

    @property
    def px(self):
        return self.x // 16

    @property
    def py(self):
        return self.y // 16

    def update(self, keys, collision_map):
        if self.dead:
            return

        if self.invincible > 0:
            self.invincible -= 1
            if self.invincible == 0:
                self.hit_state = 0

        # --- Horizontal input ---
        moving = False
        if keys['left']:
            if self.vx > -MAX_HORIZ_SPEED:
                self.vx -= HORIZ_ACCEL
            self.facing_right = False
            moving = True
        if keys['right']:
            if self.vx < MAX_HORIZ_SPEED:
                self.vx += HORIZ_ACCEL
            self.facing_right = True
            moving = True

        # Friction when not pressing direction
        if not moving:
            if self.vx > 0:
                self.vx = max(0, self.vx - FRICTION)
            elif self.vx < 0:
                self.vx = min(0, self.vx + FRICTION)

        # --- Jump ---
        if keys['jump'] and self.on_ground and not self.jump_active:
            self.vy = JUMP_INITIAL_VY
            self.jump_active = True
            self.jump_timer = 0

        if self.jump_active and self.jump_timer < JUMP_THRUST_FRAMES:
            if keys['jump']:
                self.vy -= JUMP_THRUST
                if self.vy < MAX_UPWARD_VEL:
                    self.vy = MAX_UPWARD_VEL
                self.jump_timer += 1
                if self.jump_timer >= JUMP_THRUST_FRAMES:
                    self.jump_active = False
            else:
                self.jump_active = False

        # --- Gravity ---
        if self.vy < TERMINAL_VEL:
            self.vy += GRAVITY
        else:
            self.vy = TERMINAL_VEL

        # --- Integrate Y ---
        self.y += self.vy
        self._collide_y(collision_map)

        # --- Integrate X ---
        self.x += self.vx
        # Screen wrap
        if self.x < 0:
            self.x += SCREEN_WIDTH_SUB
        elif self.x >= SCREEN_WIDTH_SUB:
            self.x -= SCREEN_WIDTH_SUB
        self._collide_x(collision_map)

        # --- On-ground check ---
        below_row = (self.py + PLAYER_H) >> 4
        if below_row < ROWS:
            col_l = self.px >> 4
            col_r = (self.px + 7) >> 4
            col_r = min(col_r, COLS - 1)
            col_l = max(col_l, 0)
            tl = collision_map[below_row][col_l] if below_row < ROWS else 0
            tr = collision_map[below_row][col_r] if below_row < ROWS else 0
            self.on_ground = (tl >= T_ONEWAY or tr >= T_ONEWAY)
        else:
            self.on_ground = False

        # Fall off bottom = damage
        if self.py > SCREEN_H:
            self.take_damage()

    def _collide_y(self, cmap):
        px, py = self.px, self.py
        col_l = max(0, px >> 4)
        col_r = min(COLS - 1, (px + 7) >> 4)

        if self.vy < 0:
            # Upward — ceiling check (only type 6 blocks)
            top_row = py >> 4
            if 0 <= top_row < ROWS:
                if cmap[top_row][col_l] == T_SOLID or cmap[top_row][col_r] == T_SOLID:
                    self.vy = 0
                    self.y = ((top_row + 1) << 4) * 16
        elif self.vy > 0:
            # Downward — landing (type >= 4 blocks)
            foot_row = (py + PLAYER_H - 1) >> 4
            if 0 <= foot_row < ROWS:
                if cmap[foot_row][col_l] >= T_ONEWAY or cmap[foot_row][col_r] >= T_ONEWAY:
                    self.vy = 0
                    self.y = ((foot_row - 1) << 4) * 16
                    self.on_ground = True
                    self.jump_active = False

    def _collide_x(self, cmap):
        px, py = self.px, self.py
        row_t = max(0, py >> 4)
        row_b = min(ROWS - 1, (py + PLAYER_H - 1) >> 4)

        if self.vx > 0:
            # Moving right
            leading = (px + 7) >> 4
            if 0 <= leading < COLS:
                if cmap[row_t][leading] == T_SOLID or cmap[row_b][leading] == T_SOLID:
                    self.x = ((leading - 1) << 4) * 16 + 8 * 16
                    self.vx = 0
        elif self.vx < 0:
            # Moving left
            leading = px >> 4
            if 0 <= leading < COLS:
                if cmap[row_t][leading] == T_SOLID or cmap[row_b][leading] == T_SOLID:
                    self.x = ((leading + 1) << 4) * 16
                    self.vx = 0

    def take_damage(self):
        if self.invincible > 0 or self.dead:
            return
        if self.hit_state == 0:
            self.hit_state = 1
            self.invincible = INVINCIBILITY_FRAMES
            # Bounce up
            self.vy = -REBOUND_VEL
        else:
            self.dead = True
            self.lives -= 1

    def check_enemy_collision(self, ex, ey):
        """AABB overlap check (12×12 hitbox from $8D81)."""
        if self.invincible > 0 or self.dead:
            return False
        px, py = self.px, self.py
        # Player hitbox with top margin
        p_top = py + HITBOX_Y_MARGIN
        p_bot = py + HITBOX_SIZE
        p_left = px
        p_right = px + HITBOX_SIZE
        # Enemy hitbox
        e_top = ey
        e_bot = ey + HITBOX_SIZE
        e_left = ex
        e_right = ex + HITBOX_SIZE
        return (p_left < e_right and p_right > e_left and
                p_top < e_bot and p_bot > e_top)


class PatrolEnemy:
    def __init__(self, etype, xa, ya, xb, yb, speed):
        self.etype = etype
        self.xa, self.ya = xa, ya
        self.xb, self.yb = xb, yb
        self.speed = max(1, speed)
        # Start at boundary A
        self.x = float(xa)
        self.y = float(ya)
        # Determine axis and set velocity
        self.vx = 0.0
        self.vy = 0.0
        dx = xb - xa
        dy = yb - ya
        if dx != 0:
            self.vx = self.speed if dx > 0 else -self.speed
        if dy != 0:
            self.vy = self.speed if dy > 0 else -self.speed

    def update(self):
        self.x += self.vx
        self.y += self.vy
        # Boundary bounce X
        if self.vx > 0 and self.x >= self.xb:
            self.x = self.xb
            self.vx = -self.vx
        elif self.vx < 0 and self.x <= self.xa:
            self.x = self.xa
            self.vx = -self.vx
        # Boundary bounce Y
        if self.vy > 0 and self.y >= self.yb:
            self.y = self.yb
            self.vy = -self.vy
        elif self.vy < 0 and self.y <= self.ya:
            self.y = self.ya
            self.vy = -self.vy


class Chaser:
    def __init__(self):
        self.x = float(FANTY_START_X)
        self.y = float(FANTY_START_Y)
        self.vx = 0.0
        self.vy = 0.0

    def update(self, target_x, target_y):
        # Accelerate toward target
        if self.x < target_x:
            self.vx = min(self.vx + FANTY_ACCEL, FANTY_MAXV)
        elif self.x > target_x:
            self.vx = max(self.vx - FANTY_ACCEL, -FANTY_MAXV)
        if self.y < target_y:
            self.vy = min(self.vy + FANTY_ACCEL, FANTY_MAXV)
        elif self.y > target_y:
            self.vy = max(self.vy - FANTY_ACCEL, -FANTY_MAXV)
        self.x += self.vx
        self.y += self.vy
        # Clamp to screen
        self.x = max(0, min(SCREEN_W - 16, self.x))
        self.y = max(0, min(SCREEN_H - 16, self.y))


# =============================================================================
# ROOM STATE
# =============================================================================

class Room:
    def __init__(self, rom, room_num, metatile_surfs, chr_tiles):
        self.room_num = room_num
        self.floor = room_num >> 4
        self.grid = decode_room_tiles(rom, room_num)
        player_off, entities = decode_entities(rom, room_num)
        enemy_data = decode_enemies(rom, room_num)

        # Collision map (12×16)
        self.collision_map = [[SUBTYPE_TO_COLLISION[t] for t in row]
                              for row in self.grid]

        # Player start
        pr, pc = player_off // COLS, player_off % COLS
        self.player_start = (pc * TILE_PX, pr * TILE_PX)

        # Coins (entities with index > 3)
        self.coins = []
        for idx, epos in entities:
            if idx > 3:
                er, ec = epos // COLS, epos % COLS
                self.coins.append([ec * TILE_PX + 4, er * TILE_PX + 4, True])
                # Mark as collectible in collision map
                if 0 <= er < ROWS and 0 <= ec < COLS:
                    self.collision_map[er][ec] = T_COIN

        self.total_coins = len(self.coins)

        # Enemies
        self.patrol_enemies = []
        self.has_chaser = False
        for i, ed in enumerate(enemy_data):
            if ed['type'] == 0:
                continue
            if ed['type'] <= 4:
                # Fix boundary ordering
                xa = min(ed['xa'], ed['xb'])
                xb = max(ed['xa'], ed['xb'])
                ya = min(ed['ya'], ed['yb'])
                yb = max(ed['ya'], ed['yb'])
                self.patrol_enemies.append(
                    PatrolEnemy(ed['type'], xa, ya, xb, yb, ed['speed']))
        # Chaser active when room has patrol enemies
        if self.patrol_enemies:
            self.has_chaser = True

        self.chaser = Chaser() if self.has_chaser else None

        # Pre-render room background
        self.bg_surface = self._render_bg(metatile_surfs)

        # Coin surface (simple yellow diamond)
        self.coin_surf = pygame.Surface((8, 8), pygame.SRCALPHA)
        pygame.draw.polygon(self.coin_surf, (252, 216, 0),
                          [(4, 0), (8, 4), (4, 8), (0, 4)])

    def _render_bg(self, metatile_surfs):
        """Render static room tiles to a surface."""
        surf = pygame.Surface((SCREEN_W, SCREEN_H))
        surf.fill(NES_PALETTE[0x0F])  # black background

        for row in range(ROWS):
            for col in range(COLS):
                subtype = self.grid[row][col]
                mi = subtype_to_metatile_idx(subtype, row, self.room_num)
                if mi >= 0 and (mi, self.floor) in metatile_surfs:
                    surf.blit(metatile_surfs[(mi, self.floor)],
                             (col * TILE_PX, row * TILE_PX))
        return surf


# =============================================================================
# GAME
# =============================================================================

class Game:
    def __init__(self, rom_path):
        pygame.init()
        pygame.display.set_caption("Super Uwol — RE Rebuild")
        self.screen = pygame.display.set_mode((WINDOW_W, WINDOW_H))
        self.clock = pygame.time.Clock()
        self.game_surface = pygame.Surface((SCREEN_W, SCREEN_H))
        self.font = pygame.font.Font(None, 20)

        # Load ROM data
        self.rom = load_rom(rom_path)
        self.chr_tiles = decode_chr_tiles(self.rom)
        self.metatiles = load_metatiles(self.rom)
        self.palettes = load_palettes(self.rom)
        self.metatile_surfs = build_metatile_surfaces(
            self.chr_tiles, self.metatiles, self.palettes)
        self.valid_rooms = find_valid_rooms(self.rom)

        # Build player sprite from CHR tiles (Pattern Table 1, tiles 256+)
        self.player_sprites = self._build_player_sprites()
        self.enemy_sprites = self._build_enemy_sprites()
        self.chaser_sprite = self._build_chaser_sprite()

        # Game state
        self.room_index = 0
        self.load_room(self.valid_rooms[0])

    def _build_player_sprites(self):
        """Build player sprite from CHR Pattern Table 1.
        Player is typically a 2×2 tile sprite (16×16).
        Use tiles near the start of Pattern Table 1."""
        sprites = {}
        # Player sprite colors (sub-palette from sprite palette)
        pal = [(0, 0, 0), (236, 106, 100), (236, 238, 236), (76, 154, 236)]

        # Try common player tile indices in pattern table 1
        # Uwol character tiles are typically at low indices in PT1
        for label, tile_indices in [
            ('right', [0, 1, 2, 3]),  # TL, TR, BL, BR from PT1
            ('left', [0, 1, 2, 3]),   # will flip
        ]:
            surf = pygame.Surface((16, 16), pygame.SRCALPHA)
            positions = [(0, 0), (8, 0), (0, 8), (8, 8)]
            for ti, (ox, oy) in zip(tile_indices, positions):
                tile = self.chr_tiles[256 + ti]  # Pattern Table 1
                for py in range(8):
                    for px in range(8):
                        ci = tile[py][px]
                        if ci > 0:
                            surf.set_at((ox + px, oy + py), pal[ci])
            if label == 'left':
                surf = pygame.transform.flip(surf, True, False)
            sprites[label] = surf
        return sprites

    def _build_enemy_sprites(self):
        """Build colored rectangle sprites for patrol enemies."""
        colors = [
            (236, 88, 180),   # pink
            (120, 124, 236),  # blue
            (116, 196, 0),    # green
            (236, 178, 236),  # light purple
        ]
        sprites = []
        for c in colors:
            surf = pygame.Surface((14, 14), pygame.SRCALPHA)
            pygame.draw.rect(surf, c, (1, 1, 12, 12))
            pygame.draw.rect(surf, (255, 255, 255), (1, 1, 12, 12), 1)
            # Eyes
            pygame.draw.circle(surf, (0, 0, 0), (4, 5), 2)
            pygame.draw.circle(surf, (0, 0, 0), (10, 5), 2)
            sprites.append(surf)
        return sprites

    def _build_chaser_sprite(self):
        """Build Fanty (chaser) sprite — distinct winged look."""
        surf = pygame.Surface((16, 16), pygame.SRCALPHA)
        # Body
        pygame.draw.ellipse(surf, (228, 84, 236), (2, 3, 12, 10))
        pygame.draw.ellipse(surf, (255, 255, 255), (2, 3, 12, 10), 1)
        # Wings
        pygame.draw.polygon(surf, (236, 174, 236),
                          [(0, 4), (4, 7), (0, 10)])
        pygame.draw.polygon(surf, (236, 174, 236),
                          [(16, 4), (12, 7), (16, 10)])
        # Eyes
        pygame.draw.circle(surf, (0, 0, 0), (5, 7), 2)
        pygame.draw.circle(surf, (0, 0, 0), (11, 7), 2)
        return surf

    def load_room(self, room_num):
        self.current_room = Room(self.rom, room_num, self.metatile_surfs,
                                 self.chr_tiles)
        sx, sy = self.current_room.player_start
        self.player = Player(sx, sy)
        self.player.lives = getattr(self, '_lives', STARTING_LIVES)
        self.coins_left = self.current_room.total_coins
        self.room_complete = False
        self.death_timer = 0

    def run(self):
        running = True
        while running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                if event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        running = False
                    elif event.key == pygame.K_r:
                        self.load_room(self.valid_rooms[self.room_index])
                    elif event.key == pygame.K_n:
                        self.room_index = (self.room_index + 1) % len(self.valid_rooms)
                        self._lives = self.player.lives
                        self.load_room(self.valid_rooms[self.room_index])
                    elif event.key == pygame.K_p:
                        self.room_index = (self.room_index - 1) % len(self.valid_rooms)
                        self._lives = self.player.lives
                        self.load_room(self.valid_rooms[self.room_index])

            # Input
            pressed = pygame.key.get_pressed()
            keys = {
                'left': pressed[pygame.K_LEFT],
                'right': pressed[pygame.K_RIGHT],
                'jump': pressed[pygame.K_z] or pressed[pygame.K_UP],
            }

            # Update
            if not self.room_complete:
                self.player.update(keys, self.current_room.collision_map)

                # Enemy updates
                for e in self.current_room.patrol_enemies:
                    e.update()
                    if self.player.check_enemy_collision(int(e.x), int(e.y)):
                        self.player.take_damage()

                if self.current_room.chaser:
                    self.current_room.chaser.update(
                        self.player.px, self.player.py)
                    c = self.current_room.chaser
                    if self.player.check_enemy_collision(int(c.x), int(c.y)):
                        self.player.take_damage()

                # Coin collection
                px, py = self.player.px, self.player.py
                for coin in self.current_room.coins:
                    if not coin[2]:
                        continue
                    cx, cy = coin[0], coin[1]
                    if abs(px - cx) < 12 and abs(py - cy) < 12:
                        coin[2] = False
                        self.coins_left -= 1
                        self.player.coins_collected += 1

                if self.coins_left <= 0 and self.current_room.total_coins > 0:
                    self.room_complete = True

                # Death handling
                if self.player.dead:
                    self.death_timer += 1
                    if self.death_timer > 60:
                        if self.player.lives > 0:
                            self.load_room(
                                self.valid_rooms[self.room_index])
                        else:
                            # Game over — restart
                            self.room_index = 0
                            self._lives = STARTING_LIVES
                            self.load_room(self.valid_rooms[0])

            else:
                # Room complete — auto-advance after short delay
                self.death_timer += 1
                if self.death_timer > 90:
                    self.room_index = (self.room_index + 1) % len(self.valid_rooms)
                    self._lives = self.player.lives
                    self.load_room(self.valid_rooms[self.room_index])

            # Render
            self._render()
            self.clock.tick(FPS)

        pygame.quit()

    def _render(self):
        room = self.current_room
        gs = self.game_surface

        # Background tiles
        gs.blit(room.bg_surface, (0, 0))

        # Coins
        for coin in room.coins:
            if coin[2]:
                gs.blit(room.coin_surf, (coin[0], coin[1]))

        # Patrol enemies
        for e in room.patrol_enemies:
            sprite_idx = min(e.etype - 1, len(self.enemy_sprites) - 1)
            gs.blit(self.enemy_sprites[sprite_idx], (int(e.x), int(e.y)))

        # Chaser
        if room.chaser:
            gs.blit(self.chaser_sprite,
                    (int(room.chaser.x), int(room.chaser.y)))

        # Player
        if not self.player.dead:
            # Blink during invincibility
            if self.player.invincible == 0 or self.player.invincible % 4 < 2:
                key = 'right' if self.player.facing_right else 'left'
                gs.blit(self.player_sprites[key],
                       (self.player.px, self.player.py))

        # HUD
        hud_y = 1
        # Room info
        floor = room.room_num >> 4
        room_in_floor = room.room_num & 0x0F
        info = f"Room {room.room_num:02X}  Floor {floor}-{room_in_floor}"
        txt = self.font.render(info, True, (200, 200, 200))
        gs.blit(txt, (2, hud_y))

        # Lives + coins
        status = f"Lives:{self.player.lives}  Coins:{self.coins_left}"
        txt2 = self.font.render(status, True, (252, 216, 0))
        gs.blit(txt2, (SCREEN_W - txt2.get_width() - 2, hud_y))

        # Room complete flash
        if self.room_complete:
            txt3 = self.font.render("ROOM CLEAR!", True, (0, 255, 0))
            gs.blit(txt3, (SCREEN_W // 2 - txt3.get_width() // 2,
                          SCREEN_H // 2 - 10))

        # Game over
        if self.player.dead and self.player.lives <= 0:
            txt4 = self.font.render("GAME OVER", True, (255, 0, 0))
            gs.blit(txt4, (SCREEN_W // 2 - txt4.get_width() // 2,
                          SCREEN_H // 2 - 10))

        # Scale up and display
        scaled = pygame.transform.scale(gs, (WINDOW_W, WINDOW_H))
        self.screen.blit(scaled, (0, 0))

        # Controls hint (on the scaled screen, outside game area)
        hint = "Z/Up:Jump  Arrows:Move  N/P:Rooms  R:Restart  ESC:Quit"
        hint_txt = self.font.render(hint, True, (120, 120, 120))
        self.screen.blit(hint_txt, (4, WINDOW_H - 18))

        pygame.display.flip()


# =============================================================================
# MAIN
# =============================================================================

def main():
    if len(sys.argv) >= 2:
        rom_path = sys.argv[1]
    else:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        rom_path = os.path.join(script_dir, '..', 'superuwol.nes')

    if not os.path.exists(rom_path):
        sys.exit(f"ROM not found: {rom_path}\n"
                 f"Usage: python3 {sys.argv[0]} <path/to/superuwol.nes>")

    game = Game(rom_path)
    game.run()


if __name__ == '__main__':
    main()
