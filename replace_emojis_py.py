"""把 Python 字符串中的 emoji 也替换掉"""
import re
from pathlib import Path

ROOT = Path(r"F:\mywork\CurserProject\ReadBookSoon\distiller")

EMOJI_MAP = {
    "📖": "[蒸]",
    "📚": "[书]",
    "⚙": "[设]",
    "🔄": "[刷]",
    "📂": "[夹]",
    "✕": "X",
    "📕": "[本]",
    "▶": ">",
    "🚀": ">>",
    "🔥": "!",
    "❌": "[X]",
    "✓": "OK",
    "⚠": "[!]",
}

py_files = list(ROOT.rglob("*.py"))
for f in py_files:
    content = f.read_text(encoding="utf-8")
    orig = content
    for emoji, text in EMOJI_MAP.items():
        content = content.replace(emoji, text)
    if content != orig:
        f.write_text(content, encoding="utf-8")
        print(f"Updated: {f}")
