# USTA (Universal Screen Translator Application)
Real-time OCR translation for games, videos and desktop.

[![USTA demo cover](src/usta/ui/assets/usta_cover.png)](https://www.youtube.com/watch?v=jGHMmDznum8)

By "sniping" a specific area of your screen, USTA continuously monitors that region, extracts text using OCR (Optical Character Recognition), and overlays the translated text instantly, making it perfect for playing untranslated games or watching foreign media.

> **Platforms:** Linux KDE Plasma/GNOME (Wayland with xcb) and macOS. See [compatibility and validation status](docs/compatibility.md).

## 🚀 Key Features

*   **Real-Time HUD Translation:** Specifically designed to provide live translations over video players and game windows.
*   **KDE & Wayland Support:** Currently runs in `xcb` mode, specifically tailored for KDE Plasma environments using native tools for region selection and capture.
*   **Sniper Mode Overlay:** Modular region selection system to target subtitle areas.
*   **Modular OCR Engine Subsystem:** Dynamic multi-backend support (Tesseract & EasyOCR) for accurate text extraction.
*   **Dual-Engine Translation Subsystem:** Context-aware translations via Google Translate and DeepL.
*   **Unix Socket IPC Broadcasting:** Real-time JSON broadcast of every translation to a local Unix socket, enabling integration with other tools (e.g., custom subtitles, logging, or OBS).
*   **Global Shortcuts & IPC Integration:** Utilizes a lightweight single-instance architecture to handle background processes and external CLI-driven shortcuts.

## 📡 External Integration (IPC)

USTA features a built-in Unix Domain Socket server that broadcasts every translation in real-time. This allows you to "pipe" translations into other applications, scripts, or overlays effortlessly.

This feature is designed for high extensibility, making it easy to integrate USTA into your existing workflow:
*   **Live Streaming:** Send translations directly to OBS or other broadcast software as a text source.
*   **Accessibility:** Integrate with text-to-speech (TTS) engines for real-time audio translation.
*   **Data Logging:** Pipe the stream to a file to create a searchable history or transcripts of your sessions.
*   **Custom Overlays:** Build your own UI or specialized subtitles that react to USTA data.

**Socket Path:** `/tmp/usta.sock`

### How to use:
You can listen to the stream using standard tools like `netcat` (nc):
```bash
nc -U /tmp/usta.sock
```

### JSON Output Format:
Every translation is sent as a single line in JSON format:
```json
{
  "original": "Hello world",
  "translated": "Merhaba dünya",
  "source": "en",
  "target": "tr",
  "engine": "Google",
  "timestamp": 1717181234.56
}
```

## 🗺️ Roadmap & Future Support

While currently focused on KDE/Linux, support for the following is planned:
- [ ] **Native Linux Packaging:** Distribution via `.deb` (Debian/Ubuntu), AUR (Arch Linux), and **Flatpak**.
- [ ] **Other Linux DEs:** Full native Wayland support without xcb.
- [ ] **Windows Support:** Integration with Windows-native capture and OCR APIs.
- [ ] **Plugin Support:** Extend USTA with plugins.
- [x] **macOS Support:** Native capture, Apple Vision OCR, fullscreen overlays and global shortcuts.

---

## 🛠️ System Requirements

Before running the application, install the system packages required for OCR, PipeWire/GStreamer portal capture, and PyGObject integration.

### CachyOS / Arch packages

```bash
sudo pacman -S --needed --noconfirm git \
  python-virtualenv \
  gst-plugins-base \
  python-gobject \
  python-cairo \
  xcb-util-cursor \
  libxkbcommon-x11 \
  libxcb \
  xcb-util-keysyms \
  xcb-util-wm \
  base-devel \
  tesseract \
  tesseract-data
```

### Fedora packages

```bash
sudo dnf install -y git \
  python3-virtualenv \
  gstreamer1-plugins-base \
  python3-gobject \
  xcb-util-cursor \
  libxkbcommon-x11 \
  libxcb \
  xcb-util-keysyms \
  xcb-util-wm \
  gcc gcc-c++ make \
  python3-devel \
  tesseract \
  tesseract-langpack-rus \
  tesseract-langpack-ara \
  tesseract-langpack-heb \
  tesseract-langpack-por \
  tesseract-langpack-tur \
  tesseract-langpack-ukr \
  tesseract-langpack-vie \
  tesseract-langpack-tha \
  tesseract-langpack-spa \
  tesseract-langpack-jpn \
  tesseract-langpack-chi_sim \
  tesseract-langpack-chi_tra
```

### Ubuntu / Debian packages

```bash
sudo apt install -y git \
  python3.14-venv \
  gir1.2-gst-plugins-base-1.0 \
  python3-gi-cairo \
  libxcb-cursor0 \
  libxkbcommon-x11-0 \
  libxcb-render0 \
  libxcb-shape0 \
  libxcb-keysyms1 \
  libxcb-xinerama0 \
  libxcb-xinput0 \
  libxcb-icccm4 \
  build-essential \
  python3-dev \
  tesseract-ocr \
  tesseract-ocr-rus \
  tesseract-ocr-ara \
  tesseract-ocr-heb \
  tesseract-ocr-por \
  tesseract-ocr-tur \
  tesseract-ocr-ukr \
  tesseract-ocr-vie \
  tesseract-ocr-tha \
  tesseract-ocr-spa \
  tesseract-ocr-jpn \
  tesseract-ocr-chi-sim \
  tesseract-ocr-chi-tra
```

---

## 📦 AppImage Usage

After downloading or building the AppImage, make it executable and run it (replace `{version}` with the current USTA version in the downloaded filename):

```bash
chmod +x USTA-{version}-x86_64.AppImage
./USTA-{version}-x86_64.AppImage
```

The AppImage uses a static runtime, so it does **not** need `libfuse2` (or
`libfuse2t64`) on Ubuntu/Debian or any other distribution. It only needs FUSE
support in the kernel, which desktop distributions enable by default. If FUSE is
unavailable (for example in some containers), run it without mounting instead:

```bash
./USTA-{version}-x86_64.AppImage --appimage-extract-and-run
```

---

## 📦 Installation & Usage

1. **Clone the repository:**
   ```bash
   git clone https://github.com/sedataym/usta.git
   ```

2. **Enter the project directory:**
   ```bash
   cd usta
   ```

3. **Create and activate a virtual environment:**

   PyGObject is normally installed as a system package, not as a regular pip-only dependency. Create the virtual environment with system site packages enabled:

   ```bash
   python -m venv --system-site-packages .venv
   ```

   If the virtual environment already exists, enable system site packages in `.venv/pyvenv.cfg`:

   ```ini
   include-system-site-packages = true
   ```

4. **Install dependencies:**
   ```bash
   .venv/bin/pip install -r requirements.txt
   ```

5. **Run the application:**
   ```bash
   .venv/bin/python run.py
   ```

---

## 🔍 Choosing an OCR Engine

Select the engine in the **OCR Engine** menu. On **Linux**, RapidOCR is the default
and the best choice for most systems. On **macOS**, Apple Vision is the best choice.

| Engine | Runs on | Resource usage | Accuracy | Best for |
|---|---|---|---|---|
| **RapidOCR** (default) | CPU | Low–moderate | Consistent | Most users; works well without a GPU. |
| **Tesseract** | CPU | Lowest | Less consistent, especially on stylised game fonts or busy backgrounds | Low-end machines and clean, high-contrast text. Requires the system `tesseract` package and language data. |
| **EasyOCR** | NVIDIA GPU (CUDA), otherwise CPU | High; slow on CPU | Consistent | Systems with an NVIDIA GPU. Without one, prefer RapidOCR. |
| **Apple Vision** | Apple Neural Engine / GPU | Low | Consistent | **Best choice on macOS**: fast, native and needs no extra models. macOS only (see below). |
| **PaddleOCR** | CPU / GPU | Moderate–high | Consistent | Optional; install with `pip install '.[paddle]'`. |

Notes:

- **EasyOCR and GPUs:** GPU acceleration requires an NVIDIA GPU and a CUDA-enabled
  PyTorch, which is what `pip` installs on Linux by default. The **AppImage ships
  CPU-only PyTorch** to stay small, so EasyOCR always runs on the CPU there; install
  USTA with `pip` to use your GPU.
- **EasyOCR models** are downloaded to `~/.EasyOCR` the first time a language is
  used, so the first start takes longer.
- **Tesseract languages:** install the Tesseract language packs for the languages
  you translate from (see [System Requirements](#%EF%B8%8F-system-requirements)).

---

### Apple Vision OCR on macOS

On macOS, select **Apple Vision** in the **OCR Engine** menu to recognize text
locally using Apple's Vision framework. Select the source language in the
translation settings, or choose **Auto** for automatic language detection.
Language availability depends on your macOS version; unsupported selections use
automatic detection with a warning in the console.

The macOS dependency is included in `requirements.txt`. To add it to an existing
installation, run `.venv/bin/python -m pip install 'pyobjc-framework-Vision>=10.0'`
and restart USTA. Apple Vision does not appear in the engine list on Linux or Windows.

## macOS global shortcut permissions

If startup reports missing Accessibility permission, open **System Settings → Privacy & Security → Accessibility** and allow the app/terminal running USTA (or the Python app shown by macOS). Restart USTA after granting access. The log includes the Python executable to help identify the launcher. USTA cannot grant this permission itself; screen capture/OCR and global keyboard access are separate capabilities.

USTA reports missing Accessibility permission once per denied period and preserves event-tap startup, since macOS Input Monitoring permission can be separate. Linux shortcut behavior is unchanged. See [Apple's Accessibility permission guide](https://support.apple.com/guide/mac-help/mh43185/mac).

## Development and contributions

See [CONTRIBUTING](CONTRIBUTING.md) for development setup, tests and code standards, [architecture](docs/architecture.md) for module boundaries, and [testing](docs/testing.md) for native desktop checks. Install optional Paddle support with `pip install '.[paddle]'` when its native runtime is available.

## 🛠️ Tech Stack
* **GUI:** PySide6
* **OCR:** pytesseract, easyocr
* **Translation:** Google Translate (via curl_cffi), DeepL API
* **Desktop Environments:** KDE Plasma (optimized) / GNOME

## System tray and window shortcuts

At startup, a balloon points to the tray icon for ten seconds to show where the USTA menu is. It does not require notification permission or take keyboard focus.

The USTA tray menu lets you show/hide the main window and translation overlay
independently, start or stop OCR, select a capture region, select a temporary
region, and quit. Start is disabled while OCR is running; Stop is disabled while
OCR is stopped.
Temporary region selection is available while OCR is running and restores the
original region after ten seconds. Hiding either window keeps OCR and translation
running. Shown windows stay above other applications, retaining the existing
macOS fullscreen overlay behavior and Linux window-manager support.

The **Show/hide main window** shortcut (default **Shift+Alt+M**) uses the same action
as the tray menu. Existing saved shortcut combinations are retained. Closing the
main window with **X** hides it; use **Quit Application** in the tray menu to exit.

On Linux, a desktop with system tray support is required to display the icon
(some GNOME configurations need a tray extension). If no tray is available, **X**
exits normally so the application cannot become inaccessible in the background.

## macOS installation

Download the `.dmg` file from the [latest release](https://github.com/sedataym/usta/releases/latest), open it, and drag USTA into the Applications folder to install.

---

## ⚠️ Legal Disclaimer and User Responsibility

USTA is provided as-is, without any express or implied warranties, guarantees, or assurances of fitness for a particular purpose. By installing, running, modifying, or distributing this application, you acknowledge that you do so entirely at your own risk.

The user is solely responsible for any and all consequences, damages, losses, liabilities, or legal issues that may arise from the use or misuse of USTA. This includes, but is not limited to, damage to the computer or operating system on which the application is run, loss or corruption of data, performance degradation, privacy or security incidents, unintended screen capture, incorrect OCR output, inaccurate translations, interruption of other applications, or conflicts with system components, drivers, desktop environments, capture portals, OCR engines, translation services, and third-party dependencies.

USTA may process visible screen content, interact with local desktop capture mechanisms, use OCR engines, communicate with translation providers, and expose translation data through local IPC features. Users are responsible for ensuring that their use of the application complies with all applicable laws, regulations, software licenses, platform terms of service, privacy obligations, copyright rules, workplace policies, game or media service terms, and any restrictions related to capturing, processing, translating, storing, broadcasting, or sharing on-screen content.

The developers, maintainers, contributors, and distributors of USTA shall not be held liable for any direct, indirect, incidental, consequential, special, exemplary, or punitive damages resulting from the application, including damages caused by user configuration, third-party services, external integrations, dependency behavior, system incompatibilities, or any other circumstance connected to the use of the software.

If you do not accept full responsibility for the risks described above, you should not install, run, or use USTA.
