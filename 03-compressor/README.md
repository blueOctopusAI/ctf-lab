# Challenge 3: Compression Algorithm Bug

**Source:** challenges.re, Level 3 (Hardest), Task #47 | **Difficulty:** Hard | **Time:** ~15 minutes

## The Challenge

A compression program has a bug in its decompression routine. Given the original file, the compressed file, and the incorrectly decompressed file, find the bug.

No source code. No symbols. No hints. No published solutions.

## What We're Given

- `compressor` — 13KB Mach-O 64-bit x86-64, stripped
- `test.txt` — 5.9MB original text file
- `test.compressed` — 3.0MB compressed (~50.9% ratio)
- `test.uncompressed_incorrectly` — 5.9MB, what the buggy decompressor produces

## The Process

1. **Characterize the error** — Compared correct vs incorrect output. First difference at byte 2392: `"more"` becomes `"mo Bi"`. 1,976,865 of 5,910,599 bytes differ (33.45%). The cascading error pattern is characteristic of LZ-family offset bugs — one wrong back-reference poisons the window, corrupting all future references.

2. **Full disassembly** — 563 lines of x86-64 assembly. Mapped the entire call graph:

   | Address | Function | Purpose |
   |---------|----------|---------|
   | `0x10000156a` | `error_exit` | Print error, exit |
   | `0x100001584` | `put_bit` | Write single bit to output stream |
   | `0x10000160d` | `flush_bits` | Flush remaining bits |
   | `0x100001656` | `output_literal` | Write literal: 1 flag bit + 8 data bits |
   | `0x1000016a1` | `output_match` | Write match: 0 flag bit + 11 pos bits + 5 len bits |
   | `0x100001723` | `compress` | LZSS encoder |
   | `0x10000197f` | `read_bits` | Read N bits from input stream |
   | `0x100001a10` | `decompress` | LZSS decoder (contains the bug) |
   | `0x100001b5e` | `main` | Argument parsing, file I/O |

3. **Identify the algorithm** — Constants gave it away:
   - `0x800` (2048) = sliding window size
   - `0x7ff` = window mask
   - `0x7df` (2015) = initial write position (window pre-filled with spaces)
   - 11-bit position + 5-bit length = LZSS variant based on Okumura's reference implementation

4. **Trace the decompression** — The match copy loop at `0x100001ade`:
   ```
   for k = 0 to match_len + 1:
       c = window[(pos + k) & 0x7ff]    // read: masked correctly
       fputc(c, output)
       window[r] = c                     // write: uses raw r
       r = r + 1                         // BUG: no mask!
   r = r & 0x7ff                         // mask only after loop
   ```

5. **The bug** — When a match copy straddles the `0x7ff` → `0x000` boundary, the window write position `r` exceeds `0x7ff`. Bytes are written to positions `0x800+` in the buffer — valid memory (the buffer is 4096 bytes) but dead space that back-references never read. The window positions that *should* have been updated via wraparound remain filled with stale data. Every subsequent match referencing those positions propagates the corruption.

6. **The fix** — One line change:
   ```
   // BUGGY:
   r = r + 1;              // mask only after loop

   // CORRECT:
   r = (r + 1) & 0x7ff;    // mask inside loop
   ```

7. **Proof** — Wrote both buggy and correct decompressors in Python. Both produce byte-perfect matches against the reference files (5,910,599 bytes each).

## Key Skills Demonstrated

- Full binary reverse engineering without symbols or documentation
- Algorithm identification from constants and structure
- Understanding of LZSS/sliding window compression internals
- Tracing a subtle off-by-one-class bug through assembly
- Writing a complete working decompressor from disassembly alone
- Constructing a mathematical proof (buggy version reproduces the error, correct version produces clean output)

## Run the Solver

```bash
python3 solve_lzss.py
```

Output:
```
BUGGY decompressor...
  Length: 5910599 (expected 5910599)
  PERFECT MATCH with test.uncompressed_incorrectly

CORRECT decompressor...
  Length: 5910599 (expected 5910599)
  PERFECT MATCH with test.txt

Bug confirmed: True
```
