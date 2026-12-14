#!/usr/bin/env python3
"""Compilador de shaders prefere grupos (waves) de 64 em vez de 128.

Menos desperdicio quando o shader tem desvios (if/else) que dividem o grupo.
Desliga com IR3_SHADER_DEBUG definido pelo usuario (ex.: IR3_SHADER_DEBUG=).
"""
import sys, pathlib

dev = pathlib.Path(sys.argv[1]) / "src/freedreno/vulkan/tu_device.cc"
text = dev.read_text()
if "tu_thread64_default" in text:
    sys.exit("[thread64] ja aplicado")
text += '''
#include <stdlib.h>
__attribute__((constructor)) static void
tu_thread64_default(void)
{
   setenv("IR3_SHADER_DEBUG", "thread64", 0);
}
'''
dev.write_text(text)
print("[thread64] patch aplicado (waves de 64 por padrao)")
