#!/usr/bin/env python3
"""GPU no clock maximo enquanto o jogo desenha (como os consoles).

O kernel da GPU do Android (KGSL) tem um recurso que o driver oficial da Qualcomm usa e o Turnip nao:
a "restricao de energia" por contexto (KGSL_PROP_PWR_CONSTRAINT). O driver diz ao kernel "enquanto
este trabalho estiver na GPU, use o nivel de clock X". Cada envio de quadro marcado com
KGSL_CMDBATCH_PWR_CONSTRAINT renova o pedido; quando o trabalho termina, o kernel volta ao normal.
Nao precisa de root (o kernel nao exige permissao para isso).

TU_GPU_BOOST=max      clock maximo (padrao neste build)
TU_GPU_BOOST=85       piso de 85% do clock maximo (2 a 100)
TU_GPU_BOOST=0        desliga

Uso: gpu_boost.py <pasta-do-mesa>
"""
import pathlib
import sys

root = pathlib.Path(sys.argv[1])
src = root / "src/freedreno/vulkan/tu_knl_kgsl.cc"
c = src.read_text()


def sub(text, old, new, what):
    n = text.count(old)
    if n != 1:
        sys.exit(f"[gpu_boost] ancora '{what}' encontrada {n} vezes (esperado 1)")
    return text.replace(old, new)


HELPER = r'''
/* ---- GPU no clock maximo durante o jogo (patch Poco F6 Pro) ---- */
static int tu_gpu_boost_level = -2; /* -2 nao lido, -1 desligado, senao subtipo do KGSL */
static bool tu_gpu_boost_ok = false;

static int
tu_gpu_boost_get_level(void)
{
   if (tu_gpu_boost_level == -2) {
      const char *env = getenv("TU_GPU_BOOST");
      if (!env || !*env || !strcmp(env, "max")) {
         tu_gpu_boost_level = KGSL_CONSTRAINT_PWR_MAX;
      } else {
         int v = atoi(env);
         if (v >= KGSL_CONSTRAINT_PWR_PERC_MIN && v <= KGSL_CONSTRAINT_PWR_PERC_MAX)
            tu_gpu_boost_level = v;
         else
            tu_gpu_boost_level = -1;
      }
   }
   return tu_gpu_boost_level;
}

static void
tu_gpu_boost_setup(int fd, uint32_t context_id)
{
   int level = tu_gpu_boost_get_level();
   if (level < 0)
      return;

   struct kgsl_device_constraint_pwrlevel pwr = { .level = (unsigned int) level };
   struct kgsl_device_constraint constraint = {
      .type = KGSL_CONSTRAINT_PWRLEVEL,
      .context_id = context_id,
      .data = &pwr,
      .size = sizeof(pwr),
   };
   struct kgsl_device_getproperty prop = {
      .type = KGSL_PROP_PWR_CONSTRAINT,
      .value = &constraint,
      .sizebytes = sizeof(constraint),
   };
   if (ioctl(fd, IOCTL_KGSL_SETPROPERTY, &prop) == 0) {
      if (!tu_gpu_boost_ok)
         mesa_logi("gpu-boost: clock da GPU pedido no nivel %d durante o jogo", level);
      tu_gpu_boost_ok = true;
   } else {
      mesa_logw("gpu-boost: o kernel recusou o pedido de clock (errno %d)", errno);
   }
}
/* ---- fim gpu-boost ---- */

static int
kgsl_submitqueue_new(struct tu_device *dev, struct tu_queue *queue)
'''

import re

# Funcoes auxiliares logo depois do ultimo #include do arquivo.
lines = c.split("\n")
last_inc = max(i for i, l in enumerate(lines[:200]) if l.startswith("#include"))
lines.insert(last_inc + 1, HELPER.replace(
    "\nstatic int\nkgsl_submitqueue_new(struct tu_device *dev, struct tu_queue *queue)\n", "\n"))
c = "\n".join(lines)

# Depois de criar o contexto da GPU, faz o pedido de clock.
c, n = re.subn(r"(\n(\s*)queue->msm_queue_id = req\.drawctxt_id;\n)",
               r"\1\2tu_gpu_boost_setup(dev->physical_device->local_fd, req.drawctxt_id);\n", c)
if n != 1:
    sys.exit(f"[gpu_boost] criacao do contexto encontrada {n} vezes (esperado 1)")

# Em cada envio de comandos (IOCTL_KGSL_GPU_COMMAND com 'req'), marca o pedido de clock.
c, n = re.subn(r"(\n([ \t]*)(?:ret = |int ret = )?safe_ioctl\([^;]*?IOCTL_KGSL_GPU_COMMAND,\s*&req\);)",
               r"\n\2if (tu_gpu_boost_ok)\n\2   req.flags |= KGSL_CMDBATCH_PWR_CONSTRAINT;\1", c)
if n < 1:
    sys.exit("[gpu_boost] envio IOCTL_KGSL_GPU_COMMAND nao encontrado")
print(f"[gpu_boost] {n} ponto(s) de envio marcados")

if "#include <errno.h>" not in c:
    c = "#include <errno.h>\n" + c
src.write_text(c)
print("[gpu_boost] patch aplicado")
