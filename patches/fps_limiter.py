#!/usr/bin/env python3
"""GPU mais fria: limitador de fps automatico embutido no driver.

Ideia: no seu caso a GPU sobra (~68%) e o gargalo e a CPU esquentando. Um jogo
que oscila entre 33 e 45 fps gasta energia (e calor) em quadros que voce mal
percebe, e a oscilacao em si parece engasgo. Este patch segura o jogo no maior
degrau de fps que ele consegue manter de forma estavel (30, 40, 45 ou 60),
o que deixa o ritmo dos quadros regular e reduz calor da CPU e da GPU.

Como mede: para cada quadro, mede quanto tempo o jogo levou para produzi-lo
(sem contar a espera do proprio limitador). Usa o percentil 90 dos ultimos
quadros: se nao cabe no degrau atual, desce na hora; se sobra folga de 15% para
o proximo degrau por 3 segundos, sobe.

Variaveis de ambiente:
  TU_FPS_LIMIT=auto   (padrao neste build) automatico
  TU_FPS_LIMIT=30     fixo em 30 (ou qualquer numero)
  TU_FPS_LIMIT=0      desliga
  TU_FPS_LIMIT_MAX=60 teto do modo automatico (padrao 60)

Uso: fps_limiter.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
src = root / "src/vulkan/runtime/vk_android.c"

LIMITER_C = (pathlib.Path(__file__).parent / "fps_limiter.c").read_text()


def sub(text, old, new, what):
    n = text.count(old)
    if n != 1:
        sys.exit(f"[fps_limiter] ancora '{what}' encontrada {n} vezes (esperado 1)")
    return text.replace(old, new)


c = src.read_text()
c = sub(c,
        "VKAPI_ATTR VkResult VKAPI_CALL\nvk_common_QueueSignalReleaseImageANDROID(",
        LIMITER_C + "\nVKAPI_ATTR VkResult VKAPI_CALL\nvk_common_QueueSignalReleaseImageANDROID(",
        "funcao de present")
c = sub(c,
        "   VkResult result;\n\n   if (waitSemaphoreCount == 0) {\n      *pNativeFenceFd = -1;",
        "   VkResult result;\n\n   fria_frame_limiter();\n\n   if (waitSemaphoreCount == 0) {\n      *pNativeFenceFd = -1;",
        "inicio do present")
src.write_text(c)
print("[fps_limiter] patch aplicado")
