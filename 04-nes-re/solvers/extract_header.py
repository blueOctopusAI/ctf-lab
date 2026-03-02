#!/usr/bin/env python3
"""
iNES Header Parser — Extract PRG-ROM and CHR-ROM from .nes ROM files.

Parses the 16-byte iNES header, validates magic bytes, extracts mapper info,
mirroring mode, battery backup flag, and splits the ROM into its PRG-ROM
(code/data) and CHR-ROM (graphics) components.

iNES format:
  Bytes 0-3:  "NES\x1a" magic
  Byte 4:     PRG-ROM size in 16KB units
  Byte 5:     CHR-ROM size in 8KB units
  Byte 6:     Flags 6 — mirroring, battery, trainer, mapper low nibble
  Byte 7:     Flags 7 — VS/Playchoice, NES 2.0 flag, mapper high nibble
  Bytes 8-15: Extended flags (often zero-filled in older ROMs)

Usage: python3 extract_header.py <rom.nes> [--extract]
"""

import sys
import os

INES_MAGIC = b'NES\x1a'
MIRROR_NAMES = {0: "Horizontal", 1: "Vertical"}
MAPPER_NAMES = {
    0: "NROM", 1: "MMC1 (SxROM)", 2: "UxROM", 3: "CNROM", 4: "MMC3 (TxROM)",
    7: "AxROM", 9: "MMC2 (PxROM)", 10: "MMC4 (FxROM)", 66: "GxROM",
}


def parse_header(data):
    """Parse 16-byte iNES header. Returns dict of ROM metadata."""
    if len(data) < 16:
        sys.exit("Error: File too small for iNES header (need 16 bytes)")
    if data[:4] != INES_MAGIC:
        sys.exit(f"Error: Bad magic: {data[:4].hex()} (expected 4e45531a)")

    flags6, flags7 = data[6], data[7]
    mapper = ((flags6 >> 4) & 0x0F) | (flags7 & 0xF0)

    return {
        "prg_units": data[4],
        "chr_units": data[5],
        "prg_rom_size": data[4] * 16384,
        "chr_rom_size": data[5] * 8192,
        "mapper": mapper,
        "mapper_name": MAPPER_NAMES.get(mapper, "Unknown"),
        "mirroring": MIRROR_NAMES.get(flags6 & 1, "Four-screen"),
        "four_screen": bool(flags6 & 0x08),
        "battery": bool(flags6 & 0x02),
        "trainer": bool(flags6 & 0x04),
        "nes2": (flags7 & 0x0C) == 0x08,
    }


def extract(rom_path):
    """Parse iNES ROM, return (header_dict, prg_rom_bytes, chr_rom_bytes)."""
    with open(rom_path, 'rb') as f:
        data = f.read()

    header = parse_header(data)
    offset = 16 + (512 if header["trainer"] else 0)
    prg_end = offset + header["prg_rom_size"]

    prg_rom = data[offset:prg_end]
    chr_rom = data[prg_end:prg_end + header["chr_rom_size"]]
    return header, prg_rom, chr_rom


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 extract_header.py <rom.nes> [--extract]")
        print("  --extract  Write PRG-ROM and CHR-ROM to separate files")
        sys.exit(1)

    rom_path = sys.argv[1]
    do_extract = "--extract" in sys.argv
    header, prg_rom, chr_rom = extract(rom_path)

    print(f"=== iNES Header: {os.path.basename(rom_path)} ===")
    print(f"PRG-ROM:  {header['prg_units']} x 16KB = {header['prg_rom_size']:,} bytes")
    print(f"CHR-ROM:  {header['chr_units']} x 8KB  = {header['chr_rom_size']:,} bytes")
    print(f"Mapper:   {header['mapper']} ({header['mapper_name']})")
    print(f"Mirror:   {header['mirroring']}")
    print(f"Battery:  {header['battery']}")
    print(f"Trainer:  {header['trainer']}")
    print(f"NES 2.0:  {header['nes2']}")

    # Memory mapping
    if header['prg_units'] == 2:
        print(f"\nMemory:   $8000-$FFFF = 32KB PRG-ROM (NROM-256)")
    elif header['prg_units'] == 1:
        print(f"\nMemory:   $C000-$FFFF = 16KB PRG-ROM (mirrored at $8000)")
    else:
        print(f"\nMemory:   {header['prg_units']} x 16KB banks (mapper-switched)")

    # Interrupt vectors (last 6 bytes of PRG-ROM)
    if len(prg_rom) >= 6:
        nmi   = prg_rom[-6] | (prg_rom[-5] << 8)
        reset = prg_rom[-4] | (prg_rom[-3] << 8)
        irq   = prg_rom[-2] | (prg_rom[-1] << 8)
        print(f"\nVectors:")
        print(f"  RESET:  ${reset:04X}  (entry point)")
        print(f"  NMI:    ${nmi:04X}  (vblank — 60Hz game loop)")
        print(f"  IRQ:    ${irq:04X}")

    if do_extract:
        base = os.path.splitext(rom_path)[0]
        with open(base + ".prg", 'wb') as f:
            f.write(prg_rom)
        print(f"\nWrote: {base}.prg ({len(prg_rom):,} bytes)")
        if chr_rom:
            with open(base + ".chr", 'wb') as f:
                f.write(chr_rom)
            print(f"Wrote: {base}.chr ({len(chr_rom):,} bytes)")


if __name__ == "__main__":
    main()
