#!/usr/bin/env python3
"""LTO so no codigo do proprio Turnip (src/freedreno/vulkan).

O LTO global do Mesa (b_lto) quebrou o Uncharted e deu glitches no GoW3.
Aqui so os arquivos do driver Turnip viram bitcode (-flto=thin); o compilador de
shaders (NIR/ir3), o runtime Vulkan e o util continuam compilados do jeito normal.
"""
import re, sys, pathlib

mesa = pathlib.Path(sys.argv[1])
p = mesa / "src/freedreno/vulkan/meson.build"
s = p.read_text()

start = s.index("libvulkan_freedreno = shared_library(")
end = s.index("\n)", start)
block = s[start:end]
orig = block

block, n1 = re.subn(r"(\n\s*c_args\s*:\s*\[)", r"\1'-flto=thin', ", block, count=1)
block, n2 = re.subn(r"(\n\s*cpp_args\s*:\s*\[)", r"\1'-flto=thin', ", block, count=1)
block, n3 = re.subn(r"(\n\s*link_args\s*:\s*\[)", r"\1'-flto=thin', '-O3', ", block, count=1)
if (n1, n2, n3) != (1, 1, 1):
    sys.exit(f"[lto_turnip] ancoras nao encontradas: c={n1} cpp={n2} link={n3}")

s = s[:start] + block + s[end:]
p.write_text(s)
print("[lto_turnip] patch aplicado (LTO so em libvulkan_freedreno)")
