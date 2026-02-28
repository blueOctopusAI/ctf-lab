# Challenge 2: Classic Crackme 0x100

**Source:** picoCTF 2024 | **Difficulty:** Medium (200pts) | **Time:** ~5 minutes

## The Challenge

A password-checking program. Find the correct password without brute force.

## What We're Given

- `crackme100` — 19KB ELF 64-bit x86-64, not stripped, with debug info

## The Process

1. **Disassemble** — `objdump -d crackme100` gives us readable assembly with symbol names.

2. **Extract the target string** — Six `movabs` instructions load a 51-character string into a stack buffer using little-endian encoding. Manually reconstructed: `lxpyrvmgduiprervmoqkvfqrblqpvqueeuzmpqgycirxthsjjaw`

3. **Identify the cipher** — The comparison loop runs 3 rounds over each character. Each round applies:
   ```
   char = 'a' + ((char - 'a' + popcount(j % 255)) % 26)
   ```
   The `popcount` (population count / number of set bits) is implemented with the classic bit manipulation trick using constants `0x55`, `0x33`, `0x0f`.

4. **Reverse the math** — Since the forward operation adds `popcount(j % 255)`, the inverse subtracts it:
   ```
   char = 'a' + ((char - 'a' - popcount(j % 255)) % 26)
   ```
   Apply 3 rounds of the inverse to get the original password.

5. **Verify** — Run the forward transform on our answer to confirm it produces the target string.

## Password

```
lumsopgxaocglvijjikbpwhfvchdmeipbotdjhxmwzilkvgudrn
```

## Key Skills Demonstrated

- x86-64 disassembly reading
- Little-endian data reconstruction from `movabs` instructions
- Identifying `popcount` from its bit manipulation pattern (0x55/0x33/0x0f)
- Algebraic cipher inversion
- Mathematical verification of the solution

## Run the Solver

```bash
python3 solve.py
```
