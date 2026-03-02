#!/usr/bin/env python3
"""
Pure-Python 6502 disassembler for NES ROMs.

Zero dependencies. Recursive descent from interrupt vectors. Identifies code
vs data regions, auto-labels subroutines and branch targets, annotates NES
hardware register accesses.

56 official mnemonics, 13 addressing modes, 151 valid opcodes.
Handles both 16KB (NROM-128) and 32KB (NROM-256) PRG-ROM layouts.

Usage:
  python3 disassemble.py <rom.nes>                    # full disassembly to stdout
  python3 disassemble.py <rom.nes> --output out.asm   # save to file
  python3 disassemble.py <rom.nes> --stats             # code coverage summary only
"""

import sys
import os
from collections import deque, defaultdict

# --- Addressing modes ---
IMP, ACC, IMM, ZPG, ZPX, ZPY, ABS, ABX, ABY, IND, IZX, IZY, REL = range(13)
MODE_SIZE = [0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 1, 1, 1]  # operand bytes

# --- Complete 6502 opcode table (151 official opcodes) ---
# Each entry: (opcode_byte, mnemonic, addressing_mode)
_RAW = [
    # 0x0X: BRK ORA ASL PHP
    (0x00,"BRK",IMP),(0x01,"ORA",IZX),(0x05,"ORA",ZPG),(0x06,"ASL",ZPG),
    (0x08,"PHP",IMP),(0x09,"ORA",IMM),(0x0A,"ASL",ACC),(0x0D,"ORA",ABS),(0x0E,"ASL",ABS),
    # 0x1X: BPL ORA ASL CLC
    (0x10,"BPL",REL),(0x11,"ORA",IZY),(0x15,"ORA",ZPX),(0x16,"ASL",ZPX),
    (0x18,"CLC",IMP),(0x19,"ORA",ABY),(0x1D,"ORA",ABX),(0x1E,"ASL",ABX),
    # 0x2X: JSR AND BIT ROL PLP
    (0x20,"JSR",ABS),(0x21,"AND",IZX),(0x24,"BIT",ZPG),(0x25,"AND",ZPG),
    (0x26,"ROL",ZPG),(0x28,"PLP",IMP),(0x29,"AND",IMM),(0x2A,"ROL",ACC),
    (0x2C,"BIT",ABS),(0x2D,"AND",ABS),(0x2E,"ROL",ABS),
    # 0x3X: BMI AND ROL SEC
    (0x30,"BMI",REL),(0x31,"AND",IZY),(0x35,"AND",ZPX),(0x36,"ROL",ZPX),
    (0x38,"SEC",IMP),(0x39,"AND",ABY),(0x3D,"AND",ABX),(0x3E,"ROL",ABX),
    # 0x4X: RTI EOR LSR PHA JMP
    (0x40,"RTI",IMP),(0x41,"EOR",IZX),(0x45,"EOR",ZPG),(0x46,"LSR",ZPG),
    (0x48,"PHA",IMP),(0x49,"EOR",IMM),(0x4A,"LSR",ACC),(0x4C,"JMP",ABS),
    (0x4D,"EOR",ABS),(0x4E,"LSR",ABS),
    # 0x5X: BVC EOR LSR CLI
    (0x50,"BVC",REL),(0x51,"EOR",IZY),(0x55,"EOR",ZPX),(0x56,"LSR",ZPX),
    (0x58,"CLI",IMP),(0x59,"EOR",ABY),(0x5D,"EOR",ABX),(0x5E,"LSR",ABX),
    # 0x6X: RTS ADC ROR PLA JMP(ind)
    (0x60,"RTS",IMP),(0x61,"ADC",IZX),(0x65,"ADC",ZPG),(0x66,"ROR",ZPG),
    (0x68,"PLA",IMP),(0x69,"ADC",IMM),(0x6A,"ROR",ACC),(0x6C,"JMP",IND),
    (0x6D,"ADC",ABS),(0x6E,"ROR",ABS),
    # 0x7X: BVS ADC ROR SEI
    (0x70,"BVS",REL),(0x71,"ADC",IZY),(0x75,"ADC",ZPX),(0x76,"ROR",ZPX),
    (0x78,"SEI",IMP),(0x79,"ADC",ABY),(0x7D,"ADC",ABX),(0x7E,"ROR",ABX),
    # 0x8X: STA STY STX DEY TXA
    (0x81,"STA",IZX),(0x84,"STY",ZPG),(0x85,"STA",ZPG),(0x86,"STX",ZPG),
    (0x88,"DEY",IMP),(0x8A,"TXA",IMP),(0x8C,"STY",ABS),(0x8D,"STA",ABS),
    (0x8E,"STX",ABS),
    # 0x9X: BCC STA STY STX TYA TXS
    (0x90,"BCC",REL),(0x91,"STA",IZY),(0x94,"STY",ZPX),(0x95,"STA",ZPX),
    (0x96,"STX",ZPY),(0x98,"TYA",IMP),(0x99,"STA",ABY),(0x9A,"TXS",IMP),
    (0x9D,"STA",ABX),
    # 0xAX: LDY LDA LDX TAY TAX
    (0xA0,"LDY",IMM),(0xA1,"LDA",IZX),(0xA2,"LDX",IMM),(0xA4,"LDY",ZPG),
    (0xA5,"LDA",ZPG),(0xA6,"LDX",ZPG),(0xA8,"TAY",IMP),(0xA9,"LDA",IMM),
    (0xAA,"TAX",IMP),(0xAC,"LDY",ABS),(0xAD,"LDA",ABS),(0xAE,"LDX",ABS),
    # 0xBX: BCS LDA LDY LDX CLV TSX
    (0xB0,"BCS",REL),(0xB1,"LDA",IZY),(0xB4,"LDY",ZPX),(0xB5,"LDA",ZPX),
    (0xB6,"LDX",ZPY),(0xB8,"CLV",IMP),(0xB9,"LDA",ABY),(0xBA,"TSX",IMP),
    (0xBC,"LDY",ABX),(0xBD,"LDA",ABX),(0xBE,"LDX",ABY),
    # 0xCX: CPY CMP DEC INY DEX
    (0xC0,"CPY",IMM),(0xC1,"CMP",IZX),(0xC4,"CPY",ZPG),(0xC5,"CMP",ZPG),
    (0xC6,"DEC",ZPG),(0xC8,"INY",IMP),(0xC9,"CMP",IMM),(0xCA,"DEX",IMP),
    (0xCC,"CPY",ABS),(0xCD,"CMP",ABS),(0xCE,"DEC",ABS),
    # 0xDX: BNE CMP DEC CLD
    (0xD0,"BNE",REL),(0xD1,"CMP",IZY),(0xD5,"CMP",ZPX),(0xD6,"DEC",ZPX),
    (0xD8,"CLD",IMP),(0xD9,"CMP",ABY),(0xDD,"CMP",ABX),(0xDE,"DEC",ABX),
    # 0xEX: CPX SBC INC INX NOP
    (0xE0,"CPX",IMM),(0xE1,"SBC",IZX),(0xE4,"CPX",ZPG),(0xE5,"SBC",ZPG),
    (0xE6,"INC",ZPG),(0xE8,"INX",IMP),(0xE9,"SBC",IMM),(0xEA,"NOP",IMP),
    (0xEC,"CPX",ABS),(0xED,"SBC",ABS),(0xEE,"INC",ABS),
    # 0xFX: BEQ SBC INC SED
    (0xF0,"BEQ",REL),(0xF1,"SBC",IZY),(0xF5,"SBC",ZPX),(0xF6,"INC",ZPX),
    (0xF8,"SED",IMP),(0xF9,"SBC",ABY),(0xFD,"SBC",ABX),(0xFE,"INC",ABX),
]
OPCODES = {op: (m, mode) for op, m, mode in _RAW}

# --- NES hardware registers ---
NES_REGS = {
    0x2000: "PPUCTRL",   0x2001: "PPUMASK",   0x2002: "PPUSTATUS",
    0x2003: "OAMADDR",   0x2004: "OAMDATA",   0x2005: "PPUSCROLL",
    0x2006: "PPUADDR",   0x2007: "PPUDATA",   0x4014: "OAMDMA",
    0x4015: "SND_CHN",   0x4016: "JOY1",      0x4017: "JOY2",
}

# Branch mnemonics (conditional — fall through AND branch)
BRANCHES = {"BPL", "BMI", "BVC", "BVS", "BCC", "BCS", "BNE", "BEQ"}


def parse_ines(path):
    """Parse iNES ROM, return PRG-ROM bytes."""
    with open(path, 'rb') as f:
        data = f.read()
    if data[:4] != b'NES\x1a':
        sys.exit("Error: Not a valid iNES ROM (bad magic bytes)")
    prg_size = data[4] * 16384
    trainer = bool(data[6] & 0x04)
    offset = 16 + (512 if trainer else 0)
    prg = data[offset:offset + prg_size]
    if len(prg) != prg_size:
        sys.exit(f"Error: PRG-ROM truncated ({len(prg)} < {prg_size})")
    return prg


def disassemble(prg):
    """Recursive descent disassembly from interrupt vectors.

    Returns (instructions, labels, code_addrs, xrefs, vectors).
    - instructions: {addr: (raw_bytes, mnemonic, mode, operand)}
    - labels: {addr: label_name}
    - code_addrs: set of all addresses that are part of decoded instructions
    - xrefs: {addr: set of addresses that reference it}
    - vectors: (nmi, reset, irq)
    """
    # Mirror 16KB ROM to fill 32KB address space
    if len(prg) == 16384:
        prg_data = prg + prg
    else:
        prg_data = prg
    base = 0x8000

    # Read interrupt vectors from end of PRG-ROM
    nmi   = prg_data[-6] | (prg_data[-5] << 8)
    reset = prg_data[-4] | (prg_data[-3] << 8)
    irq   = prg_data[-2] | (prg_data[-1] << 8)

    instructions = {}
    labels = {}
    labels[reset] = "reset"
    labels[nmi] = "nmi_handler"
    if irq != nmi and irq != reset:
        labels[irq] = "irq_handler"
    xrefs = defaultdict(set)
    code_addrs = set()

    queue = deque([reset, nmi, irq])
    traced = set()

    while queue:
        pc = queue.popleft()
        if pc in traced:
            continue
        traced.add(pc)

        while True:
            if pc in code_addrs:
                break
            offset = pc - base
            if offset < 0 or offset >= len(prg_data):
                break

            op_byte = prg_data[offset]
            if op_byte not in OPCODES:
                break

            mnemonic, mode = OPCODES[op_byte]
            size = 1 + MODE_SIZE[mode]
            if offset + size > len(prg_data):
                break

            raw = bytes(prg_data[offset:offset + size])
            operand = None
            if size == 2:
                operand = prg_data[offset + 1]
            elif size == 3:
                operand = prg_data[offset + 1] | (prg_data[offset + 2] << 8)

            instructions[pc] = (raw, mnemonic, mode, operand)
            for i in range(size):
                code_addrs.add(pc + i)

            # --- Control flow ---
            if mnemonic in ("RTS", "RTI", "BRK"):
                break

            if mnemonic == "JMP":
                if mode == ABS and operand is not None:
                    labels.setdefault(operand, f"loc_{operand:04X}")
                    xrefs[operand].add(pc)
                    queue.append(operand)
                break  # JMP terminates basic block (indirect can't be followed)

            if mnemonic == "JSR" and operand is not None:
                labels.setdefault(operand, f"sub_{operand:04X}")
                xrefs[operand].add(pc)
                queue.append(operand)

            if mode == REL and operand is not None:
                signed = operand if operand < 128 else operand - 256
                target = pc + size + signed
                labels.setdefault(target, f"loc_{target:04X}")
                xrefs[target].add(pc)
                queue.append(target)

            pc += size

    return instructions, labels, code_addrs, xrefs, (nmi, reset, irq), prg_data


def fmt_operand(mode, operand, pc, size, labels):
    """Format instruction operand for display."""
    if mode == IMP: return ""
    if mode == ACC: return "A"
    if mode == IMM: return f"#${operand:02X}"
    if mode == ZPG: return f"${operand:02X}"
    if mode == ZPX: return f"${operand:02X},X"
    if mode == ZPY: return f"${operand:02X},Y"
    if mode == ABS: return labels.get(operand, f"${operand:04X}")
    if mode == ABX: return f"${operand:04X},X"
    if mode == ABY: return f"${operand:04X},Y"
    if mode == IND: return f"(${operand:04X})"
    if mode == IZX: return f"(${operand:02X},X)"
    if mode == IZY: return f"(${operand:02X}),Y"
    if mode == REL:
        target = pc + size + (operand if operand < 128 else operand - 256)
        return labels.get(target, f"${target:04X}")
    return ""


def format_output(prg_data, instructions, labels, code_addrs, xrefs, vectors):
    """Generate formatted assembly listing."""
    base = 0x8000
    end = base + len(prg_data)
    nmi, reset, irq = vectors

    code_count = len(code_addrs)
    n_subs = sum(1 for l in labels.values() if l.startswith("sub_"))
    lines = [
        "; ===== NES 6502 Disassembly =====",
        f"; PRG-ROM: {len(prg_data):,} bytes",
        f"; RESET: ${reset:04X}  NMI: ${nmi:04X}  IRQ: ${irq:04X}",
        f"; Code: {code_count:,} bytes ({100*code_count/len(prg_data):.1f}%)"
        f"  Data: {len(prg_data)-code_count:,} bytes"
        f" ({100*(len(prg_data)-code_count)/len(prg_data):.1f}%)",
        f"; {len(instructions):,} instructions, {n_subs} subroutines, {len(labels)} labels",
        "",
    ]

    addr = base
    while addr < end:
        # Print label
        if addr in labels:
            refs = xrefs.get(addr, set())
            ref_comment = ""
            if refs:
                ref_list = sorted(refs)[:6]
                ref_comment = f"  ; xrefs: {', '.join(f'${r:04X}' for r in ref_list)}"
                if len(refs) > 6:
                    ref_comment += f" (+{len(refs)-6})"
            lines.append(f"\n{labels[addr]}:{ref_comment}")

        if addr in instructions:
            raw, mnemonic, mode, operand = instructions[addr]
            hex_str = " ".join(f"{b:02X}" for b in raw)
            op_str = fmt_operand(mode, operand, addr, len(raw), labels)
            instr = f"{mnemonic:<4s}{op_str}" if op_str else mnemonic

            # NES register comment
            comment = ""
            if operand is not None and mode in (ABS, ABX, ABY):
                comment = NES_REGS.get(operand, "")

            line = f"${addr:04X}:  {hex_str:<8s}  {instr}"
            if comment:
                line = f"{line:<42s}; {comment}"
            lines.append(line)
            addr += len(raw)
        else:
            # Batch data bytes until next instruction start or label
            batch_start = addr
            batch = []
            while addr < end and addr not in instructions:
                if addr != batch_start and addr in labels:
                    break
                batch.append(prg_data[addr - base])
                addr += 1
            for i in range(0, len(batch), 8):
                chunk = batch[i:i+8]
                vals = ", ".join(f"${b:02X}" for b in chunk)
                lines.append(f"${batch_start+i:04X}:  .byte {vals}")

    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 disassemble.py <rom.nes> [--stats] [--output <file>]")
        print()
        print("  --stats   Print code coverage summary only")
        print("  --output  Save disassembly to file instead of stdout")
        sys.exit(1)

    rom_path = sys.argv[1]
    stats_only = "--stats" in sys.argv

    prg = parse_ines(rom_path)
    instructions, labels, code_addrs, xrefs, vectors, prg_data = disassemble(prg)
    nmi, reset, irq = vectors

    if stats_only:
        code_pct = 100 * len(code_addrs) / len(prg_data)
        n_subs = sum(1 for l in labels.values() if l.startswith("sub_"))
        print(f"PRG-ROM:      {len(prg_data):,} bytes")
        print(f"Vectors:      RESET=${reset:04X}  NMI=${nmi:04X}  IRQ=${irq:04X}")
        print(f"Code:         {len(code_addrs):,} bytes ({code_pct:.1f}%)")
        print(f"Data:         {len(prg_data)-len(code_addrs):,} bytes ({100-code_pct:.1f}%)")
        print(f"Instructions: {len(instructions):,}")
        print(f"Subroutines:  {n_subs}")
        print(f"Labels:       {len(labels)}")
        return

    output = format_output(prg_data, instructions, labels, code_addrs, xrefs, vectors)

    if "--output" in sys.argv:
        idx = sys.argv.index("--output")
        if idx + 1 >= len(sys.argv):
            sys.exit("Error: --output requires a filename")
        out_path = sys.argv[idx + 1]
        with open(out_path, 'w') as f:
            f.write(output + '\n')
        print(f"Wrote {len(output.splitlines()):,} lines to {out_path}")
    else:
        print(output)


if __name__ == "__main__":
    main()
