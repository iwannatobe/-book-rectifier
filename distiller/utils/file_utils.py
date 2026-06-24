"""文件/路径工具"""

from pathlib import Path


def safe_filename(name: str, fallback: str = "untitled") -> str:
    """清洗文件名，移除非法字符"""
    bad = '<>:"/\\|?*'
    for ch in bad:
        name = name.replace(ch, "_")
    name = name.strip().strip(".")
    return name or fallback


def ensure_dir(path: str | Path) -> Path:
    """确保目录存在，返回 Path"""
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p
