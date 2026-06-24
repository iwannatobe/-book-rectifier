"""一次提炼任务的完整状态"""

from dataclasses import dataclass, field
from typing import Optional
import uuid

from distiller.models.book import Book, CompressionLevel


@dataclass
class DistillProject:
    """一次提炼任务"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    book: Book = field(default_factory=Book)
    level: CompressionLevel = CompressionLevel.STANDARD
    distilled_book: Optional[Book] = None  # 精简版结果
    output_path: str = ""                   # 输出EPUB路径
    total_cost: float = 0.0                # API总费用（美元）
    processed_chapters: int = 0             # 已处理章节数
    status: str = "pending"                 # pending/processing/completed/failed/cancelled
    config: Optional[object] = None         # AppConfig 实例（运行时注入，避免循环依赖）
