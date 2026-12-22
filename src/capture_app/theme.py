"""Qt 팔레트와 편집 도구 아이콘을 관리합니다."""

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PyQt6.QtSvg import QSvgRenderer


def theme_palette(system: QPalette, theme: str) -> QPalette:
    if theme == "system":
        return QPalette(system)
    dark = theme == "dark"
    colors = {
        "Window": "#202124" if dark else "#f5f6f8",
        "WindowText": "#e8eaed" if dark else "#202124",
        "Base": "#292b30" if dark else "#ffffff",
        "AlternateBase": "#34373d" if dark else "#edf0f4",
        "Text": "#e8eaed" if dark else "#202124",
        "Button": "#34373d" if dark else "#ffffff",
        "ButtonText": "#e8eaed" if dark else "#202124",
        "Highlight": "#375c99" if dark else "#cce0ff",
        "HighlightedText": "#ffffff" if dark else "#123b75",
        "ToolTipBase": "#34373d" if dark else "#ffffff",
        "ToolTipText": "#e8eaed" if dark else "#202124",
        "PlaceholderText": "#a1a5ae" if dark else "#667085",
        "Link": "#8ab4f8" if dark else "#185abc",
    }
    palette = QPalette(system)
    for name, color in colors.items():
        palette.setColor(getattr(QPalette.ColorRole, name), QColor(color))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor("#777b83" if dark else "#969ca6"))
    return palette


# 외부 아이콘 테마에 의존하지 않는 24px 벡터 도구 아이콘입니다.
PATHS = {
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9 9a3 3 0 1 1 4.8 2.4c-1 .7-1.8 1.2-1.8 2.6m0 3h.01"/>',
    "capture": '<path d="M9 3H3v6m12-6h6v6M3 15v6h6m6 0h6v-6"/><rect x="7" y="7" width="10" height="10" rx="1"/>',
    "next": '<path d="M5 5l10 7-10 7zM19 5v14"/>',
    "open": '<path d="M3 7V5h7l2 3h9v11H3zM3 19l4-9h14"/>',
    "paste": '<rect x="6" y="5" width="14" height="16" rx="2"/><rect x="9" y="3" width="8" height="4" rx="1"/>',
    "paste_new": '<rect x="4" y="5" width="16" height="16" rx="2"/><rect x="8" y="3" width="8" height="4" rx="1"/><path d="M8 13h8m-4-4v8"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 4H4v12"/>',
    "save": '<path d="M4 3h13l4 4v14H3V3z"/><path d="M7 3v7h10V3M7 21v-7h10v7"/>',
    "select": '<path d="M5 3l14 10-7 1-3 7z"/>',
    "pen": '<path d="M4 20l2-6L17 3l4 4L10 18zM14 6l4 4"/>',
    "highlighter": '<path d="M4 19l3-5 10-10 4 4-10 10zM3 21h11M13 8l4 4"/>',
    "rectangle": '<rect x="3" y="5" width="18" height="14" rx="1"/>',
    "ellipse": '<ellipse cx="12" cy="12" rx="9" ry="7"/>',
    "line": '<path d="M4 20L20 4"/>',
    "arrow": '<path d="M4 20L20 4m-9 0h9v9"/>',
    "text": '<path d="M4 5h16M12 5v15M8 20h8"/>',
    "check": '<path d="M4 12l5 5L20 6"/>',
    "number": '<circle cx="12" cy="12" r="9"/><path d="M10 9l2-2v10m-3 0h6"/>',
    "rotate_left": '<path d="M3 10a9 9 0 1 1 2 7M3 3v7h7"/><rect x="9" y="9" width="7" height="7" rx="1"/>',
    "rotate_right": '<path d="M21 10a9 9 0 1 0-2 7m2-14v7h-7"/><rect x="8" y="9" width="7" height="7" rx="1"/>',
    "flip_horizontal": '<path d="M12 3v3m0 3v3m0 3v3m0 3v1M8 5 3 19h5zM16 5l5 14h-5z"/>',
    "flip_vertical": '<path d="M3 12h3m3 0h3m3 0h3m3 0h1M5 8l14-5v5zM5 16l14 5v-5z"/>',
    "resize": '<rect x="3" y="3" width="18" height="18" rx="1"/><path d="M9 15 16 8m-5 0h5v5M9 11v4h4"/>',
    "crop": '<path d="M6 3v15h15M3 6h15v15"/>',
    "mosaic": '<rect x="3" y="3" width="18" height="18"/><path d="M9 3v18m6-18v18M3 9h18M3 15h18"/>',
    "blur": '<path d="M12 3c2 4 7 9 7 13a7 7 0 0 1-14 0c0-4 5-9 7-13z"/><path d="M9 16a3 3 0 0 0 3 3"/>',
    "redact": '<rect x="3" y="6" width="18" height="12" rx="1" fill="currentColor"/>',
    "undo": '<path d="M9 5L3 11l6 6M3 11h11a6 6 0 0 1 6 6"/>',
    "redo": '<path d="M15 5l6 6-6 6m6-6H10a6 6 0 0 0-6 6"/>',
    "delete": '<path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/>',
    "fit": '<path d="M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5"/><rect x="7" y="7" width="10" height="10"/>',
    "minus": '<path d="M5 12h14"/>',
    "plus": '<path d="M5 12h14M12 5v14"/>',
    "settings": '<circle cx="12" cy="12" r="4"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4M5 5l3 3m8 8 3 3M5 19l3-3m8-8 3-3"/>',
}


def tool_icon(name: str, color: QColor) -> QIcon:
    path = PATHS[name].replace("currentColor", color.name())
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<g fill="none" stroke="{color.name()}" stroke-width="1.8" '
           f'stroke-linecap="round" stroke-linejoin="round">{path}</g></svg>')
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(48, 48)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)
