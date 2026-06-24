"""字体注册：解决中文方框乱码问题

Kivy 默认字体（Roboto）不含 CJK 字符，需要在启动时注册一个支持中文的字体。
Windows 上系统自带微软雅黑/黑体/宋体，直接复用。
"""

import os
import platform
from pathlib import Path

from kivy.core.text import LabelBase
from kivy.logger import Logger


# 各平台常见 CJK 字体路径（按优先级尝试）
CJK_FONT_CANDIDATES = {
    "Windows": [
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
        r"C:\Windows\Fonts\simsun.ttc",
        r"C:\Windows\Fonts\msyhbd.ttc",
    ],
    "Darwin": [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/Library/Fonts/Songti.ttc",
    ],
    "Linux": [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
        "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
    ],
}


DEFAULT_FONT_NAME = "AppCJK"
GLOBAL_FONT_NAME = "Roboto"


def register_fonts() -> str:
    """注册 CJK 字体并设为默认"""
    global _REGISTERED_FONT_PATH
    system = platform.system()
    candidates = CJK_FONT_CANDIDATES.get(system, [])

    regular = ""
    for path in candidates:
        if Path(path).exists():
            regular = path
            break

    if not regular:
        Logger.warning("fonts: 未找到系统 CJK 字体，中文可能显示为方框")
        return ""

    # 用同一个字体做 regular 和 bold
    LabelBase.register(
        DEFAULT_FONT_NAME,
        regular,
        regular,
        regular,
        regular,
    )
    LabelBase.register(
        GLOBAL_FONT_NAME,
        regular,
        regular,
        regular,
        regular,
    )
    _REGISTERED_FONT_PATH = regular
    Logger.info("fonts: 已注册 CJK 字体: %s ← %s", GLOBAL_FONT_NAME, os.path.basename(regular))

    # 清理 Kivy 的字体纹理缓存
    try:
        from kivy.core.text import Label as CoreLabel
        cache_dir = CoreLabel.cache_dir if hasattr(CoreLabel, 'cache_dir') else None
        if cache_dir:
            import shutil
            shutil.rmtree(cache_dir, ignore_errors=True)
            Logger.info("fonts: 已清理字体缓存 %s", cache_dir)
    except Exception as e:
        Logger.warning("fonts: 清理缓存失败: %s", e)
    return regular


def get_font_path() -> str:
    """获取已注册的 CJK 字体路径"""
    if _REGISTERED_FONT_PATH is None:
        register_fonts()
    return _REGISTERED_FONT_PATH or ""
