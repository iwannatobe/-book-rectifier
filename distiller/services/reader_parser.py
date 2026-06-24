"""精简版 EPUB → 阅读视图数据"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import ebooklib
from bs4 import BeautifulSoup
from ebooklib import epub

from distiller.models.book import DisplayBlock, DisplayBlockKind
from distiller.utils.logger import get_logger


logger = get_logger("reader_parser")


@dataclass
class ChapterView:
    """阅读端章节数据"""
    title: str                # 原书标题（可能是空字符串）
    display_title: str        # 用于导航的显示标题（原书无标题时回退到「第N章」）
    file_name: str
    blocks: list[DisplayBlock]


class ReaderParser:
    """解析精简版 EPUB → 阅读视图数据

    输出：
    - chapters: list[ChapterView]   每章的 DisplayBlock 列表
    - snippets: dict[href -> dict]  原文片段查表

    解析在子线程或分帧任务中调用，避免阻塞 UI。
    """

    # 中文字符宽度估算（sp(16) 时约 28 字/行）
    AVG_CHAR_PER_LINE = 28
    LINE_HEIGHT_RATIO = 1.8

    def parse(self, epub_path: str) -> tuple[list[ChapterView], dict[str, Any]]:
        """同步解析入口"""
        book = epub.read_epub(epub_path)
        snippets = self._load_snippets(book)
        chapters: list[ChapterView] = []

        for chapter_index, item in enumerate(
            book.get_items_of_type(ebooklib.ITEM_DOCUMENT)
        ):
            if item.file_name == "nav.xhtml" or "nav" in item.file_name.lower():
                continue
            try:
                html = item.get_content().decode("utf-8", errors="ignore")
            except Exception:
                continue

            blocks = self._parse_xhtml(html, font_size=16)
            if not blocks:
                continue

            # 标题：优先用原书标题（不含「第N章」前缀）
            # 如果没有，存空字符串（不编造）
            title = self._extract_title(blocks)
            # 同时保留一个 display_title 用于侧边栏导航
            display = self._display_title(title, chapter_index)
            chapters.append(ChapterView(
                title=title,
                display_title=display,
                file_name=item.file_name,
                blocks=blocks,
            ))
        logger.info("解析精简EPUB: %d章, %d条原文片段", len(chapters), len(snippets))
        return chapters, snippets

    # ——— 内部 ———

    def _load_snippets(self, book) -> dict[str, Any]:
        # 遍历所有 items（不只 document 类型，因为 snippets.json 是 application/json）
        for item in book.get_items():
            if item.file_name == "snippets.json":
                try:
                    data = json.loads(item.get_content().decode("utf-8"))
                    return data.get("snippets", {})
                except (json.JSONDecodeError, UnicodeDecodeError) as e:
                    logger.warning("snippets.json 解析失败: %s", e)
                    return {}
        return {}

    def _parse_xhtml(self, html: str, font_size: int) -> list[DisplayBlock]:
        soup = BeautifulSoup(html, "html.parser")
        blocks: list[DisplayBlock] = []

        for elem in soup.find_all(["h1", "p"]):
            if elem.name == "h1":
                blocks.append(self._mk_block(
                    DisplayBlockKind.HEADING,
                    elem.get_text().strip(),
                    int(font_size * 1.5),
                    "heading",
                ))
                continue

            cls = elem.get("class", [])
            text = elem.get_text().strip()
            if not text:
                continue

            if "summary" in cls:
                kind, fs, hint = DisplayBlockKind.SUMMARY, int(font_size * 0.85), "summary"
            elif "compression-info" in cls:
                kind, fs, hint = DisplayBlockKind.META, int(font_size * 0.75), "meta"
            elif "source-anchor" in cls:
                a = elem.find("a")
                href = a.get("href", "") if a else ""
                kind = DisplayBlockKind.ANCHOR
                fs = int(font_size * 0.85)
                block = self._mk_block(kind, a.get_text().strip() if a else text, fs, "anchor")
                block.href = href
                block.block_id = href
                blocks.append(block)
                continue
            else:
                kind, fs, hint = DisplayBlockKind.PARAGRAPH, font_size, "paragraph"

            blocks.append(self._mk_block(kind, text, fs, hint))

        return blocks

    def _mk_block(
        self, kind: DisplayBlockKind, text: str, font_size: int, kind_hint: str
    ) -> DisplayBlock:
        """构造 DisplayBlock，预计算高度避免 Kivy texture_size 延迟"""
        lines = max(1, len(text) // self.AVG_CHAR_PER_LINE + 1)
        extra = {
            "heading": 16, "summary": 8, "meta": 6, "anchor": 8, "paragraph": 4,
        }.get(kind_hint, 4)
        height = int(lines * font_size * self.LINE_HEIGHT_RATIO) + extra

        return DisplayBlock(
            kind=kind,
            text=text,
            block_id=f"{kind.value}-{hash(text) & 0xffff:04x}-{len(text)}",
            height=height,
        )

    @staticmethod
    def _extract_title(blocks: list[DisplayBlock], chapter_index: int = 0) -> str:
        """从 blocks 提取章节标题
        如果 h1 为空（原著无标题），返回空字符串（与原书一致）
        """
        for b in blocks:
            if b.kind == DisplayBlockKind.HEADING:
                title = b.text.strip()
                # 去掉可能存在的「第N章 」前缀
                if title:
                    import re
                    title = re.sub(r"^第\s*\d+\s*章\s*[、.\s]*", "", title)
                return title
        return ""

    @staticmethod
    def _display_title(title: str, chapter_index: int) -> str:
        """用于侧边栏导航的显示标题
        如果原书无标题，使用「第N章」便于导航
        """
        if title:
            return title
        return f"第{chapter_index + 1}章"
