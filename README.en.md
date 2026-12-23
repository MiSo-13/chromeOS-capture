# ChromeOS Capture

A free, open-source screenshot editor for Chromebooks. Edit, annotate and copy screenshots taken with the built-in ChromeOS screen capture tool. Runs in the ChromeOS Linux development environment (Crostini).

[Download](https://github.com/MiSo-13/chromeOS-capture/releases) · [한국어](README.md)

![Screenshot editor with highlights, shapes, arrows, numbers and check marks](docs/images/editor.png)

## Install or update

1. Enable the Linux development environment in ChromeOS settings.
2. Run `dpkg --print-architecture` in the Linux terminal.
3. Download the matching AMD64 or ARM64 `.deb` from [Releases](https://github.com/MiSo-13/chromeOS-capture/releases) and move it to Linux files.
4. Install it from the folder containing the package. Replace the filename with the one you downloaded.

```bash
sudo apt update
sudo apt install ./chromeos-capture_0.2.0_amd64.deb
```

Open ChromeOS Capture from the Linux apps launcher. Use the same installation method to update; your settings are retained. The app interface is currently in Korean.

## Setup

1. Create a screenshot folder in the ChromeOS Files app and share it with Linux.
2. Press Ctrl+Shift+Show windows and set the ChromeOS screen capture tool to save screenshots in that folder.
3. In ChromeOS Capture, open Settings (환경 설정) → General (일반) → Capture folder (캡처 전용 폴더) and select the same folder.

New screenshots are imported and copied to the clipboard while the app is running. You can also open or paste an image without connecting a screenshot folder.

## Edit and save

- Annotate with a pen, highlighter, shapes, arrows, text, numbers and check marks. Crop, rotate, flip, blur or redact.
- Paste or drop images onto the canvas. Select an element to move, resize, duplicate or change its order.
- Tool settings are saved automatically.
- Save as PNG, JPG or WebP. Choose the destination folder, image quality and filename pattern in Settings → Save (저장).

Keep the capture and save folders separate. Auto-save saves the original, unedited screenshot; copy or save the edited image separately. Original capture files are retained by default.

Use solid black redaction rather than blur for sensitive information, and check the original file and clipboard history.

| Shortcut | Action |
| --- | --- |
| Ctrl+Show windows / Ctrl+Shift+Show windows | Screen / region or window capture |
| Ctrl+O | Open image |
| Ctrl+V / Ctrl+Shift+V | Paste onto canvas / open as new image |
| Ctrl+C | Copy |
| Ctrl+S / Ctrl+Shift+S | Save / Save as |
| Ctrl+Z / Ctrl+Y | Undo / Redo |
| Ctrl+D / Delete | Duplicate / delete selected element |
| Arrow / Shift+arrow | Move by 1px / 10px |
| Shift+drag | Draw a straight highlight |
| Ctrl+W / Ctrl+Q | Close image / quit |

## Background and troubleshooting

Settings → General lets you start the app when Linux starts and keep watching for screenshots after closing the window. Quit via Ctrl+Q or the background indicator. The image list is cleared on exit.

If screenshots are not imported, check that the folder is shared with Linux. Dropped files must be accessible from Linux. Run `chromeos-capture --diagnose` for troubleshooting. ChromeOS Capture uses the built-in screenshot tool; it does not take screenshots directly.

To uninstall, disable autostart, quit the app and run `sudo apt remove chromeos-capture`. Settings and saved images are retained.

Images are processed locally.

[Report an issue](https://github.com/MiSo-13/chromeOS-capture/issues) · [Source and release instructions (Korean)](docs/release.md)

License: [GPL-3.0](LICENSE)
