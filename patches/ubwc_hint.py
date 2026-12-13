#!/usr/bin/env python3
"""Compressao UBWC de volta, com o ajuste certo para o firmware do Adreno 740.

O God of War 3 tinha listras e a solucao foi desligar a compressao de imagem da GPU (noubwc). Isso
deixa cada quadro mais pesado na memoria. O Mesa avisa (freedreno_devices.py, a7xx_gen2) que o Adreno
740 tem duas versoes de firmware: a antiga sem o "TP UBWC flag hint" e a nova com ele, e o Turnip
usa o padrao antigo. Se o firmware do seu Poco for o novo, a GPU le as imagens comprimidas do jeito
errado, o que pode ser justamente a causa das listras. Este patch liga o hint e tira o noubwc do
perfil do God of War 3.

Precisa vir DEPOIS de game_profiles na lista de patches.
Voltar ao antigo: FD_DEV_FEATURES=enable_tp_ubwc_flag_hint=0 e TU_DEBUG=noubwc.

Uso: ubwc_hint.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
devices = (root / "src/freedreno/common/freedreno_devices.py").read_text()
if "enable_tp_ubwc_flag_hint" not in devices:
    sys.exit("[ubwc_hint] esta versao do Mesa nao tem enable_tp_ubwc_flag_hint")

dev = root / "src/freedreno/vulkan/tu_device.cc"
text = dev.read_text()
old = '{ { "TU_DEBUG", "noubwc" }, { NULL, NULL } } },'
if text.count(old) != 1:
    sys.exit("[ubwc_hint] perfil do God of War 3 nao encontrado (aplique game_profiles antes)")
text = text.replace(old, '{ { NULL, NULL } } },')
text += r'''

/* ---- UBWC flag hint do firmware novo do Adreno 740 (patch Poco F6 Pro) ---- */
#include <stdlib.h>
__attribute__((constructor)) static void
tu_ubwc_hint_default(void)
{
   setenv("FD_DEV_FEATURES", "enable_tp_ubwc_flag_hint=1", 0);
}
'''
dev.write_text(text)
print("[ubwc_hint] patch aplicado (noubwc removido do perfil do GoW3)")
