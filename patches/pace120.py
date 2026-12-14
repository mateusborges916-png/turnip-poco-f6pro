#!/usr/bin/env python3
"""Limitador casado com a tela de 120 Hz: so usa FPS que dividem 120 certinho.

30/40/60/120 (sai 45, 72 e 90, que deixam quadros com duracao desigual).
Aplicar depois de fps_limiter.
"""
import sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/vulkan/runtime/vk_android.c"
s = p.read_text()
old = "static const int fria_levels[] = { 30, 40, 45, 60, 72, 90, 120 };"
if s.count(old) != 1:
    sys.exit(f"[pace120] niveis do limitador encontrados {s.count(old)} vezes (fps_limiter aplicado antes?)")
s = s.replace(old, "static const int fria_levels[] = { 30, 40, 60, 120 };")
p.write_text(s)
print("[pace120] patch aplicado (niveis 30/40/60/120)")
