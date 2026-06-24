"""把所有 emoji 替换成纯文字，避免在 msyh 字体下显示方框"""
import re
from pathlib import Path

ROOT = Path(r"F:\mywork\CurserProject\ReadBookSoon\distiller\views")

# emoji → 纯文字映射
EMOJI_MAP = {
    "📖": "[蒸]",       # 蒸馏 tab 图标
    "📚": "[书]",       # 阅读 tab 图标
    "⚙": "[设]",        # 设置 tab 图标
    "🔄": "[刷]",       # 刷新
    "📂": "[夹]",       # 打开文件夹
    "✕": "X",          # 关闭
    "📕": "[本]",       # 示例
    "▶": ">",          # 播放/开始
    "🚀": ">>",         # 启动
    "🔥": "!",          # 处理中
    "❌": "[X]",        # 错误
    "✓": "OK",         # 完成
    "⚠": "[!]",        # 警告
    "📖  ": "[蒸] ",    # 蒸馏（带空格）
    "📂  ": "[夹] ",    # 打开（带空格）
    "🔄  ": "[刷] ",    # 刷新（带空格）
    "✕  ": "X  ",       # 关闭（带空格）
    "📕  ": "[本] ",    # 示例（带空格）
    "▶  ": ">  ",       # 开始（带空格）
    "🚀  ": ">>  ",     # 启动（带空格）
    "🔥  ": "!  ",      # 处理中（带空格）
    "❌  ": "[X]  ",    # 错误（带空格）
    "✓  ": "OK  ",     # 完成（带空格）
    "⚠  ": "[!]  ",    # 警告（带空格）
}

kv_files = list(ROOT.rglob("*.kv"))
for f in kv_files:
    content = f.read_text(encoding="utf-8")
    orig = content
    for emoji, text in EMOJI_MAP.items():
        content = content.replace(emoji, text)
    if content != orig:
        f.write_text(content, encoding="utf-8")
        print(f"Updated: {f}")
