#!/usr/bin/env bash
# Build a portable, CPU-only USTA AppImage.
#
# Intended to run inside an old-glibc Linux container (AlmaLinux 8, glibc 2.28) so the
# result runs on every mainstream distribution released since ~2019. Use
# scripts/build-appimage-docker.sh to run it from any host (Linux or macOS).
#
# Size strategy:
#   * python-build-standalone instead of the host interpreter (relocatable, no host stdlib)
#   * PyTorch/torchvision from the CPU-only wheel index (no CUDA/cuDNN/NCCL = GBs saved)
#   * opencv-python-headless only (no bundled Qt5 that clashes with PySide6)
#   * PySide6-Essentials only (USTA uses QtCore/QtGui/QtWidgets), unused Qt bits pruned
#   * tests, headers, static libs and dev tooling removed
#   * EasyOCR models are NOT bundled; EasyOCR downloads them to ~/.EasyOCR on first use
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_NAME="usta"
ARCH="${ARCH:-$(uname -m)}"
BUILD_DIR="${BUILD_DIR:-${ROOT_DIR}/build/appimage}"
APPDIR="${APPDIR:-${BUILD_DIR}/${APP_NAME}.AppDir}"
DIST_DIR="${DIST_DIR:-${ROOT_DIR}/dist}"
APPIMAGETOOL="${APPIMAGETOOL:-}"
# zstd starts fast; xz gives a ~10-15% smaller file but slower first launch.
APPIMAGE_COMP="${APPIMAGE_COMP:-zstd}"

PBS_RELEASE="${PBS_RELEASE:-20261201}"
PBS_PYTHON="${PBS_PYTHON:-3.12.16}"
TORCH_INDEX_URL="${TORCH_INDEX_URL:-https://download.pytorch.org/whl/cpu}"
# PyGObject 3.42.x still builds against gobject-introspection 1.56 (EL8) and uses
# girepository-1.0, which every distro ships. Only used by the portal screenshot engine.
PYGOBJECT_SPEC="${PYGOBJECT_SPEC:-PyGObject==3.42.2}"
BUNDLE_PYGOBJECT="${BUNDLE_PYGOBJECT:-1}"

case "${ARCH}" in
  x86_64|amd64) APPIMAGE_ARCH="x86_64" ;;
  aarch64|arm64) APPIMAGE_ARCH="aarch64" ;;
  *) echo "Unsupported architecture: ${ARCH}" >&2; exit 1 ;;
esac

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "AppImages must be built on Linux. Use ./scripts/build-appimage-docker.sh instead." >&2
  exit 1
fi

for tool in curl tar find; do
  command -v "${tool}" >/dev/null 2>&1 || { echo "Missing required tool: ${tool}" >&2; exit 1; }
done

cd "${ROOT_DIR}"
APP_VERSION="${APP_VERSION:-$(sed -nE 's/^__version__ *= *["'"'"']([^"'"'"']+)["'"'"'].*/\1/p' src/usta/_version.py)}"
[[ -n "${APP_VERSION}" ]] || { echo "Could not read version from src/usta/_version.py" >&2; exit 1; }

mkdir -p "${BUILD_DIR}" "${DIST_DIR}"

# ---------------------------------------------------------------- appimagetool
if [[ -z "${APPIMAGETOOL}" ]]; then
  APPIMAGETOOL="${BUILD_DIR}/appimagetool-${APPIMAGE_ARCH}.AppImage"
  if [[ ! -x "${APPIMAGETOOL}" ]]; then
    echo "Downloading appimagetool"
    curl -L --fail -o "${APPIMAGETOOL}" \
      "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${APPIMAGE_ARCH}.AppImage"
    chmod +x "${APPIMAGETOOL}"
  fi
  # Run appimagetool from its extracted tree. Its AppImage header carries "AI" magic
  # bytes that break binfmt/qemu emulation (Docker on Apple Silicon) and needs FUSE
  # otherwise; zeroing them on a copy lets the runtime self-extract anywhere.
  TOOL_DIR="${BUILD_DIR}/appimagetool-${APPIMAGE_ARCH}"
  if [[ ! -x "${TOOL_DIR}/AppRun" ]]; then
    rm -rf "${TOOL_DIR}" "${BUILD_DIR}/squashfs-root"
    cp "${APPIMAGETOOL}" "${BUILD_DIR}/appimagetool.unpack"
    printf '\0\0\0' | dd of="${BUILD_DIR}/appimagetool.unpack" bs=1 seek=8 conv=notrunc status=none
    (cd "${BUILD_DIR}" && ./appimagetool.unpack --appimage-extract >/dev/null)
    mv "${BUILD_DIR}/squashfs-root" "${TOOL_DIR}"
    rm -f "${BUILD_DIR}/appimagetool.unpack"
  fi
  APPIMAGETOOL="${TOOL_DIR}/AppRun"
fi

# -------------------------------------------------------- standalone CPython
PBS_TARBALL="cpython-${PBS_PYTHON}+${PBS_RELEASE}-${APPIMAGE_ARCH}-unknown-linux-gnu-install_only_stripped.tar.gz"
PBS_CACHE="${BUILD_DIR}/${PBS_TARBALL}"
if [[ ! -s "${PBS_CACHE}" ]]; then
  echo "Downloading standalone Python ${PBS_PYTHON}"
  curl -L --fail -o "${PBS_CACHE}.part" \
    "https://github.com/astral-sh/python-build-standalone/releases/download/${PBS_RELEASE}/${PBS_TARBALL//+/%2B}"
  mv "${PBS_CACHE}.part" "${PBS_CACHE}"
fi

if [[ "${PACK_ONLY:-0}" != "1" ]]; then
rm -rf "${APPDIR}"
mkdir -p "${APPDIR}/usr/lib/fallback" "${APPDIR}/usr/bin" \
  "${APPDIR}/usr/share/applications" "${APPDIR}/usr/share/icons/hicolor/256x256/apps"
tar -xzf "${PBS_CACHE}" -C "${APPDIR}/usr"   # -> usr/python
PY="${APPDIR}/usr/python/bin/python3"
SITE="$("${PY}" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')"

export PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_ROOT_USER_ACTION=ignore
# python-build-standalone records clang as its compiler; sdists (evdev, PyGObject)
# must build with the toolchain that is actually installed.
export CC="${CC:-gcc}" CXX="${CXX:-g++}"
export PYTHONNOUSERSITE=1
pip_install() { "${PY}" -m pip install --no-warn-script-location "$@"; }

pip_install --upgrade pip setuptools wheel

# ----------------------------------------------------------- dependencies
echo "Installing CPU-only PyTorch"
pip_install --index-url "${TORCH_INDEX_URL}" torch torchvision

echo "Installing USTA"
pip_install --extra-index-url "${TORCH_INDEX_URL}" "${ROOT_DIR}"

# rapidocr-onnxruntime pulls opencv-python, whose wheel ships its own Qt5 and
# overwrites the headless cv2 that EasyOCR wants. Keep exactly one, headless build.
"${PY}" -m pip uninstall -y opencv-python opencv-contrib-python >/dev/null 2>&1 || true
CV_VERSION="$("${PY}" -c 'from importlib.metadata import version; print(version("opencv-python-headless"))' 2>/dev/null || true)"
pip_install --force-reinstall --no-deps "opencv-python-headless${CV_VERSION:+==${CV_VERSION}}"

# USTA only uses QtCore/QtGui/QtWidgets: drop the ~600 MB PySide6-Addons
# (WebEngine, 3D, Multimedia, Charts, ...). Essentials keeps the PySide6 package.
"${PY}" -m pip uninstall -y PySide6-Addons >/dev/null 2>&1 || true

# Build-only helpers nobody imports at runtime.
"${PY}" -m pip uninstall -y ninja >/dev/null 2>&1 || true

if [[ "${BUNDLE_PYGOBJECT}" == "1" ]]; then
  echo "Building PyGObject for the portal screenshot engine (best effort)"
  if pip_install --no-deps --no-binary PyGObject \
      -Csetup-args=-Dpycairo=disabled "${PYGOBJECT_SPEC}"; then
    # _gi links libffi from the build system (libffi.so.6 on EL8), which newer
    # distros no longer ship. Bundle exactly that soname; it is tiny and side by side
    # with the host's libffi.so.8.
    GI_SO="$(find "${SITE}/gi" -maxdepth 1 -name '_gi*.so' | head -n1)"
    if [[ -n "${GI_SO}" ]] && command -v ldd >/dev/null 2>&1; then
      ldd "${GI_SO}" | awk '/libffi\.so/ {print $3}' | while read -r lib; do
        [[ -f "${lib}" ]] && cp -L "${lib}" "${APPDIR}/usr/lib/"
      done
    fi
  else
    echo "WARNING: PyGObject build failed; portal screenshot engine will be unavailable." >&2
  fi
fi

# --------------------------------------------------- native Qt xcb helpers
# Qt >= 6.5 needs xcb-cursor and friends, which many distros do not install by
# default. They are small and ABI-stable (libxcb/libX11/GL are not bundled). AppRun
# only puts them on the library path when the host is missing one.
for lib in libxcb-cursor.so.0 libxcb-icccm.so.4 libxcb-image.so.0 libxcb-keysyms.so.1 \
           libxcb-render-util.so.0 libxcb-util.so.1 libxkbcommon-x11.so.0; do
  src="$(ldconfig -p 2>/dev/null | awk -v l="${lib}" '$1 == l {print $NF; exit}')"
  if [[ -n "${src}" ]]; then
    cp -L "${src}" "${APPDIR}/usr/lib/fallback/${lib}"
  else
    echo "WARNING: ${lib} not found on build host; not bundled." >&2
  fi
done

# ------------------------------------------------------------------ prune
echo "Pruning payload (before: $(du -sh "${APPDIR}" | cut -f1))"
PS6="${SITE}/PySide6"
rm -rf \
  "${APPDIR}/usr/python/include" \
  "${APPDIR}/usr/python/share" \
  "${APPDIR}/usr/python/lib/pkgconfig" \
  "${APPDIR}/usr/python/lib/python3."*/{ensurepip,idlelib,lib2to3,tkinter,turtledemo,test,unittest/test} \
  "${APPDIR}/usr/python/lib/"{libtcl*,libtk*,tcl*,tk*,itcl*,thread*} \
  "${SITE}/torch/include" \
  "${SITE}/torch/share" \
  "${SITE}/torch/test" \
  "${SITE}/torch/utils/benchmark" \
  "${SITE}/caffe2" \
  "${SITE}/pip" \
  "${SITE}/setuptools" \
  "${SITE}/wheel" \
  "${PS6}/include" \
  "${PS6}/typesystems" \
  "${PS6}/glue" \
  "${PS6}/scripts" \
  "${PS6}/examples" \
  "${PS6}/Qt/translations/qtwebengine"* \
  "${PS6}/Qt/libexec" \
  "${SITE}/shiboken6_generator" \
  "${SITE}/cv2/qt" 2>/dev/null || true

# Qt developer tools shipped in Essentials (designer, linguist, uic, rcc, ...).
find "${PS6}" -maxdepth 1 -type f \( -name 'designer*' -o -name 'linguist*' -o -name 'assistant*' \
  -o -name 'lupdate*' -o -name 'lrelease*' -o -name 'uic*' -o -name 'rcc*' -o -name 'qmlls*' \
  -o -name 'qmllint*' -o -name 'qmlformat*' -o -name 'qmlcachegen*' -o -name 'qsb*' \
  -o -name 'balsam*' -o -name 'svgtoqml*' -o -name 'androiddeployqt*' -o -name 'qtpaths*' \) -delete

# Qt modules USTA never loads. Remove the Python binding and the matching Qt library.
for mod in QtQml QtQuick QtQuickControls2 QtQuickWidgets QtQuickTest QtDesigner QtHelp \
           QtSql QtTest QtUiTools QtXml QtConcurrent QtNetworkAuth QtOpenGLWidgets QtPdf \
           QtPdfWidgets QtStateMachine QtSvgWidgets QtPrintSupport; do
  rm -f "${PS6}/${mod}".*.so "${PS6}/${mod}.pyi" "${PS6}/${mod}.abi3.so"
done
rm -f "${PS6}"/Qt/lib/libQt6{Qml,Quick,QmlModels,QmlWorkerScript,QmlMeta,Designer,DesignerComponents,Help,Sql,Test,UiTools,Pdf,PdfWidgets,QuickControls2,QuickTemplates2,QuickWidgets,QuickTest,LanguageServer,QmlCompiler,QmlDom,QmlLS,QuickControls2Impl,QuickDialogs2,QuickDialogs2QuickImpl,QuickDialogs2Utils,QuickLayouts,QuickEffects,QuickShapes,QuickParticles,LabsAnimation,LabsFolderListModel,LabsQmlModels,LabsSettings,LabsSharedImage,LabsWavefrontMesh,LabsPlatform,QuickTimeline,QuickTimelineBlendTrees,QuickVectorImage,QuickVectorImageGenerator,ShaderTools,JsonRpc}*.so* 2>/dev/null || true
rm -rf "${PS6}/Qt/qml" "${PS6}/Qt/plugins/"{sqldrivers,designer,qmltooling,qmllint,printsupport,assetimporters,sceneparsers,renderers,geometryloaders} 2>/dev/null || true
# Only the platform plugins Linux desktops can actually use.
find "${PS6}/Qt/plugins/platforms" -type f ! -name 'libqxcb.so' ! -name 'libqwayland*.so' \
  ! -name 'libqoffscreen.so' ! -name 'libqminimal.so' -delete 2>/dev/null || true

# Test suites, headers, static archives and caches anywhere in site-packages. Type stubs
# are only dropped for PySide6: scikit-image (lazy_loader) reads its .pyi at runtime.
find "${PS6}" -name '*.pyi' -type f -delete
find "${SITE}" -depth -type d \( -name tests -o -name test -o -name __pycache__ \) \
  ! -path '*/torch/testing/*' -exec rm -rf {} + 2>/dev/null || true
find "${SITE}" -type f \( -name '*.a' -o -name '*.h' -o -name '*.hpp' \
  -o -name '*.cuh' -o -name '*.pyx' -o -name '*.pxd' -o -name '*.c' -o -name '*.cpp' \) -delete
find "${APPDIR}/usr/python/bin" -type f ! -name 'python3*' -delete

# torch ships its .so files with full symbol tables (~hundreds of MB); only the dynamic
# symbols are needed at runtime. Other wheels are already stripped.
if command -v strip >/dev/null 2>&1; then
  find "${SITE}/torch" "${SITE}/torchvision" -name '*.so*' -type f \
    -exec strip --strip-unneeded {} + 2>/dev/null || true
fi

# Precompile once: squashfs is read-only, so without .pyc torch would be recompiled
# in memory on every launch (several seconds).
"${PY}" -m compileall -q -j0 --invalidation-mode unchecked-hash \
  "${APPDIR}/usr/python/lib" >/dev/null || true

echo "Pruned payload: $(du -sh "${APPDIR}" | cut -f1)"

# ------------------------------------------------------------- smoke test
echo "Smoke-testing imports"
QT_QPA_PLATFORM=offscreen LD_LIBRARY_PATH="${APPDIR}/usr/lib:${APPDIR}/usr/lib/fallback" "${PY}" -I -c '
import torch, torchvision, cv2, easyocr, onnxruntime, rapidocr_onnxruntime
from PySide6 import QtCore, QtGui, QtWidgets
import usta.main
assert not torch.cuda.is_available()
assert "+cpu" in torch.__version__ or torch.version.cuda is None, torch.__version__
print("torch", torch.__version__, "| cv2", cv2.__version__, "| Qt", QtCore.qVersion())
'

fi  # PACK_ONLY

# ------------------------------------------------------------ AppDir meta
cp "${ROOT_DIR}/packaging/appimage/AppRun" "${APPDIR}/AppRun"
chmod +x "${APPDIR}/AppRun"
cat > "${APPDIR}/usr/bin/usta" <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "${HERE}/../../AppRun" "$@"
EOF
chmod +x "${APPDIR}/usr/bin/usta"
cp "${ROOT_DIR}/packaging/appimage/usta.desktop" "${APPDIR}/usta.desktop"
cp "${ROOT_DIR}/packaging/appimage/usta.desktop" "${APPDIR}/usr/share/applications/usta.desktop"
cp "${ROOT_DIR}/src/usta/ui/assets/usta.png" "${APPDIR}/usta.png"
cp "${ROOT_DIR}/src/usta/ui/assets/usta.png" "${APPDIR}/usr/share/icons/hicolor/256x256/apps/usta.png"
ln -sf usta.png "${APPDIR}/.DirIcon"

# ------------------------------------------------------------------ pack
OUTPUT="${DIST_DIR}/USTA-${APP_VERSION}-${APPIMAGE_ARCH}.AppImage"
rm -f "${OUTPUT}"
echo "Building ${OUTPUT} (${APPIMAGE_COMP})"
ARCH="${APPIMAGE_ARCH}" APPIMAGE_EXTRACT_AND_RUN=1 \
  "${APPIMAGETOOL}" --no-appstream --comp "${APPIMAGE_COMP}" "${APPDIR}" "${OUTPUT}"
chmod +x "${OUTPUT}"

echo "Built: ${OUTPUT} ($(du -h "${OUTPUT}" | cut -f1))"
