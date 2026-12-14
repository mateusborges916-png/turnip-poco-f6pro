#!/usr/bin/env python3
"""Versao MEDIDOR: grava quanto tempo a GPU gasta em cada parte do quadro.

- Liga o u_trace do Mesa em CSV (MESA_GPU_TRACES=print_csv).
- Grava em turnip_medicao_<pacote>.csv na primeira pasta gravavel:
  /sdcard/Documents, /sdcard/Download, /sdcard/Android/data/<pacote>/files.
- Conta os quadros no present do Android (o WSI do Mesa nao roda no Android).
- So grava 0,5 s a cada 20 s (relogio da GPU) e para em ~60 MB.
Aplicar depois de fps_limiter.
"""
import sys, pathlib

mesa = pathlib.Path(sys.argv[1])

# 1) contar quadros no present
p = mesa / "src/vulkan/runtime/vk_android.c"
s = p.read_text()
old = "   fria_frame_limiter();\n"
if s.count(old) != 1:
    sys.exit("[medidor] chamada do limitador nao encontrada (fps_limiter antes?)")
s = s.replace(old, old + "   __atomic_fetch_add(&device->current_frame, 1, __ATOMIC_RELAXED);\n")
p.write_text(s)

# 2) amostragem: 1 de cada 30 quadros no CSV
p = mesa / "src/util/perf/u_trace.c"
s = p.read_text()
old = "   fprintf(utctx->out, \"%u,%u,%\"PRIu64\",%s,\",\n"
if s.count(old) != 1:
    sys.exit("[medidor] print_csv_event nao encontrado")
# janela por tempo (relogio da GPU): grava 0,5 s a cada 20 s, e para em ~60 MB
gate = (
    "   {\n"
    "      if (ftell(utctx->out) > 60l * 1024 * 1024)\n"
    "         return;\n"
    "      if ((ns / 500000000ull) % 40 != 0)\n"
    "         return;\n"
    "   }\n"
)
s = s.replace(old, gate + old)
p.write_text(s)

# 3) escolher a pasta e ligar o rastreamento
p = mesa / "src/freedreno/vulkan/tu_device.cc"
s = p.read_text()
s += r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
__attribute__((constructor)) static void
tu_medidor_init(void)
{
   if (getenv("MESA_GPU_TRACES"))
      return;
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
   static char path[512];
   for (int i = 0; i < 3; i++) {
      snprintf(path, sizeof(path), "%s/turnip_medicao_%s.csv", dirs[i], pkg);
      FILE *f = fopen(path, "w");
      if (f) {
         fclose(f);
         setenv("MESA_GPU_TRACEFILE", path, 1);
         setenv("MESA_GPU_TRACES", "print_csv", 1);
         return;
      }
   }
}
'''
p.write_text(s)
print("[medidor] patch aplicado (u_trace CSV, 0,5 s a cada 20 s, max ~60 MB)")
