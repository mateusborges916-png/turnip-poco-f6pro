#!/usr/bin/env python3
"""Perfis automaticos por jogo (como os drivers de PC).

Ao carregar, o driver olha o nome do processo (/proc/self/cmdline) e liga sozinho
os ajustes que ja testamos para cada jogo. Nada e forcado: se voce (ou o app)
definir a variavel por conta propria, ela vence.

  God of War 3 (port)   -> TU_DEBUG=noubwc            (corrige as listras)
  Uncharted (port PS4)  -> nada por enquanto (a correcao de SSBO era para a versao de PC)

Desligar os perfis: TU_GAME_PROFILES=0

Uso: game_profiles.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
dev = root / "src/freedreno/vulkan/tu_device.cc"
if "tu_game_profiles_apply" in dev.read_text():
    sys.exit("[game_profiles] ja aplicado")

CODE = r'''

/* ---- Perfis automaticos por jogo (patch Poco F6 Pro) ---- */
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct tu_game_profile {
   const char *name;
   const char *match[8]; /* pedacos do nome do processo, em minusculas */
   const char *env[4][2];
};

static const struct tu_game_profile tu_game_profiles[] = {
   { "God of War 3",
     { "gow3", "godofwar", "god_of_war", "cusa01740", NULL },
     { { "TU_DEBUG", "noubwc" }, { NULL, NULL } } },
   /* Uncharted: a correcao de SSBO do Banners-Turnip e para a versao de PC (DX12). O Mateus joga o
    * port do PS4 (shadPS4), entao nada e ligado por enquanto. Para testar: tu_enable_ssbo_emulation=true */
};

__attribute__((constructor)) static void
tu_game_profiles_apply(void)
{
   const char *off = getenv("TU_GAME_PROFILES");
   if (off && off[0] == '0')
      return;

   char buf[1024] = { 0 };
   FILE *f = fopen("/proc/self/cmdline", "r");
   if (!f)
      return;
   size_t n = fread(buf, 1, sizeof(buf) - 1, f);
   fclose(f);
   for (size_t i = 0; i < n; i++)
      buf[i] = buf[i] ? (char) tolower((unsigned char) buf[i]) : ' ';
   buf[n] = 0;

   for (size_t p = 0; p < sizeof(tu_game_profiles) / sizeof(tu_game_profiles[0]); p++) {
      const struct tu_game_profile *prof = &tu_game_profiles[p];
      bool hit = false;
      for (int m = 0; prof->match[m] && !hit; m++)
         hit = strstr(buf, prof->match[m]) != NULL;
      if (!hit)
         continue;
      for (int e = 0; prof->env[e][0]; e++)
         setenv(prof->env[e][0], prof->env[e][1], 0);
      mesa_logi("perfil de jogo: %s", prof->name);
      return;
   }
}
/* ---- fim dos perfis ---- */
'''

dev.write_text(dev.read_text() + CODE)
print("[game_profiles] patch aplicado")
