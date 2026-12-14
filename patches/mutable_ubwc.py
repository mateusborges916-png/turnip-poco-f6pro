#!/usr/bin/env python3
"""Compressao (UBWC) tambem nas imagens 'mutaveis' (que o jogo pode ler em outro formato).

O shadPS4 cria as imagens de cor como mutaveis e sem lista de formatos, entao o
Turnip desliga a compressao nelas na Adreno 740. Aqui a gente trata a 740 como a
750 (ubwc_all_formats_compatible) e mantem a compressao mesmo sem lista.
EXPERIMENTAL: pode causar glitches se a 740 nao aguentar a reinterpretacao.
Desliga com TU_MUTABLE_UBWC=0.
"""
import re, sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/freedreno/vulkan/tu_image.cc"
s = p.read_text()

old1 = "bool mutable_ubwc_fc = device->physical_device->info->props.ubwc_all_formats_compatible;"
if s.count(old1) != 1:
    sys.exit(f"[mutable_ubwc] ancora 1 encontrada {s.count(old1)} vezes")
s = s.replace(old1,
    "const char *tu_mu_env = getenv(\"TU_MUTABLE_UBWC\");\n"
    "         bool tu_mu = !(tu_mu_env && tu_mu_env[0] == '0');\n"
    "         bool mutable_ubwc_fc = tu_mu || device->physical_device->info->props.ubwc_all_formats_compatible;")

pat = re.compile(r"if \(!format_list_ubwc_possible\(device, fmt_list, pCreateInfo\)\)")
if len(pat.findall(s)) != 1:
    sys.exit(f"[mutable_ubwc] ancora 2 encontrada {len(pat.findall(s))} vezes")
s = pat.sub("if (!(tu_mu && !(fmt_list && fmt_list->viewFormatCount)) &&\n"
            "                !format_list_ubwc_possible(device, fmt_list, pCreateInfo))", s)
if "#include <stdlib.h>" not in s:
    s = "#include <stdlib.h>\n" + s
p.write_text(s)
print("[mutable_ubwc] patch aplicado (UBWC em imagens mutaveis sem lista)")
