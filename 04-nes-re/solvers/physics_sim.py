#!/usr/bin/env python3
"""
Phase 2: Super Uwol Physics Simulator

Extracted constants from disassembly of superuwol.nes (NROM, 32KB PRG):

COORDINATE SYSTEM:
  16-bit fixed-point, 16 sub-units per pixel.
  sub_CCB1 ($CCB1): pixel * 16 → position
  sub_CCCC ($CCCC): position / 16 → pixel

GRAVITY (sub_AB4D, $AB67-$AB97):
  acceleration = +4 sub-units/frame
  terminal_velocity = +64 sub-units/frame (4 px/frame)
  Applies every frame: velocity += gravity, capped at terminal

JUMP ($AD82-$AE13):
  Triggered by A button (controller bit 0)
  Initial velocity: -16 sub-units/frame (-1 px/frame upward)
  Thrust for 16 frames (variable height — release button to cut short)
  Thrust per frame = 8 (constant, PLAYER_AY_JUMP from source)
  Max upward velocity: -64 sub-units/frame (-4 px/frame)
  NOTE: Phase 6 verification revealed thrust is constant 8/frame,
  not the decreasing curve originally deduced from disassembly.
  The original RE finding of a variable thrust was an approximation
  error caused by gravity interaction and velocity capping.

HORIZONTAL ($AE1A-$AEB3):
  acceleration = ±4 sub-units/frame
  max_speed = ±32 sub-units/frame (2 px/frame)
  friction = ±4 sub-units/frame toward zero (same rate as accel)
  Screen wraps at 256 pixels (position 0 ↔ 4096)

CONTROLS (ROR bit order from controller read at $84D3):
  D-pad Left/Right ($40/$80): horizontal movement
  A button ($01): jump
"""

# === ROM Constants (sub-pixel units, 16 per pixel) ===
GRAVITY = 4
TERMINAL_VEL = 64
JUMP_INITIAL_VY = -16
MAX_UPWARD_VEL = -64
JUMP_THRUST_FRAMES = 16
HORIZ_ACCEL = 4
MAX_HORIZ_SPEED = 32
FRICTION = 4
SCREEN_WIDTH = 4096  # 256 pixels


JUMP_THRUST = 8  # Constant per-frame thrust (PLAYER_AY_JUMP from source)


def thrust_value(timer):
    """Jump thrust per frame. Originally deduced as variable from disassembly;
    verification against source (config.h) revealed it's constant 8/frame.
    The decreasing effect comes from gravity + velocity capping, not thrust."""
    return JUMP_THRUST


def simulate_jump(hold_frames=16):
    """Simulate a full jump arc. Returns list of (frame, y_px, x_px, vy, vx)."""
    # Player starts at ground level (pixel 144, from init at $AA95: $4E=$90)
    y_pos = 144 * 16  # sub-pixel
    x_pos = 80 * 16   # arbitrary start X
    y_vel = 0
    x_vel = 0

    frames = []

    # Frame 0: jump initiated
    y_vel = JUMP_INITIAL_VY
    jump_timer = 0
    jump_active = True

    for frame in range(120):
        # Record state
        frames.append((
            frame,
            y_pos / 16,   # Y pixel (lower = higher on screen)
            x_pos / 16,   # X pixel
            y_vel / 16,   # Y velocity in pixels/frame
            x_vel / 16,   # X velocity in pixels/frame
        ))

        # --- Jump thrust ---
        if jump_active and jump_timer < JUMP_THRUST_FRAMES:
            if frame < hold_frames:
                # Button still held: apply thrust
                t = thrust_value(jump_timer)
                y_vel -= t
                if y_vel < MAX_UPWARD_VEL:
                    y_vel = MAX_UPWARD_VEL
                jump_timer += 1
                if jump_timer >= JUMP_THRUST_FRAMES:
                    jump_active = False
            else:
                # Button released: stop thrust
                jump_active = False

        # --- Gravity ---
        if y_vel < TERMINAL_VEL:
            y_vel += GRAVITY
        else:
            y_vel = TERMINAL_VEL

        # --- Horizontal (simulating right button held) ---
        if x_vel < MAX_HORIZ_SPEED:
            x_vel += HORIZ_ACCEL

        # --- Integrate ---
        y_pos += y_vel
        x_pos += x_vel

        # --- Screen wrap X ---
        if x_pos < 0:
            x_pos += SCREEN_WIDTH
        elif x_pos >= SCREEN_WIDTH:
            x_pos -= SCREEN_WIDTH

        # --- Ground check ---
        if y_pos >= 144 * 16 and y_vel > 0:
            y_pos = 144 * 16
            y_vel = 0
            if frame > 5:
                frames.append((frame + 1, y_pos / 16, x_pos / 16, 0, x_vel / 16))
                break

    return frames


def ascii_arc(frames, width=72, height=24):
    """Render jump arc as ASCII art."""
    if not frames:
        return ""

    y_values = [f[1] for f in frames]
    x_values = [f[2] for f in frames]

    # Y axis: invert (lower pixel = higher on screen)
    y_min = min(y_values)
    y_max = max(y_values)
    y_range = y_max - y_min if y_max != y_min else 1

    # X axis: use frame number for horizontal
    x_max = len(frames) - 1 if len(frames) > 1 else 1

    grid = [[' ' for _ in range(width)] for _ in range(height)]

    # Draw ground line
    for col in range(width):
        grid[height - 1][col] = '-'

    # Plot trajectory
    for i, (frame, y_px, x_px, vy, vx) in enumerate(frames):
        col = int(i * (width - 1) / x_max) if x_max > 0 else 0
        row = int((y_px - y_min) / y_range * (height - 2)) if y_range > 0 else height - 2
        row = max(0, min(height - 2, row))
        if 0 <= col < width:
            if i == 0:
                grid[row][col] = 'J'  # jump start
            elif frame == frames[-1][0]:
                grid[row][col] = 'L'  # landing
            else:
                grid[row][col] = '*'

    return '\n'.join(''.join(row) for row in grid)


def print_frame_table(frames, every_n=1):
    """Print frame-by-frame physics data."""
    print(f"{'Frame':>5} {'Y(px)':>7} {'X(px)':>7} {'Vy(px/f)':>9} {'Vx(px/f)':>9}")
    print("-" * 42)
    for i, (frame, y, x, vy, vx) in enumerate(frames):
        if i % every_n == 0 or frame == frames[-1][0]:
            print(f"{frame:5d} {y:7.1f} {x:7.1f} {vy:9.2f} {vx:9.02f}")


def main():
    print("=" * 60)
    print("Super Uwol — Physics Simulation from ROM Constants")
    print("=" * 60)
    print()

    # --- Thrust curve ---
    print("JUMP THRUST CURVE (from $ADC2-$ADD1):")
    print(f"  Constant thrust = {JUMP_THRUST} sub-px/frame (verified against source)")
    total = 0
    for t in range(JUMP_THRUST_FRAMES):
        v = thrust_value(t)
        total += v
        bar = '#' * v
        print(f"  Frame {t:2d}: thrust = {v}  {bar}")
    print(f"  Total thrust: {total} sub-pixel units ({total/16:.1f} pixels)")
    print()

    # --- Full jump (button held entire time) ---
    print("FULL JUMP (A button held for all 16 thrust frames):")
    full = simulate_jump(hold_frames=16)
    print_frame_table(full, every_n=2)
    apex_frame = min(full, key=lambda f: f[1])
    ground_y = full[0][1]
    jump_height = ground_y - apex_frame[1]
    total_frames = full[-1][0]
    print(f"\n  Jump height: {jump_height:.1f} pixels")
    print(f"  Apex at frame: {apex_frame[0]}")
    print(f"  Total air time: {total_frames} frames ({total_frames/60:.2f} sec)")
    print()

    # --- ASCII art ---
    print("JUMP ARC (full jump, button held):")
    print(ascii_arc(full))
    print()

    # --- Short hop (tap) ---
    print("SHORT HOP (A button held for 4 frames only):")
    short = simulate_jump(hold_frames=4)
    print_frame_table(short, every_n=2)
    apex_short = min(short, key=lambda f: f[1])
    hop_height = ground_y - apex_short[1]
    hop_frames = short[-1][0]
    print(f"\n  Hop height: {hop_height:.1f} pixels")
    print(f"  Apex at frame: {apex_short[0]}")
    print(f"  Total air time: {hop_frames} frames ({hop_frames/60:.2f} sec)")
    print()
    print("SHORT HOP ARC:")
    print(ascii_arc(short))
    print()

    # --- Physics summary ---
    print("=" * 60)
    print("PHYSICS CONSTANTS (extracted from ROM)")
    print("=" * 60)
    print(f"  Gravity:           {GRAVITY} sub-px/frame  ({GRAVITY/16:.4f} px/frame)")
    print(f"  Terminal velocity:  {TERMINAL_VEL} sub-px/frame ({TERMINAL_VEL/16:.1f} px/frame)")
    print(f"  Jump initial Vy:   {JUMP_INITIAL_VY} sub-px/frame ({JUMP_INITIAL_VY/16:.1f} px/frame)")
    print(f"  Max upward Vy:     {MAX_UPWARD_VEL} sub-px/frame ({MAX_UPWARD_VEL/16:.1f} px/frame)")
    print(f"  Horiz accel:       {HORIZ_ACCEL} sub-px/frame ({HORIZ_ACCEL/16:.4f} px/frame)")
    print(f"  Max horiz speed:   {MAX_HORIZ_SPEED} sub-px/frame ({MAX_HORIZ_SPEED/16:.1f} px/frame)")
    print(f"  Friction:          {FRICTION} sub-px/frame ({FRICTION/16:.4f} px/frame)")
    print(f"  Screen width:      {SCREEN_WIDTH} sub-px ({SCREEN_WIDTH//16} px)")
    print()
    print("ROM ADDRESSES:")
    print(f"  Player physics:    sub_AB4D ($AB4D)")
    print(f"  Gravity:           $AB67-$AB97")
    print(f"  Jump initiation:   $AD9F-$ADB7")
    print(f"  Jump thrust curve: $ADB9-$AE13")
    print(f"  Horizontal move:   $AE1A-$AEB3")
    print(f"  X integration:     $AEB3-$AEBE")
    print(f"  Screen wrapping:   $AEC0-$AEEC")


if __name__ == '__main__':
    main()
