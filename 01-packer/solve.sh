#!/bin/bash
# Challenge 1: picoCTF "Packer" (100pts, Easy)
#
# PROCESS:
# 1. `file packer` reveals ELF 64-bit x86-64
# 2. `strings packer | grep -i upx` reveals UPX packing
# 3. Unpack with `upx -d`
# 4. `strings` on unpacked binary reveals hex-encoded flag
# 5. Decode hex to ASCII
#
# Time to solve: ~2 minutes

echo "=== Step 1: Identify the binary ==="
file packer

echo -e "\n=== Step 2: Detect UPX packing ==="
strings packer | grep -i "upx" | head -5

echo -e "\n=== Step 3: Unpack ==="
# Already done: upx -d packer -o packer_unpacked

echo -e "\n=== Step 4: Extract flag ==="
strings packer_unpacked | grep -i "pico"

echo -e "\n=== Step 5: Decode hex flag ==="
python3 -c "
flag_hex = '7069636f4354467b5539585f556e5034636b314e365f42316e345269335f65313930633366337d'
print(bytes.fromhex(flag_hex).decode())
"
