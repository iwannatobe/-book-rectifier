"""EPUB 解析器"""

from __future__ import annotations

import re

import ebooklib
from bs4 import BeautifulSoup
from ebooklib import epub

from distiller.models.book import Book, Chapter, Paragraph


class EPUBParser:
    """EPUB 文件解析器

    支持标准 EPUB2/3，提取章节结构与文本。
    不支持：加密 DRM、音频/视频内容。
    """

    # 跳过明显非正文的最小字符数
    MIN_CHAPTER_CHARS = 50

    def parse(self, file_path: str) -> Book:
        """解析 EPUB 文件，返回 Book 对象"""
        book_epub = epub.read_epub(file_path)

        book = Book(
            title=self._get_metadata(book_epub, "title") or "未命名",
            author=self._get_metadata(book_epub, "creator") or "未知",
            file_path=file_path,
            metadata=self._get_all_metadata(book_epub),
        )

        # 从 TOC 构建 {file_name: [title, ...]} 映射
        toc_titles = self._build_toc_title_map(book_epub)
        book.chapters = self._extract_chapters(book_epub, toc_titles)
        return book

    def _build_toc_title_map(self, book_epub) -> dict[str, list[str]]:
        """从 EPUB 的 TOC 构造 {file_name: [title1, title2, ...]} 映射

        TOC 可能嵌套、可能多个条目指向同一文件，保留所有
        """
        result: dict[str, list[str]] = {}

        def _walk(items):
            for item in items:
                if isinstance(item, (list, tuple)):
                    if len(item) == 2 and hasattr(item[0], "title"):
                        section, sub = item
                        # section 自己有 href
                        if hasattr(section, "href") and section.href:
                            f = section.href.split("#")[0]
                            if f:
                                result.setdefault(f, []).append(section.title)
                        _walk(sub)
                    else:
                        _walk(item)
                elif hasattr(item, "href") and item.href:
                    f = item.href.split("#")[0]
                    if f:
                        result.setdefault(f, []).append(item.title)

        _walk(book_epub.toc)
        return result

    # ——— 内部方法 ———

    @staticmethod
    def _get_metadata(book_epub, field: str) -> str:
        """提取 EPUB 元数据单值"""
        try:
            values = book_epub.get_metadata("DC", field)
            if values:
                value = values[0]
                # ebooklib 返回 (value, {attrs}) 元组
                return value[0] if isinstance(value, tuple) else str(value)
        except Exception:
            pass
        return ""

    @staticmethod
    def _get_all_metadata(book_epub) -> dict:
        """提取全部 DC 元数据为扁平 dict"""
        out: dict = {}
        for field in ("title", "creator", "language", "publisher", "date", "identifier"):
            try:
                values = book_epub.get_metadata("DC", field)
                if values:
                    first = values[0]
                    val = first[0] if isinstance(first, tuple) else str(first)
                    out[field] = val
            except Exception:
                continue
        return out

    def _extract_chapters(self, book_epub, toc_titles: dict[str, list[str]] | None = None) -> list[Chapter]:
        """从 EPUB 中提取章节

        标题优先级：
        1. TOC 中指向此文件的第一个未用过的条目（最接近原书意图）
        2. h1/h2/h3
        3. <title>
        4. 空字符串（不编造「第N章」）

        会自动跳过"书名页/版权页/目录/前言/序言"等前置内容。
        """
        if toc_titles is None:
            toc_titles = {}
        title_index_used: dict[str, int] = {}

        # 前置内容的常见标题
        FRONT_MATTER_TITLES = {
            "书名页", "版权页", "版权", "目录", "目次",
            "扉页", "序言", "前言", "序", "跋", "自序", "后记",
            "封面", "封底", "题词", "献词", "致谢", "acknowledgments",
            "title page", "copyright", "contents", "preface", "foreword",
            "acknowledgements", "dedication", "epigraph",
        }

        chapters: list[Chapter] = []
        chapter_index = 0

        FRONT_MATTER_NAMES = ("titlepage", "copyright", "colophon")

        for item_id, _ in book_epub.spine:
            item = book_epub.get_item_with_id(item_id)
            if item is None:
                continue
            if item.get_type() != ebooklib.ITEM_DOCUMENT:
                continue

            fname = item.file_name.lower()
            if any(k in fname for k in FRONT_MATTER_NAMES):
                continue
            if "nav" in fname or fname == "nav.xhtml":
                continue

            content = item.get_content()
            try:
                html = content.decode("utf-8", errors="ignore")
            except Exception:
                continue

            soup = BeautifulSoup(html, "html.parser")
            if self._is_nav_page(soup, item.file_name):
                continue

            text = soup.get_text(separator="\n").strip()
            if len(text) < self.MIN_CHAPTER_CHARS:
                continue

            # —— 标题：TOC 优先 ——
            title = ""
            toc_list = toc_titles.get(item.file_name, [])
            if toc_list:
                idx = title_index_used.get(item.file_name, 0)
                if idx < len(toc_list):
                    title = toc_list[idx]
                    title_index_used[item.file_name] = idx + 1
            if not title:
                title = self._extract_title(soup)

            # 跳过前置内容（按标题识别）
            if title.strip() in FRONT_MATTER_TITLES:
                continue

            chapter = Chapter(
                index=chapter_index,
                title=title,
                paragraphs=[Paragraph(text=p) for p in self._split_paragraphs(text)],
                original_word_count=len(text),
            )
            chapters.append(chapter)
            chapter_index += 1

        return chapters

    @staticmethod
    def _is_nav_page(soup: BeautifulSoup, file_name: str = "") -> bool:
        """判断是否为目录/导航页"""
        # 1. 文件名包含 nav/toc 关键词
        fname_lower = file_name.lower()
        if any(k in fname_lower for k in ("nav", "toc", "contents")):
            return True
        # 2. 标准 EPUB3 nav 元素
        if soup.find("nav", attrs={"epub:type": "toc"}):
            return True
        # 3. 兜底：无 h1/h2 但链接很多且文字少
        if soup.find(["h1", "h2"]):
            return False
        links = soup.find_all("a")
        text = soup.get_text().strip()
        return len(links) > 5 and len(text) < 200

    @staticmethod
    def _extract_title(soup: BeautifulSoup) -> str:
        """从 HTML 中提取章节标题"""
        for tag in ("h1", "h2", "h3"):
            heading = soup.find(tag)
            if heading:
                title = heading.get_text().strip()
                if title:
                    return title
        # 兜底：取 <title>
        title_tag = soup.find("title")
        if title_tag:
            return title_tag.get_text().strip()
        return ""

    @staticmethod
    def _split_paragraphs(text: str) -> list[str]:
        """按段落拆分，清洗空白"""
        raw = re.split(r"\n\s*\n", text)
        return [p.strip() for p in raw if p.strip() and len(p.strip()) > 10]
