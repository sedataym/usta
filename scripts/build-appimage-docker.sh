#!/usr/bin/env bash
# Build the portable CPU-only AppImage inside AlmaLinux 8 (glibc 2.28), so the result
# runs on Ubuntu 20.04+, Debian 10+, Fedora, RHEL/Alma/Rocky 8+, openSUSE, Arch, ...
# Works from Linux and macOS hosts (Docker Desktop / OrbStack / Colima).
#
#   ./scripts/build-appimage-docker.sh            # x86_64
#   ARCH=aarch64 ./scripts/build-appimage-docker.sh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ARCH="${ARCH:-x86_64}"
IMAGE="${BUILD_IMAGE:-almalinux:8}"
DOCKER="${DOCKER:-docker}"

case "${ARCH}" in
  x86_64|amd64) ARCH=x86_64; PLATFORM=linux/amd64 ;;
  aarch64|arm64) ARCH=aarch64; PLATFORM=linux/arm64 ;;
  *) echo "Unsupported ARCH: ${ARCH}" >&2; exit 1 ;;
esac

# Keep downloads (Python, appimagetool, pip wheels) between runs.
mkdir -p "${ROOT_DIR}/build/appimage/pip-cache"

"${DOCKER}" run --rm --platform "${PLATFORM}" \
  -v "${ROOT_DIR}:/src" \
  -w /src \
  -e ARCH="${ARCH}" \
  -e APPIMAGE_COMP="${APPIMAGE_COMP:-zstd}" \
  -e BUNDLE_PYGOBJECT="${BUNDLE_PYGOBJECT:-1}" \
  -e PACK_ONLY="${PACK_ONLY:-0}" \
  -e PIP_CACHE_DIR=/src/build/appimage/pip-cache \
  -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
  "${IMAGE}" bash -euo pipefail -c '
    dnf -y -q install epel-release dnf-plugins-core >/dev/null
    dnf config-manager --set-enabled powertools >/dev/null 2>&1 || true
    dnf -y -q install \
      findutils file tar gzip curl which binutils gcc gcc-c++ kernel-headers pkgconf-pkg-config \
      glib2-devel gobject-introspection-devel cairo-devel cairo-gobject-devel libffi-devel \
      xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms \
      xcb-util-renderutil xcb-util libxkbcommon-x11 \
      mesa-libGL mesa-libEGL libglvnd-opengl fontconfig freetype dbus-libs \
      libX11 libxkbcommon >/dev/null
    # pip only uses a cache owned by the current user (root here); hand files back on exit.
    chown -R 0:0 /src/build/appimage/pip-cache
    trap "chown -R ${HOST_UID}:${HOST_GID} /src/build /src/dist 2>/dev/null || true" EXIT
    ./scripts/build-appimage.sh
  '
