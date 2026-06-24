"""精简版 EPUB 生成（含原文片段 sidecar）"""

from __future__ import annotations

import json

import ebooklib
from ebooklib import epub

from distiller.models.book import Chapter
from distiller.models.project import DistillProject
from distiller.utils.logger import get_logger


logger = get_logger("epub_generator")


class EPUBGenerator:
    """生成精简版 EPUB + snippets.json sidecar"""

    def generate(self, project: DistillProject) -> str:
        """
        从 DistillProject 生成精简版 EPUB
        Returns: 输出文件路径
        """
        book = epub.EpubBook()

        book.set_identifier(f"distilled-{project.id}")
        book.set_title(f"【精简版】{project.book.title}")
        book.set_language("zh")
        book.add_author(project.book.author)

        css = self._get_css()
        css_item = epub.EpubItem(
            uid="style",
            file_name="style/default.css",
            media_type="text/css",
            content=css,
        )
        book.add_item(css_item)

        snippets_index: dict[str, dict] = {}
        spine = ["nav"]
        toc: list[epub.Link] = []

        for ch in project.distilled_book.chapters:
            chapter_body, chapter_snippets = self._build_chapter_html(ch)
            snippets_index.update(chapter_snippets)

            chapter_epub = epub.EpubHtml(
                title=ch.title,
                file_name=f"chapter_{ch.index:03d}.xhtml",
                lang="zh",
            )
            chapter_epub.set_content(chapter_body)
            chapter_epub.add_item(css_item)
            book.add_item(chapter_epub)
            spine.append(chapter_epub)
            toc.append(epub.Link(
                chapter_epub.file_name,
                f"第{ch.index + 1}章 {ch.title}",
                f"ch{ch.index}",
            ))

        book.toc = toc
        book.spine = spine
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())

        snippets_item = epub.EpubItem(
            uid="snippets",
            file_name="snippets.json",
            media_type="application/json",
            content=json.dumps(
                {"version": 1, "snippets": snippets_index},
                ensure_ascii=False,
            ).encode("utf-8"),
        )
        book.add_item(snippets_item)

        output_path = project.output_path or f"distilled_{project.book.id}.epub"
        epub.write_epub(output_path, book)
        logger.info("EPUB 已生成: %s (sidecar 包含 %d 条原文片段)", output_path, len(snippets_index))
        return output_path

    # ——— 内部 ———

    def _build_chapter_html(self, chapter: Chapter) -> tuple[str, dict[str, dict]]:
        """构建单章节 HTML body 片段，返回 (body_html, snippets_dict)

        body_html 直接喂给 EpubHtml.set_content()，由 ebooklib 包装完整文档。
        """
        snippets: dict[str, dict] = {}
        paragraphs_html: list[str] = []

        for para in chapter.paragraphs:
            paragraphs_html.append(f"<p>{self._escape(para.text)}</p>")

            if para.source:
                href = para.source.to_href()
                anchor = (
                    f'<p class="source-anchor">'
                    f'<a href="{href}">'
                    f'[蒸] {self._escape(para.source.to_anchor_text())}</a></p>'
                )
                snippets[href] = {
                    "chapter_title": para.source.chapter_title,
                    "paragraph_range": [para.source.start_index, para.source.end_index],
                    "text": para.source.original_text,
                }
            else:
                anchor = ""

            paragraphs_html.append(anchor)

        # 章节标题：使用原著标题，不加「第N章」前缀
        # 如果原标题为空，则留空（不编造章节名）
        if chapter.title:
            # 去掉可能已有的「第N章 」前缀（避免和章节号重复）
            title_text = chapter.title
            import re
            title_text = re.sub(r"^第\s*\d+\s*章\s*[、.\s]*", "", title_text)
            heading = f'<h1>{self._escape(title_text)}</h1>'
        else:
            # 原著无章节名，保持空白
            heading = ""

        header = (
            f'<div class="chapter-header">'
            f'{heading}'
            f'<p class="summary">{self._escape(chapter.summary)}</p>'
            f'<p class="compression-info">'
            f'压缩比 {chapter.compression_ratio:.0%} · '
            f'原文{chapter.original_word_count}字 → {chapter.distilled_word_count}字'
            f'</p></div>'
        )
        body = header + "\n" + "\n".join(paragraphs_html)
        return body, snippets

    @staticmethod
    def _escape(text: str) -> str:
        """HTML 实体转义"""
        return (
            text.replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;")
        )

    @staticmethod
    def _get_css() -> bytes:
        """默认样式"""
        return (
            "body { font-family: serif; line-height: 1.8; margin: 1em; }\n"
            "h1 { font-size: 1.5em; margin-bottom: 0.3em; }\n"
            ".summary { color: #555; font-style: italic; margin-bottom: 0.5em; }\n"
            ".compression-info { color: #999; font-size: 0.85em; margin-bottom: 1em; }\n"
            ".source-anchor { text-align: right; margin: 0.3em 0 1em 0; }\n"
            ".source-anchor a { color: #8B4513; text-decoration: none; font-size: 0.85em; }\n"
            ".source-anchor a:hover { text-decoration: underline; }\n"
        ).encode("utf-8")
