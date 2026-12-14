#!/usr/bin/env python3
"""LTO tambem na biblioteca util do Mesa (hash tables, memoria, strings...).

Usar junto com lto_turnip. O compilador de shaders (NIR/ir3) e o envio/sincronizacao
continuam sem LTO.
"""
import re, sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/util/meson.build"
s = p.read_text()
start = s.index("_libmesa_util = static_library(")
end = s.index("\n)", start)
block = s[start:end]
block, n = re.subn(r"(\n\s*c_args\s*:\s*\[)", r"\1'-flto=thin', ", block, count=1)
if n != 1:
    sys.exit("[lto_util] c_args de mesa_util nao encontrado")
s = s[:start] + block + s[end:]
p.write_text(s)
print("[lto_util] patch aplicado (LTO em mesa_util)")
