"""数据模型：Book / Chapter / Paragraph / SourceLocation / DisplayBlock"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import uuid


class CompressionLevel(Enum):
    """压缩档位"""
    BRIEF = "brief"       # 精简 ~1/10
    STANDARD = "standard" # 标准 ~1/5
    DEEP = "deep"         # 深度 ~1/3

    @property
    def label(self) -> str:
        return {
            CompressionLevel.BRIEF: "精简 (~1/10)",
            CompressionLevel.STANDARD: "标准 (~1/5)",
            CompressionLevel.DEEP: "深度 (~1/3)",
        }[self]

    @property
    def ratio(self) -> float:
        return {
            CompressionLevel.BRIEF: 0.10,
            CompressionLevel.STANDARD: 0.20,
            CompressionLevel.DEEP: 0.33,
        }[self]


@dataclass
class SourceLocation:
    """原书坐标信息
    改为范围定位（start_index, end_index），记录该精简段落
    对应的原文段落区间。AI 重写常出现合并/重组，单点估算误差大。
    """
    chapter_index: int            # 原书章节索引（0-based）
    chapter_title: str            # 原书章节标题
    start_index: int = 0          # 原文段落起始索引（含）
    end_index: int = 0            # 原文段落结束索引（含）
    original_text: str = ""       # 对应原文片段（写入sidecar，弹窗直接展示）

    def to_anchor_text(self) -> str:
        """生成可读的锚点文本"""
        if self.start_index == self.end_index:
            return f"[原文第{self.chapter_index + 1}章 · 第{self.start_index + 1}段]"
        return f"[原文第{self.chapter_index + 1}章 · 第{self.start_index + 1}-{self.end_index + 1}段]"

    def to_href(self) -> str:
        """生成sidecar查表key"""
        return f"source://{self.chapter_index}/{self.start_index}"


@dataclass
class Paragraph:
    """段落"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    text: str = ""
    source: Optional[SourceLocation] = None  # 来源坐标（精简版有，原版无）


@dataclass
class Chapter:
    """章节"""
    index: int                          # 章节序号（0-based）
    title: str = ""
    paragraphs: list[Paragraph] = field(default_factory=list)
    summary: str = ""                   # 章节一句话总结（提炼后生成）
    original_word_count: int = 0        # 原文字符数
    distilled_word_count: int = 0       # 精简后字符数

    @property
    def compression_ratio(self) -> float:
        """实际压缩比"""
        if self.original_word_count == 0:
            return 0.0
        return self.distilled_word_count / self.original_word_count


@dataclass
class Book:
    """一本书"""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:12])
    title: str = ""
    author: str = ""
    file_path: str = ""                 # 原始EPUB路径
    chapters: list[Chapter] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)  # EPUB原始metadata

    @property
    def total_word_count(self) -> int:
        return sum(ch.original_word_count for ch in self.chapters)

    @property
    def chapter_count(self) -> int:
        return len(self.chapters)


class DisplayBlockKind(Enum):
    """RecycleView块类型"""
    HEADING = "heading"      # 章节大标题
    SUMMARY = "summary"      # 章节一句话总结
    META = "meta"            # 压缩比等元信息
    PARAGRAPH = "paragraph"  # 普通正文段
    ANCHOR = "anchor"        # 原书锚点（可点击）


@dataclass
class DisplayBlock:
    """阅读视图的最小渲染单元
    由 reader_parser 从精简 EPUB 的 XHTML 解析得到，
    喂给 RecycleView 的 data 列表。
    """
    kind: DisplayBlockKind
    text: str
    href: str = ""           # 仅 ANCHOR 有效，对应 sidecar key
    block_id: str = ""       # 唯一标识，RecycleView 复用判重用
    height: int = 0          # 预计算高度（按字符数×字号估算），避免texture_size延迟
