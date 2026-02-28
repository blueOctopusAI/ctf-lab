#!/usr/bin/env python3
"""
Challenge 3: challenges.re #47 — LZSS Compression Bug (Level 3, Hard)

PROCESS:
1. `file compressor` — Mach-O 64-bit x86-64, no symbols
2. Compared test.txt vs test.uncompressed_incorrectly — first error at byte 2392,
   33% of bytes corrupted. Cascading errors = classic LZ offset bug.
3. Full disassembly (563 lines). Identified 9 functions by tracing call graph.
4. Recognized LZSS from constants: 0x800 window, 0x7ff mask, 0x7df initial position,
   11-bit position + 5-bit length encoding. Based on Okumura's reference implementation.
5. Traced decompression function at 0x100001a10. Found the match copy loop increments
   the window write position `r` WITHOUT masking with & 0x7ff inside the loop.
   The mask only happens AFTER the entire match is copied.
6. When a match straddles the 0x7ff->0x000 boundary, bytes are written to 0x800+
   (dead space). Window positions that should have wrapped remain stale.
   Every subsequent back-reference to those positions propagates the error.
7. Wrote both buggy and correct decompressors. Both produce byte-perfect output
   matching the provided reference files (5,910,599 bytes each).

THE BUG (decompression match copy loop, 0x100001ade-0x100001b3c):
  BUGGY:   window[r] = c;  r = r + 1;          // mask after loop only
  CORRECT: window[r] = c;  r = (r + 1) & 0x7ff; // mask inside loop

Time to solve: ~15 minutes
"""

def decompress(data, buggy=True):
    N = 0x800      # window size (2048)
    MASK = 0x7ff
    BUF_SIZE = 0x1000  # actual buffer is 4096 bytes in the binary
    
    window = bytearray(b' ' * BUF_SIZE)  # larger buffer to simulate C behavior
    r = 0x7df
    output = bytearray()
    
    bit_buf = 0
    bits_left = 0
    pos = 0
    
    def read_bits(n):
        nonlocal bit_buf, bits_left, pos
        result = 0
        for _ in range(n):
            if bits_left == 0:
                if pos >= len(data):
                    return -1
                bit_buf = data[pos]
                pos += 1
                bits_left = 0x80
            result <<= 1
            if bit_buf & bits_left:
                result |= 1
            bits_left >>= 1
        return result
    
    while True:
        flag = read_bits(1)
        if flag == -1:
            break
        
        if flag:  # literal
            c = read_bits(8)
            if c == -1:
                break
            output.append(c)
            window[r] = c
            r = (r + 1) & MASK
        else:  # match
            match_pos = read_bits(11)
            if match_pos == -1:
                break
            match_len = read_bits(5)
            if match_len == -1:
                break
            
            for k in range(match_len + 2):
                c = window[(match_pos + k) & MASK]
                output.append(c)
                
                if buggy:
                    window[r] = c  # writes to potentially wrong position
                    r = r + 1
                else:
                    window[r & MASK] = c
                    r = (r + 1) & MASK
            
            if buggy:
                r = r & MASK
    
    return bytes(output)


import os
script_dir = os.path.dirname(os.path.abspath(__file__))

with open(os.path.join(script_dir, 'test.compressed'), 'rb') as f:
    compressed = f.read()
with open(os.path.join(script_dir, 'test.txt'), 'rb') as f:
    correct_output = f.read()
with open(os.path.join(script_dir, 'test.uncompressed_incorrectly'), 'rb') as f:
    buggy_output = f.read()

# Test buggy
print("BUGGY decompressor...")
my_buggy = decompress(compressed, buggy=True)
print(f"  Length: {len(my_buggy)} (expected {len(buggy_output)})")
match_buggy = my_buggy == buggy_output
if not match_buggy:
    # Check first 10K
    for i in range(min(10000, len(my_buggy), len(buggy_output))):
        if my_buggy[i] != buggy_output[i]:
            print(f"  First mismatch at byte {i}")
            print(f"  Mine:   {my_buggy[max(0,i-5):i+10]}")
            print(f"  Theirs: {buggy_output[max(0,i-5):i+10]}")
            break
    else:
        print("  First 10K match")
else:
    print("  PERFECT MATCH with test.uncompressed_incorrectly")

# Test correct
print("\nCORRECT decompressor...")
my_correct = decompress(compressed, buggy=False)
print(f"  Length: {len(my_correct)} (expected {len(correct_output)})")
match_correct = my_correct == correct_output
if not match_correct:
    for i in range(min(10000, len(my_correct), len(correct_output))):
        if my_correct[i] != correct_output[i]:
            print(f"  First mismatch at byte {i}")
            print(f"  Mine:   {my_correct[max(0,i-5):i+10]}")
            print(f"  Theirs: {correct_output[max(0,i-5):i+10]}")
            break
    else:
        print("  First 10K match")
else:
    print("  PERFECT MATCH with test.txt")

print(f"\nBug confirmed: {match_buggy and match_correct}")
