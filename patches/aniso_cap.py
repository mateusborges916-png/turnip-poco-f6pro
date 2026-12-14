#!/usr/bin/env python3
"""Limita o filtro anisotropico a 4x (jogo pede 8x/16x -> recebe 4x).

Menos leituras de textura por pixel = menos trabalho e memoria na GPU.
"""
import re, sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/freedreno/vulkan/tu_sampler.cc"
s = p.read_text()
n = s.count("pCreateInfo->maxAnisotropy")
if n < 1:
    sys.exit("[aniso_cap] maxAnisotropy nao encontrado")
# qualquer formula que o Mesa use passa a ver no maximo 4.0
s = s.replace("pCreateInfo->maxAnisotropy", "MIN2(pCreateInfo->maxAnisotropy, 4.0f)")
print(f"[aniso_cap] {n} uso(s) de maxAnisotropy limitados a 4x")
p.write_text(s)
print("[aniso_cap] patch aplicado (anisotropico max 4x)")
