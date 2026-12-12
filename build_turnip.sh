#!/usr/bin/env bash
# Compila Mesa Turnip (Vulkan Adreno) para Android arm64 e empacota no formato AdrenoTools.
# Uso: ./build_turnip.sh stable|main   (precisa do Android NDK em $ANDROID_NDK_HOME)
set -euo pipefail
CHANNEL="${1:-stable}"
NDK="${ANDROID_NDK_HOME:?defina ANDROID_NDK_HOME}"
SDK=29
WORK="$PWD/work-$CHANNEL"; OUT="$PWD/out"
REPO=https://gitlab.freedesktop.org/mesa/mesa.git
mkdir -p "$WORK" "$OUT"; cd "$WORK"

if [ "$CHANNEL" = stable ]; then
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

TC="$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin"
cat > android-aarch64.ini <<INI
[binaries]
ar = '$TC/llvm-ar'
c = ['ccache', '$TC/aarch64-linux-android$SDK-clang']
cpp = ['ccache', '$TC/aarch64-linux-android$SDK-clang++', '-fno-exceptions', '-fno-unwind-tables', '-fno-asynchronous-unwind-tables', '-static-libstdc++']
c_ld = 'lld'
cpp_ld = 'lld'
strip = '$TC/llvm-strip'
pkg-config = ['env', 'PKG_CONFIG_LIBDIR=$NDK/pkgconfig', '/usr/bin/pkg-config']
[host_machine]
system = 'android'
cpu_family = 'aarch64'
cpu = 'armv8'
endian = 'little'
INI

meson setup build --cross-file android-aarch64.ini \
  -Dbuildtype=release -Doptimization=3 -Db_lto=true -Dstrip=true \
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
  "name": "Turnip $VERSION ($CHANNEL) - Poco F6 Pro",
  "description": "Mesa Turnip $REF @ $COMMIT, compilado para Adreno 740 (SD 8 Gen 2), KGSL, release+LTO",
  "author": "Mesa / build Claude",
  "packageVersion": "1",
  "vendor": "Mesa",
  "driverVersion": "Vulkan 1.4 / Mesa $VERSION",
  "minApi": 28,
  "libraryName": "vulkan.ad07XX.so"
}
JSON
NAME="turnip-${VERSION}-${CHANNEL}-pocoF6Pro.zip"
(cd "$PKG" && zip -9 "$OUT/$NAME" meta.json vulkan.ad07XX.so)
echo ">> pronto: $OUT/$NAME"
