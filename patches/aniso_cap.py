#!/usr/bin/env python3
"""Limita o filtro anisotropico a 4x (jogo pede 8x/16x -> recebe 4x).

Menos leituras de textura por pixel = menos trabalho e memoria na GPU.
"""
import re, sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/freedreno/vulkan/tu_sampler.cc"
s = p.read_text()
old = "MIN2((uint32_t)pCreateInfo->maxAnisotropy >> 1, 8)"
if s.count(old) != 1:
    sys.exit(f"[aniso_cap] ancora encontrada {s.count(old)} vezes")
# >>1 e limite 2 -> util_last_bit(2) = 2 = 4x
s = s.replace(old, "MIN2((uint32_t)pCreateInfo->maxAnisotropy >> 1, 2)")
p.write_text(s)
print("[aniso_cap] patch aplicado (anisotropico max 4x)")
