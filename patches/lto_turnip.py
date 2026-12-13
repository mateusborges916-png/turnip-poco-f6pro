#!/usr/bin/env python3
"""LTO so no codigo do proprio Turnip (src/freedreno/vulkan).

O LTO global do Mesa (b_lto) quebrou o Uncharted e deu glitches no GoW3.
Aqui so os arquivos do driver Turnip viram bitcode (-flto=thin); o compilador de
shaders (NIR/ir3), o runtime Vulkan e o util continuam compilados do jeito normal.
"""
import re, sys, pathlib

mesa = pathlib.Path(sys.argv[1])
p = mesa / "src/freedreno/vulkan/meson.build"
s = p.read_text()

start = s.index("libvulkan_freedreno = shared_library(")
end = s.index("\n)", start)
block = s[start:end]
orig = block

block, n1 = re.subn(r"(\n\s*c_args\s*:\s*\[)", r"\1'-flto=thin', ", block, count=1)
block, n2 = re.subn(r"(\n\s*cpp_args\s*:\s*\[)", r"\1'-flto=thin', ", block, count=1)
block, n3 = re.subn(r"(\n\s*link_args\s*:\s*\[)", r"\1'-flto=thin', '-O3', ", block, count=1)
if (n1, n2, n3) != (1, 1, 1):
    sys.exit(f"[lto_turnip] ancoras nao encontradas: c={n1} cpp={n2} link={n3}")

s = s[:start] + block + s[end:]
p.write_text(s)
print("[lto_turnip] patch aplicado (LTO so em libvulkan_freedreno)")

# --- Parte 2: arquivos de envio/sincronizacao ficam FORA do LTO -------------
# (tu_device, tu_knl, tu_knl_kgsl, tu_queue, tu_wsi). Eles viram uma biblioteca
# estatica compilada normalmente e entram no driver com link_whole.
s = p.read_text()
def sub1(old, new):
    global s
    if s.count(old) != 1:
        sys.exit(f"[lto_turnip] ancora '{old}' encontrada {s.count(old)} vezes")
    s = s.replace(old, new)

for name in ("tu_device.cc", "tu_knl.cc", "tu_queue.cc"):
    s2, n = re.subn(r"\n(\s*)'%s',\n" % re.escape(name), "\n", s, count=1)
    if n != 1:
        sys.exit(f"[lto_turnip] {name} nao encontrado na lista")
    s = s2
sub1("libtu_files = files(", "tu_nolto_files = files('tu_device.cc', 'tu_knl.cc', 'tu_queue.cc')\nlibtu_files = files(")
sub1("libtu_files += 'tu_wsi.cc'", "tu_nolto_files += files('tu_wsi.cc')")
sub1("libtu_files += files('tu_knl_kgsl.cc')", "tu_nolto_files += files('tu_knl_kgsl.cc')")

start = s.index("libvulkan_freedreno = shared_library(")
end = s.index("\n)", start)
block = s[start:end]
deps = re.search(r"\n\s*dependencies\s*:\s*\[.*?\]", block, re.S).group(0)
incs = re.search(r"\n\s*include_directories\s*:\s*[^\n]+", block).group(0).rstrip(",")
# so os cabecalhos/flags das dependencias: as bibliotecas em si ja entram no .so
dep_items = [x.strip() for x in re.search(r"\[(.*?)\]", deps, re.S).group(1).split(",") if x.strip()]
plain = [x for x in dep_items if x != "tu_deps"]
dep_code = (
    "tu_nolto_deps = []\n"
    "foreach d : [" + ", ".join(plain) + "] + tu_deps\n"
    "  tu_nolto_deps += d.partial_dependency(compile_args : true, includes : true, sources : true)\n"
    "endforeach\n"
)
nolto = (
    dep_code +
    "libtu_nolto = static_library(\n"
    "  'tu_nolto',\n"
    "  [tu_nolto_files, tu_entrypoints[0], tu_drirc[1], tu_tracepoints[1], tu_tracepoints[2], freedreno_xml_header_files, sha1_h, u_format_pack_h],"
    + incs + ",\n  dependencies : tu_nolto_deps,\n"
    "  c_args : [no_override_init_args, tu_flags, soong_compat_c_args],\n"
    "  cpp_args : [tu_cpp_args, tu_flags, soong_compat_cpp_args],\n"
    "  gnu_symbol_visibility : 'hidden',\n"
    ")\n\n"
)
block2, n = re.subn(r"(\n\s*link_with\s*:\s*\[)", r"\n  link_whole : [libtu_nolto],\1", block, count=1)
if n != 1:
    sys.exit("[lto_turnip] link_with nao encontrado")
s = s[:start] + nolto + block2 + s[end:]
p.write_text(s)
print("[lto_turnip] parte 2 aplicada (envio/sincronizacao sem LTO)")
