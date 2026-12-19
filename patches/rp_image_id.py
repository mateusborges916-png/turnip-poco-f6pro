#!/usr/bin/env python3
"""Medidor: anota no start_render_pass qual imagem (iova) e camada o passe usa.

Serve para saber se os passes de sombra reusam a mesma imagem. So para versoes MEDIDOR.
"""
import sys, pathlib

mesa = pathlib.Path(sys.argv[1])
p = mesa / "src/freedreno/vulkan/tu_tracepoints.py"
s = p.read_text()
old = "          Arg(type='const char *', var='cbDisableReason', c_format='%s'),],"
if s.count(old) != 1:
    sys.exit("[rp_image_id] tracepoint render_pass nao encontrado")
s = s.replace(old, "          Arg(type='const char *', var='cbDisableReason', c_format='%s'),\n"
              "          Arg(type='uint32_t', var='att0', c_format='%x'),\n"
              "          Arg(type='uint32_t', var='layer0', c_format='%u'),],")
p.write_text(s)

p = mesa / "src/freedreno/vulkan/tu_cmd_buffer.cc"
s = p.read_text()
import re
m = list(re.finditer(r"\n(\s*)trace_start_render_pass\(&cmd->trace,.*?\);", s, re.S))
if len(m) != 1:
    sys.exit(f"[rp_image_id] chamada trace_start_render_pass encontrada {len(m)} vezes")
call = m[0].group(0)
ind = m[0].group(1)
pre = (f"\n{ind}uint32_t tu_att0 = 0, tu_layer0 = 0;\n"
       f"{ind}if (cmd->state.pass && cmd->state.pass->attachment_count &&\n"
       f"{ind}    cmd->state.attachments && cmd->state.attachments[0] &&\n"
       f"{ind}    cmd->state.attachments[0]->image) {{\n"
       f"{ind}   tu_att0 = (uint32_t) cmd->state.attachments[0]->image->iova;\n"
       f"{ind}   tu_layer0 = cmd->state.attachments[0]->vk.base_array_layer;\n"
       f"{ind}}}")
newcall = call[:-2] + ",\n" + ind + "                        tu_att0, tu_layer0);"
s = s.replace(call, pre + newcall)
p.write_text(s)
print("[rp_image_id] patch aplicado (imagem e camada em cada render pass)")
