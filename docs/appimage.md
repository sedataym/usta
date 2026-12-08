# USTA AppImage Packaging

This document describes the AppImage packaging strategy for USTA using the installed application package.

## Strategy

The AppImage is built to run on as many Linux distributions as possible while staying
small, with EasyOCR running on the CPU:

- **Build base:** AlmaLinux 8 container (glibc 2.28). The AppImage runs on any distro
  with glibc >= 2.28: Ubuntu 20.04+, Debian 10+, Fedora, RHEL/Alma/Rocky 8+,
  openSUSE Leap 15.3+/Tumbleweed, Arch, Mint, Pop!_OS, ...
- **Python:** [python-build-standalone](https://github.com/astral-sh/python-build-standalone)
  is unpacked into `usr/python`, so nothing depends on the host interpreter or stdlib.
- **CPU-only PyTorch:** `torch`/`torchvision` come from
  `https://download.pytorch.org/whl/cpu`, which avoids the multi-GB CUDA/cuDNN/NCCL
  wheels. EasyOCR detects that CUDA is unavailable and runs on the CPU.
- **One OpenCV:** only `opencv-python-headless` is kept (rapidocr pulls `opencv-python`,
  whose bundled Qt5 would clash with PySide6).
- **Qt trimmed:** USTA only uses QtCore/QtGui/QtWidgets, so `PySide6-Addons`, QML/Quick,
  developer tools and unused plugins are removed.
- **Pruned:** tests, headers, static libraries, type stubs and `pip`/`setuptools` are
  deleted; `.pyc` files are precompiled because the squashfs image is read-only.
- **Models not bundled:** EasyOCR downloads the models for the selected languages to
  `~/.EasyOCR` on first use (needs internet once). RapidOCR models stay bundled.
- **Static runtime:** the new [appimagetool](https://github.com/AppImage/appimagetool)
  embeds a static runtime, so the host does not need `libfuse2`.
- Small Qt xcb helpers (`libxcb-cursor`, `libxcb-icccm`, ...) are bundled as a
  fallback and only put on the library path when the host lacks them.
- PyGObject (3.42.x, girepository-1.0) is built for the portal screenshot engine; it
  uses the host's GStreamer and typelibs.

## Build

From any Linux or macOS host with Docker (Docker Desktop, OrbStack, Colima, Podman via
`DOCKER=podman`):

```bash
./scripts/build-appimage-docker.sh                 # x86_64
ARCH=aarch64 ./scripts/build-appimage-docker.sh    # ARM64
```

The output is `dist/USTA-<version>-<arch>.AppImage`. On an Apple Silicon Mac the
x86_64 build runs under emulation and is slow; the GitHub Actions workflow
`.github/workflows/appimage.yml` builds both architectures natively and smoke-tests
the result on Ubuntu 20.04, Debian 12, Fedora and Arch.

`scripts/build-appimage.sh` does the real work and can also be run directly on a
Linux host, but the result is then only portable down to that host's glibc.

Useful environment variables:

- `APPIMAGE_COMP`: `zstd` (default, fast start) or `xz` (smaller file, slower start).
- `PBS_RELEASE`, `PBS_PYTHON`: python-build-standalone release tag and Python version.
- `TORCH_INDEX_URL`: PyTorch wheel index; defaults to the CPU-only index.
- `BUNDLE_PYGOBJECT`: set to `0` to skip PyGObject (disables portal capture).
- `APP_VERSION`, `APPIMAGETOOL`, `BUILD_DIR`, `APPDIR`, `DIST_DIR`, `ARCH`.

## Why some dependencies remain system dependencies

USTA integrates with desktop services and external tools that are intentionally not
bundled:

- `xdg-desktop-portal`, portal backend, session DBus, PipeWire, and GStreamer are
  host desktop services used by portal screen capture.
- `tesseract` and Tesseract language data are host OCR binaries/data used by the
  Tesseract OCR engine.
- `spectacle` is used by the KDE screenshot engine.
- `slurp` is used by the Wayland region selection backend.
- Graphics and font stack (`libGL`/`libEGL`/`libOpenGL`, `libxcb`, `libX11`,
  `fontconfig`, `freetype`, `libdbus`, `glib`) always come from the host, as with
  every AppImage; desktop installs already have them.

## Runtime dependencies by feature

### Common desktop capture stack

Install these on systems where portal capture is used:

- `xdg-desktop-portal`
- one matching portal backend such as `xdg-desktop-portal-kde` or
  `xdg-desktop-portal-gnome`
- `pipewire`
- GStreamer base/good plugins and PipeWire plugin
- PyGObject/GI bindings if portal capture is selected by the installed runtime path

### OCR

- RapidOCR/ONNXRuntime is installed as a Python dependency.
- Tesseract mode requires the host `tesseract` executable and language data packages.
- EasyOCR runs on CPU-only PyTorch in the AppImage; models are downloaded to
  `~/.EasyOCR` the first time a language is used.
- PaddleOCR is optional in the codebase and is not enabled by default in
  `requirements.txt`.

### Screenshot and region selection tools

- KDE screenshot mode requires `spectacle`.
- Slurp region selection requires `slurp`.

## Validation checklist

After building, run:

```bash
chmod +x dist/USTA-*.AppImage
./dist/USTA-*.AppImage
```

Validate the following:

- The USTA control panel opens and displays the application icon.
- Settings are persisted under the platform configuration directory.
- RapidOCR can be selected and initialized.
- Tesseract mode works when `tesseract` and language packs are installed; otherwise
  the failure is visible and understandable.
- KDE screenshot mode works when `spectacle` is installed.
- Portal screenshot mode works with the matching desktop portal backend, PipeWire,
  and GStreamer plugins installed.
- Region selection works when the chosen sniper backend dependencies are installed.

## Notes

This build path avoids changes to application modules such as `src/usta/main.py` and keeps
all AppImage-specific behavior in `packaging/appimage` and `scripts`.
