#!/usr/bin/env python3
"""
Challenge 2: picoCTF "Classic Crackme 0x100" (200pts, Medium)

PROCESS:
1. `file crackme100` — ELF 64-bit, not stripped, debug info present
2. Disassemble with objdump -d
3. Extract target string from 6 movabs + 1 mov (little-endian encoded)
4. Identify transformation: 3 rounds of position-dependent Caesar cipher
   using popcount(j % 255) as the shift amount
5. Write algebraic inverse to compute the password

ASSEMBLY KEY POINTS:
- Target string loaded via movabs at main+0x2d through main+0x68
- Three nested loops (outer loop runs 3 times)
- Inner loop: char = 'a' + ((char - 'a' + popcount(j % 255)) % 26)
- Constants 0x55, 0x33, 0x0f are the classic popcount bit manipulation trick
- 0x61 = 'a', mod 26 for alphabet wrapping

Time to solve: ~5 minutes
"""


def popcount(n):
    """Count set bits — same as the binary's 0x55/0x33/0x0f trick."""
    return bin(n).count('1')


# Target string extracted from disassembly (little-endian movabs reconstruction)
target = 'lxpyrvmgduiprervmoqkvfqrblqpvqueeuzmpqgycirxthsjjaw'

# Reverse the cipher: 3 rounds, each round shifts by popcount(j % 255)
# Forward:  out = 'a' + ((in - 'a' + popcount(j % 255)) % 26)
# Reverse:  in  = 'a' + ((out - 'a' - popcount(j % 255)) % 26)

result = list(target)
for round_num in range(3):
    for j in range(len(result)):
        pc = popcount(j % 255)
        val = (ord(result[j]) - ord('a') - pc) % 26
        result[j] = chr(ord('a') + val)

password = ''.join(result)
print(f"Target:   {target}")
print(f"Password: {password}")

# Verify by running the forward transformation
verify = list(password)
for round_num in range(3):
    for j in range(len(verify)):
        pc = popcount(j % 255)
        val = (ord(verify[j]) - ord('a') + pc) % 26
        verify[j] = chr(ord('a') + val)

assert ''.join(verify) == target, "Verification failed!"
print("Verified: forward transform produces the target string.")
