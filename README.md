# CTF Lab — AI-Accelerated Reverse Engineering

Can AI reverse engineer compiled binaries? Three challenges, progressively harder, solved from raw disassembly with no source code.

## Results

| # | Challenge | Source | Difficulty | Time | Method |
|---|-----------|--------|------------|------|--------|
| 1 | [Packer](01-packer/) | picoCTF 2024 | Easy (100pts) | ~2 min | UPX detection, unpack, hex decode |
| 2 | [Classic Crackme](02-crackme/) | picoCTF 2024 | Medium (200pts) | ~5 min | Disassembly, cipher reversal, popcount identification |
| 3 | [Compressor Bug](03-compressor/) | challenges.re Level 3 | Hard (no published solutions) | ~15 min | Full binary RE, algorithm ID, bug found, proof written |
| 4 | [NES Reverse Engineering](04-nes-re/) | Super Uwol (free homebrew, 40KB) | Capstone | **91% accuracy** | Custom 6502 disassembler, 9 physics constants exact, 55 rooms decoded, enemy AI mapped |

## What This Demonstrates

**The hard problem in reverse engineering isn't the tools — it's the analysis.** Reading hundreds of lines of assembly, identifying algorithms, understanding data flow, and reasoning about correctness. That's the expensive, slow, human part.

AI compresses that work dramatically:

- **Challenge 1** — Pattern recognition. AI instantly identifies UPX signatures that a junior analyst might miss or spend time researching.

- **Challenge 2** — Mathematical reasoning. The cipher uses popcount-based shifts. AI recognizes the `0x55/0x33/0x0f` bit manipulation pattern, understands the algebra, and writes the inverse function. A human would need to look up the popcount trick, work through the math on paper, and debug their solver.

- **Challenge 3** — Deep program comprehension. 563 lines of stripped assembly, no symbols, no documentation. AI maps the entire call graph, identifies the LZSS algorithm from its constants, traces a subtle masking bug in the decompression loop, and writes a complete working decompressor as proof. This is the kind of analysis that takes a skilled reverse engineer hours to days.

- **Challenge 4** — Full-system reverse engineering at game scale. 12,283 lines of 6502 assembly from a 40KB NES ROM. No source code, no symbols, no community references. AI built a custom disassembler, extracted all 9 physics constants exactly, decoded the 2-bit level encoding for 55 rooms, and mapped enemy patrol + chaser AI — then verified against the open source at 91% accuracy. Every numeric constant matched. The 9% gap was in behavioral interpretation, not value extraction.

## What AI Can and Cannot Do

**Can do (static analysis):**
- Read and comprehend disassembly (x86-64, ARM64, 6502)
- Identify known algorithms from constants and structure
- Trace data flow and control flow
- Write solvers, decoders, and emulators
- Explain what code does in plain English
- Find bugs by understanding what the code *should* do vs. what it *does*

**Cannot do (dynamic analysis):**
- Run debuggers, set breakpoints, inspect memory at runtime
- Handle anti-debug, anti-tamper, or heavy obfuscation
- Interact with hardware (JTAG, logic analyzers, oscilloscopes)
- Analyze packed/encrypted binaries that require runtime unpacking (beyond standard UPX)

**The multiplier:** AI doesn't replace the human. It replaces the hours of staring at assembly. The human still decides *what* to analyze, *where* to probe, and *what questions to ask*. AI does the grunt work of reading, cross-referencing, and reasoning about the code — the part that makes RE expensive.

## Tools Used

All analysis performed with standard tools available on any Mac/Linux system:

- `file` — binary identification
- `strings` — string extraction
- `objdump -d` — disassembly
- `xxd` — hex dump
- `upx` — UPX unpacker
- `python3` — solver scripts

No IDA Pro. No Ghidra. No da65. No commercial RE tools. Just a terminal and an AI.

## Implications

**Defense/Aerospace:** Reverse engineering legacy hardware and firmware is a core capability. Companies pay $150K+ specialists to do this work. AI acceleration could compress weeks of analysis into hours.

**Cybersecurity:** Malware analysis, vulnerability research, and incident response all depend on fast binary analysis. Speed directly impacts response time and coverage.

**Legacy Software:** Organizations running critical systems on undocumented code need to understand what it does before they can maintain, migrate, or replace it.

## Running the Solvers

```bash
# Challenge 1
cd 01-packer && bash solve.sh

# Challenge 2
cd 02-crackme && python3 solve.py

# Challenge 3
cd 03-compressor && python3 solve_lzss.py

# Challenge 4 (requires superuwol.nes ROM, not committed)
cd 04-nes-re
python3 solvers/extract_header.py superuwol.nes
python3 solvers/disassemble.py superuwol.nes --output disasm.asm
python3 solvers/physics_sim.py
python3 solvers/level_decoder.py superuwol.nes
python3 solvers/enemy_state.py superuwol.nes
```
