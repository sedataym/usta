# Changelog

## 0.1.13

### Added

- Add Polish language support for translation (Google, DeepL) and all OCR engines (Tesseract, EasyOCR, PaddleOCR, RapidOCR) ([#35](https://github.com/sedataym/usta/issues/35)).
- Add an **Overlay Text Time** setting (Appearance tab) for how long a translation stays on the overlay when no new text arrives (1–3600 seconds, default 10).
- macOS: choose a specific window or the entire screen in a **Capture Source** dialog when translation starts; only the selected window is captured.
- Ship a portable, CPU-only x86_64 AppImage: bundled Python runtime, built on AlmaLinux 8 (glibc 2.28) for Ubuntu 20.04+, Debian, Fedora, Arch and others; no `libfuse2` required. A CI workflow builds and smoke-tests it.
- README: add a "Choosing an OCR Engine" guide.

### Fixed

- DeepL: support the `deepl` 2.0 library (`deepl.DeepLClient`); require `deepl>=1.21.0`.
- Google: query translate.googleapis.com through curl_cffi, which fixes translations silently returning the original text, and show translation errors instead of hiding them.
- Linux: portal capture in the AppImage no longer fails with `TypeError: Argument 1 does not allow None as a value` on newer GStreamer (`Gst.init([])`).
- Linux/KDE: the "Screen Sharing Requested" portal dialog no longer opens behind the keep-above main window and overlay.
- Linux: the main window reopens where it was left after being hidden with the hotkey instead of being re-centred (Qt < 6.10 on xcb).
- Fix an intermittent "Failed to stop global hotkey listener" error at startup on Python 3.14 (pynput 1.8.2).
- Silence EasyOCR's `pin_memory` warning on CPU-only PyTorch.
- macOS: the cursor over the overlay and the window selector displays correctly when USTA is not the active app.

## Unreleased

- macOS and Linux Portal: keep captured frames in memory and pass them directly to OCR instead of writing temporary files. Spectacle still captures to a temporary file.
- Linux: when Portal is selected, USTA no longer switches to Spectacle on its own; a Portal capture error stops translation and opens an error dialog instead of retrying silently.
- Package the application as `usta`, including OCR models and translation catalogs.
- Consolidate dependency/version declarations and optional Paddle support.
- Preserve legacy settings/presets while migrating to atomic, versioned JSON.
- Separate tab widgets, window lifecycle, settings presentation and capture controllers.
- Own capture and translation jobs explicitly and invalidate stale results after stop/configuration changes.
- Bound IPC queues and isolate temporary capture files per session.
- Add regression tests, packaging checks, style/type checks and contributor documentation.

Linux KDE/GNOME and macOS native behavior remain required release acceptance checks; see `docs/compatibility.md` for actual verification status.
