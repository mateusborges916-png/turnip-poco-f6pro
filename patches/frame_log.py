#!/usr/bin/env python3
"""Medidor de ritmo: grava o tempo de cada quadro e o nivel do limitador.

Arquivo turnip_quadros_<pacote>.csv em Documents, Download ou Android/data/<pacote>/files.
Colunas: t_ns (saida do quadro), trabalho_ns, fps_alvo. Para em 200 mil quadros.
Aplicar depois de fps_limiter (e de pace120, se usado).
"""
import sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/vulkan/runtime/vk_android.c"
s = p.read_text()

anchor = "static void\nfria_frame_limiter(void)\n{"
if s.count(anchor) != 1:
    sys.exit("[frame_log] funcao do limitador nao encontrada (fps_limiter antes?)")
logger = r'''#include <stdio.h>
#include <sys/stat.h>
static FILE *fria_log_f;
static int fria_log_state; /* 0 = nao aberto, 1 = aberto, 2 = falhou/cheio */
static unsigned fria_log_n;
static void
fria_log(int64_t t, int64_t work, int fps)
{
   if (fria_log_state == 2)
      return;
   if (fria_log_state == 0) {
      fria_log_state = 2;
      char pkg[128] = "jogo";
      FILE *c = fopen("/proc/self/cmdline", "r");
      if (c) {
         size_t n = fread(pkg, 1, sizeof(pkg) - 1, c);
         pkg[n] = 0;
         fclose(c);
         for (char *q = pkg; *q; q++)
            if (*q == ':' || *q == '/') *q = '_';
         if (!pkg[0]) strcpy(pkg, "jogo");
      }
      char dirs[3][256];
      snprintf(dirs[0], 256, "/sdcard/Documents");
      snprintf(dirs[1], 256, "/sdcard/Download");
      snprintf(dirs[2], 256, "/sdcard/Android/data/%s/files", pkg);
      mkdir(dirs[2], 0775);
      for (int i = 0; i < 3 && !fria_log_f; i++) {
         char path[512];
         snprintf(path, sizeof(path), "%s/turnip_quadros_%s.csv", dirs[i], pkg);
         fria_log_f = fopen(path, "w");
      }
      if (!fria_log_f)
         return;
      fprintf(fria_log_f, "# niveis:");
      for (int i = 0; i < FRIA_NUM_LEVELS; i++)
         fprintf(fria_log_f, " %d", fria_levels[i]);
      fprintf(fria_log_f, "\nt_ns,trabalho_ns,fps_alvo\n");
      fria_log_state = 1;
   }
   fprintf(fria_log_f, "%lld,%lld,%d\n", (long long)t, (long long)work, fps);
   if (++fria_log_n % 300 == 0)
      fflush(fria_log_f);
   if (fria_log_n >= 200000) {
      fclose(fria_log_f);
      fria_log_f = NULL;
      fria_log_state = 2;
   }
}

'''
s = s.replace(anchor, logger + anchor)

old = "   fria.last_exit = (after - target < FRIA_NS / fps / 4 && now < target) ? target : after;\n   pthread_mutex_unlock(&fria.lock);"
if s.count(old) != 1:
    sys.exit("[frame_log] fim do limitador nao encontrado")
s = s.replace(old, "   fria.last_exit = (after - target < FRIA_NS / fps / 4 && now < target) ? target : after;\n   fria_log(after, work, fps);\n   pthread_mutex_unlock(&fria.lock);")
p.write_text(s)
print("[frame_log] patch aplicado (tempo de cada quadro em turnip_quadros_*.csv)")
