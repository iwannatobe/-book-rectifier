"""App 配置：LLM / 提炼 / 缓存 / 并发 / 重试 / 阅读偏好"""

from dataclasses import dataclass, field, asdict
from pathlib import Path
import json
import os

from distiller.models.book import CompressionLevel


CONFIG_DIR = Path.home() / ".distiller"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class AppConfig:
    # LLM 配置
    api_key: str = ""
    api_base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-v4-flash"
    temperature: float = 0.3
    max_tokens: int = 4096

    # 提炼配置
    default_level: CompressionLevel = CompressionLevel.STANDARD

    # 缓存配置
    cache_dir: str = ""

    # 并发与重试
    max_concurrent_chapters: int = 3
    max_retries: int = 3
    retry_base_delay: float = 2.0

    # 长章节切分
    max_input_tokens_per_request: int = 6000

    # 阅读偏好
    reading_font_size: int = 16
    reading_theme: str = "light"  # "light" | "dark"

    # ——— 持久化 ———

    @classmethod
    def load(cls) -> "AppConfig":
        """从 ~/.distiller/config.json 加载，不存在则返回默认"""
        if not CONFIG_FILE.exists():
            return cls()
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            return cls()
        # 反序列化 default_level
        if "default_level" in raw and isinstance(raw["default_level"], str):
            try:
                raw["default_level"] = CompressionLevel(raw["default_level"])
            except ValueError:
                raw["default_level"] = CompressionLevel.STANDARD
        return cls(**raw)

    def save(self) -> None:
        """写入 ~/.distiller/config.json"""
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        data = asdict(self)
        # enum 转字符串
        data["default_level"] = self.default_level.value
        # api_key 落盘前可考虑加密；MVP 阶段先明文（待加固）
        tmp = CONFIG_FILE.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_FILE)

    @property
    def effective_cache_dir(self) -> Path:
        """实际使用的缓存目录，未配置则用默认"""
        if self.cache_dir:
            return Path(self.cache_dir)
        return CONFIG_DIR / "cache"
