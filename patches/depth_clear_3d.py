#!/usr/bin/env python3
"""Limpa profundidade/estencil no modo sysmem pelo caminho 3D (r3d) em vez do 2D (r2d).

Experimento para medir qual e mais rapido na Adreno 740. Desliga com TU_DEPTH_CLEAR_3D=0.
"""
import sys, pathlib

p = pathlib.Path(sys.argv[1]) / "src/freedreno/vulkan/tu_clear_blit.cc"
s = p.read_text()
old = """   if (cmd->state.pass->attachments[a].samples > 1)
      ops = &r3d_ops<CHIP>;
   bool e5b9g9r9_as_u32 ="""
if s.count(old) != 1:
    sys.exit(f"[depth_clear_3d] ancora encontrada {s.count(old)} vezes")
new = """   if (cmd->state.pass->attachments[a].samples > 1)
      ops = &r3d_ops<CHIP>;
   {
      static int tu_dc3d = -1;
      if (tu_dc3d < 0) {
         const char *e = getenv("TU_DEPTH_CLEAR_3D");
         tu_dc3d = !(e && e[0] == '0');
      }
      if (tu_dc3d && (vk_format_is_depth_or_stencil(vk_format) || separate_ds))
         ops = &r3d_ops<CHIP>;
   }
   bool e5b9g9r9_as_u32 ="""
s = s.replace(old, new)
if "#include <stdlib.h>" not in s:
    s = "#include <stdlib.h>\n" + s
p.write_text(s)
print("[depth_clear_3d] patch aplicado (limpeza de profundidade pelo 3D)")
