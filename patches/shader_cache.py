#!/usr/bin/env python3
"""Cache de shaders em disco ligado no Android.

No Android o Mesa vem com o cache de shaders em disco DESLIGADO por padrao
(src/util/disk_cache_os.c: "Disk cache is not enabled by default for android").
Resultado: cada vez que voce abre o jogo, shaders que o driver ja compilou antes
podem ser compilados de novo, o que causa engasgos.

Este patch liga o cache e escolhe sozinho uma pasta gravavel do app. Como o cache
e marcado com a versao exata do driver, outra pessoa com o mesmo celular e o mesmo
.zip pode copiar a pasta e aproveitar os shaders prontos.

Variaveis:
  TU_SHADER_CACHE_DIR=/pasta    escolhe a pasta (ex.: para compartilhar)
  MESA_SHADER_CACHE_DISABLE=true desliga o cache

Uso: shader_cache.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
dev = root / "src/freedreno/vulkan/tu_device.cc"
os_c = root / "src/util/disk_cache_os.c"
if "disk cache is not enabled by default for android" not in os_c.read_text().lower():
    print("[shader_cache] aviso: texto esperado nao encontrado em disk_cache_os.c (o Mesa pode ter mudado)")

CODE = r'''

/* ---- Cache de shaders em disco no Android (patch Poco F6 Pro) ---- */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static bool
tu_sc_try_dir(const char *base, const char *suffix, char *out, size_t out_size)
{
   if (!base || !*base)
      return false;
   char dir[512];
   snprintf(dir, sizeof(dir), "%s%s", base, suffix);
   mkdir(base, 0755);
   if (mkdir(dir, 0755) != 0 && errno != EEXIST)
      return false;
   char probe[600];
   snprintf(probe, sizeof(probe), "%s/.probe", dir);
   FILE *f = fopen(probe, "w");
   if (!f)
      return false;
   fclose(f);
   unlink(probe);
   snprintf(out, out_size, "%s", dir);
   return true;
}

__attribute__((constructor)) static void
tu_shader_cache_enable(void)
{
   const char *dis = getenv("MESA_SHADER_CACHE_DISABLE");
   if (dis && (dis[0] == 't' || dis[0] == '1' || dis[0] == 'y'))
      return;

   char dir[512] = { 0 };
   const char *user = getenv("TU_SHADER_CACHE_DIR");
   const char *mesa = getenv("MESA_SHADER_CACHE_DIR");
   const char *xdg = getenv("XDG_CACHE_HOME");
   const char *home = getenv("HOME");
   const char *tmp = getenv("TMPDIR");

   bool ok = (user && tu_sc_try_dir(user, "", dir, sizeof(dir))) ||
             (mesa && tu_sc_try_dir(mesa, "", dir, sizeof(dir))) ||
             (xdg && tu_sc_try_dir(xdg, "/turnip_shader_cache", dir, sizeof(dir)));
   if (!ok && home) {
      char base[512];
      snprintf(base, sizeof(base), "%s/.cache", home);
      ok = tu_sc_try_dir(base, "/turnip_shader_cache", dir, sizeof(dir));
   }
   if (!ok) {
      /* App Android comum: /data/data/<pacote>/cache */
      char pkg[256] = { 0 };
      FILE *f = fopen("/proc/self/cmdline", "r");
      if (f) {
         size_t n = fread(pkg, 1, sizeof(pkg) - 1, f);
         fclose(f);
         pkg[n] = 0;
         char *colon = strchr(pkg, ':');
         if (colon)
            *colon = 0;
         if (pkg[0] && !strchr(pkg, '/')) {
            char base[512];
            snprintf(base, sizeof(base), "/data/data/%s/cache", pkg);
            ok = tu_sc_try_dir(base, "/turnip_shader_cache", dir, sizeof(dir));
         }
      }
   }
   if (!ok && tmp)
      ok = tu_sc_try_dir(tmp, "/turnip_shader_cache", dir, sizeof(dir));
   if (!ok)
      return; /* sem pasta gravavel: fica como o Mesa padrao (desligado) */

   setenv("MESA_SHADER_CACHE_DIR", dir, 1);
   setenv("MESA_SHADER_CACHE_DISABLE", "false", 0);
}
/* ---- fim do cache de shaders ---- */
'''

text = dev.read_text()
if "tu_shader_cache_enable" in text:
    sys.exit("[shader_cache] ja aplicado")
dev.write_text(text + CODE)
print("[shader_cache] patch aplicado")
