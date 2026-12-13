#!/usr/bin/env python3
"""Prefere desenhar pela GMEM (memoria interna da GPU).

Liga o algoritmo "prefer_gmem" do autotune do Turnip oficial (regra fixa, nao o "profiled" que
trocava de modo a cada quadro). A GPU desenha cada pedaco da tela na memoria interna e so manda o
resultado para a memoria principal: menos trafego de memoria, menos calor. Util quando a compressao
UBWC esta desligada (noubwc, God of War 3).

Mudar: TU_AUTOTUNE_ALGO=bandwidth (padrao oficial) ou prefer_sysmem.

Uso: prefer_gmem.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
at = (root / "src/freedreno/vulkan/tu_autotune.cc").read_text()
if '"prefer_gmem"' not in at:
    sys.exit("[prefer_gmem] esta versao do Mesa nao tem TU_AUTOTUNE_ALGO=prefer_gmem")

dev = root / "src/freedreno/vulkan/tu_device.cc"
dev.write_text(dev.read_text() + r'''

/* ---- Prefere GMEM (patch Poco F6 Pro) ---- */
#include <stdlib.h>
__attribute__((constructor)) static void
tu_prefer_gmem_default(void)
{
   setenv("TU_AUTOTUNE_ALGO", "prefer_gmem", 0);
}
''')
print("[prefer_gmem] patch aplicado")
