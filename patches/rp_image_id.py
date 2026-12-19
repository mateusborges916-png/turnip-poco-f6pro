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
old = """   trace_start_render_pass(&cmd->trace, &cmd->cs, cmd, cmd->state.framebuffer,
                           cmd->state.tiling, max_samples, clear_cpp,
                           load_cpp, store_cpp, has_depth, ubwc,
                           cmd->state.rp.cb_disable_reason ? cmd->state.rp.cb_disable_reason : "");"""
if s.count(old) != 1:
    sys.exit("[rp_image_id] chamada trace_start_render_pass nao encontrada")
new = """   uint32_t tu_att0 = 0, tu_layer0 = 0;
   if (cmd->state.pass && cmd->state.pass->attachment_count &&
       cmd->state.attachments && cmd->state.attachments[0] &&
       cmd->state.attachments[0]->image) {
      tu_att0 = (uint32_t) cmd->state.attachments[0]->image->iova;
      tu_layer0 = cmd->state.attachments[0]->vk.base_array_layer;
   }
   trace_start_render_pass(&cmd->trace, &cmd->cs, cmd, cmd->state.framebuffer,
                           cmd->state.tiling, max_samples, clear_cpp,
                           load_cpp, store_cpp, has_depth, ubwc,
                           cmd->state.rp.cb_disable_reason ? cmd->state.rp.cb_disable_reason : "",
                           tu_att0, tu_layer0);"""
s = s.replace(old, new)
p.write_text(s)
print("[rp_image_id] patch aplicado (imagem e camada em cada render pass)")
