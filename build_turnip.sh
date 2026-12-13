#!/usr/bin/env bash
# Compila Mesa Turnip (Vulkan Adreno) para Android arm64 e empacota no formato AdrenoTools.
# Uso: ./build_turnip.sh stable|main   (precisa do Android NDK em $ANDROID_NDK_HOME)
set -euo pipefail
CHANNEL="${1:-stable}"
# 2o arg opcional: TU_DEBUG padrao embutido no driver (ex.: noubwc,sysmem); 3o: sufixo do nome
TU_DEFAULT="${2:-}"
SUFFIX="${3:-}"
# 4o arg opcional: patches extras (nomes em patches/, separados por virgula), ex.: autotune_memory
PATCHES="${4:-}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
NDK="${ANDROID_NDK_HOME:?defina ANDROID_NDK_HOME}"
SDK=29
WORK="$PWD/work-$CHANNEL${SUFFIX:+-$SUFFIX}"; OUT="$PWD/out"
REPO=https://gitlab.freedesktop.org/mesa/mesa.git
mkdir -p "$WORK" "$OUT"; cd "$WORK"

LABEL="$CHANNEL"
if [[ "$CHANNEL" == mesa-* ]]; then
  # tag explicita do Mesa (ex.: mesa-26.2.5, a base dos patches do port do Uncharted)
  REF="$CHANNEL"; LABEL=stable
elif [ "$CHANNEL" = stable ]; then
  # ultima tag estavel (ignora -rc / -devel)
  REF=$(git ls-remote --tags --refs "$REPO" 'mesa-*' | awk -F/ '{print $3}' \
        | grep -E '^mesa-[0-9]+\.[0-9]+\.[0-9]+$' | sort -V | tail -1)
else
  REF=main
fi
echo ">> Mesa ref: $REF"
rm -rf mesa; git clone --depth 1 --branch "$REF" "$REPO" mesa
cd mesa
VERSION=$(cat VERSION); COMMIT=$(git rev-parse --short HEAD)

if [ -n "$TU_DEFAULT" ]; then
  # Define TU_DEBUG ao carregar o driver, se o usuario/launcher nao tiver definido outro valor.
  cat >> src/freedreno/vulkan/tu_device.cc <<CPP

#include <stdlib.h>
__attribute__((constructor)) static void tu_port_default_debug(void)
{
   setenv("TU_DEBUG", "$TU_DEFAULT", 0);
}
CPP
  grep -q tu_port_default_debug src/freedreno/vulkan/tu_device.cc
  # confere se as opcoes existem nesta versao do Mesa
  for o in ${TU_DEFAULT//,/ }; do grep -qF "\"$o\"" src/freedreno/vulkan/*.cc || { echo "opcao TU_DEBUG inexistente: $o"; exit 1; }; done
fi

for p in ${PATCHES//,/ }; do
  if [ -d "$SCRIPT_DIR/patches/$p" ]; then
    # pasta de .patch (git apply, em ordem)
    for f in "$SCRIPT_DIR/patches/$p"/*.patch; do
      echo ">> aplicando $p/$(basename "$f")"
      git apply --whitespace=nowarn "$f"
    done
  else
    echo ">> aplicando patch $p"
    python3 "$SCRIPT_DIR/patches/$p.py" "$PWD"
  fi
done

if [ "${ADPF_OFF:-}" = 1 ]; then
  # variante de comparacao: pedido de CPU ao Android desligado por padrao
  printf '\n#include <stdlib.h>\n__attribute__((constructor)) static void tu_adpf_default_off(void) { setenv("TU_ADPF", "0", 0); }\n' >> src/freedreno/vulkan/tu_device.cc
fi

# CPU_TUNE=x3: compila para o Snapdragon 8 Gen 2 (todos os nucleos suportam ARMv8.2: atomicos LSE,
# fp16, dotprod) e ajusta o agendamento de instrucoes ao Cortex-X3. Seguro em qualquer chip ARMv8.2+.
CPU_TUNE_ARGS=""
if [ "${CPU_TUNE:-}" = x3 ]; then
  CPU_TUNE_ARGS="c_args = ['-march=armv8.2-a+fp16+dotprod', '-mtune=cortex-x3']
cpp_args = ['-march=armv8.2-a+fp16+dotprod', '-mtune=cortex-x3']
"
fi

TC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
cat > android-aarch64.ini <<INI
[binaries]
ar = '$TC/llvm-ar'
c = ['ccache', '$TC/aarch64-linux-android$SDK-clang']
cpp = ['ccache', '$TC/aarch64-linux-android$SDK-clang++']
c_ld = 'lld'
cpp_ld = 'lld'
strip = '$TC/llvm-strip'
pkg-config = ['env', 'PKG_CONFIG_LIBDIR=$NDK/pkgconfig', '/usr/bin/pkg-config']
[built-in options]
cpp_link_args = ['-static-libstdc++']
${CPU_TUNE_ARGS}[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8'
endian = 'little'
INI

# LTO=1: otimizacao no momento da ligacao (o compilador enxerga o driver inteiro de uma vez)
LTO_ARGS=""
if [ "${LTO:-}" = 1 ]; then
  LTO_ARGS="-Db_lto=true -Db_lto_mode=thin -Dallow-broken-lto=true"
fi

meson setup build --cross-file android-aarch64.ini \
  -Dbuildtype=release -Doptimization=3 -Dstrip=true $LTO_ARGS \
  -Dplatforms=android -Dplatform-sdk-version=$SDK -Dandroid-stub=true \
  -Dgallium-drivers= -Dvulkan-drivers=freedreno -Dfreedreno-kmds=kgsl \
  -Dvulkan-beta=true -Degl=disabled -Dllvm=disabled
ninja -C build src/freedreno/vulkan/libvulkan_freedreno.so

PKG="$WORK/pkg"; rm -rf "$PKG"; mkdir -p "$PKG"
cp build/src/freedreno/vulkan/libvulkan_freedreno.so "$PKG/vulkan.ad07XX.so"
patchelf --set-soname vulkan.adreno.so "$PKG/vulkan.ad07XX.so"
cat > "$PKG/meta.json" <<JSON
{
  "schemaVersion": 1,
  "name": "Turnip $VERSION ($LABEL${SUFFIX:+ $SUFFIX}) - Poco F6 Pro",
  "description": "Mesa Turnip $REF @ $COMMIT, compilado para Adreno 740 (SD 8 Gen 2), KGSL, release -O3${TU_DEFAULT:+, TU_DEBUG padrao=$TU_DEFAULT}${PATCHES:+, patches=$PATCHES}${CPU_TUNE:+, cpu=$CPU_TUNE}${LTO:+, lto}",
  "author": "Mesa / build Claude",
  "packageVersion": "1",
  "vendor": "Mesa",
  "driverVersion": "Vulkan 1.4 / Mesa $VERSION",
  "minApi": 28,
  "libraryName": "vulkan.ad07XX.so"
}
JSON
NAME="turnip-${VERSION}-${LABEL}${SUFFIX:+-$SUFFIX}-pocoF6Pro.zip"
(cd "$PKG" && zip -9 "$OUT/$NAME" meta.json vulkan.ad07XX.so)
echo ">> pronto: $OUT/$NAME"
