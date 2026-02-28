# Challenge 1: Packer

**Source:** picoCTF 2024 | **Difficulty:** Easy (100pts) | **Time:** ~2 minutes

## The Challenge

A single binary file. Find the hidden flag.

## What We're Given

- `packer` — 329KB ELF 64-bit x86-64 executable, stripped

## The Process

1. **Identify the binary** — `file packer` shows ELF 64-bit. Running `strings` returns garbage — the binary is packed.

2. **Detect the packer** — `strings packer | grep -i upx` reveals UPX (Ultimate Packer for eXecutables) signatures. UPX is the most common executable compressor.

3. **Unpack** — `upx -d packer -o packer_unpacked` decompresses it (329KB → 852KB).

4. **Extract the flag** — `strings packer_unpacked | grep pico` finds a hex-encoded string.

5. **Decode** — Python `bytes.fromhex()` reveals the flag.

## Flag

```
picoCTF{U9X_UnP4ck1N6_B1n4Ri3S_e190c3f3}
```

## Key Skills Demonstrated

- Binary identification (`file` command)
- Recognizing packed executables
- Using standard unpacking tools
- Basic string extraction and encoding recognition

## Run the Solver

```bash
bash solve.sh
```
