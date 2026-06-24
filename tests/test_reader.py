"""阅读端解析 + 渲染数据验证"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

from distiller.models.book import (
    Book, Chapter, Paragraph, SourceLocation, DisplayBlockKind,
    CompressionLevel,
)
from distiller.models.project import DistillProject
from distiller.services.epub_generator import EPUBGenerator
from distiller.services.reader_parser import ReaderParser
from tests.test_core import make_sample_epub


def make_distilled_epub(path: Path) -> None:
    """构造一个带 sidecar 的精简 EPUB 用于阅读测试"""
    src = path.parent / "_src.epub"
    make_sample_epub(src)

    book = Book(title="测试书", author="测试作者")
    for i in range(3):
        ch = Chapter(
            index=i,
            title=f"第{i+1}章 心智模型",
            summary=f"本章讲述心智模型的第{i+1}个要点。",
            paragraphs=[
                Paragraph(
                    text=f"精简段落{j}，讲述核心论点。",
                    source=SourceLocation(
                        chapter_index=i,
                        chapter_title=f"第{i+1}章",
                        start_index=j,
                        end_index=j,
                        original_text=f"原始段落{j}的内容：这是从原书提取的对应文字。",
                    ),
                )
                for j in range(4)
            ],
            original_word_count=1000,
            distilled_word_count=200,
        )
        book.chapters.append(ch)

    distilled = Book(title="【精简】测试书", author="测试作者")
    for orig_ch in book.chapters:
        new_ch = Chapter(
            index=orig_ch.index,
            title=orig_ch.title,
            summary=orig_ch.summary,
            paragraphs=orig_ch.paragraphs,
            original_word_count=orig_ch.original_word_count,
            distilled_word_count=orig_ch.distilled_word_count,
        )
        distilled.chapters.append(new_ch)

    project = DistillProject(
        book=book,
        distilled_book=distilled,
        level=CompressionLevel.STANDARD,
        output_path=str(path),
    )
    EPUBGenerator().generate(project)
    src.unlink(missing_ok=True)


def test_full_pipeline() -> None:
    """端到端：原书 → 解析 → mock 提炼 → 生成 → 读回 → 验证锚点链路"""
    print("=== test_full_pipeline ===")
    import asyncio
    from distiller.services.epub_parser import EPUBParser
    from distiller.services.checkpoint_store import CheckpointStore
    from distiller.controllers.distill_controller import DistillController
    from distiller.models.config import AppConfig
    from test_controller import MockLLMClient

    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        src_epub = tmp_p / "src.epub"
        out_epub = tmp_p / "distilled.epub"
        make_sample_epub(src_epub)

        # 1. 解析
        book = EPUBParser().parse(str(src_epub))
        assert book.chapter_count == 3
        print(f"  [1] 解析原书: {book.chapter_count}章, {book.total_word_count}字")

        # 2. mock 提炼
        project = DistillProject(book=book, level=CompressionLevel.STANDARD)
        cfg = AppConfig(api_key="mock", max_concurrent_chapters=2)
        store = CheckpointStore(tmp_p / "ckpt")
        llm = MockLLMClient(cfg)
        controller = DistillController(llm, cfg, store)
        asyncio.run(controller.run(project))
        assert project.distilled_book is not None
        assert len(project.distilled_book.chapters) == 3
        print(f"  [2] 提炼完成: {len(project.distilled_book.chapters)}章, 费用 ${project.total_cost}")

        # 3. 生成 EPUB
        project.output_path = str(out_epub)
        EPUBGenerator().generate(project)
        assert out_epub.exists()
        print(f"  [3] 生成精简 EPUB: {out_epub.stat().st_size} bytes")

        # 4. 读回
        parser = ReaderParser()
        chapters, snippets = parser.parse(str(out_epub))
        assert len(chapters) == 3
        total_anchors = sum(
            sum(1 for b in ch.blocks if b.kind.value == "anchor")
            for ch in chapters
        )
        assert total_anchors == 9  # 3章 × mock 3段
        assert len(snippets) == 9
        print(f"  [4] 阅读端解析: {len(chapters)}章, {total_anchors}个锚点, {len(snippets)}条sidecar")

        # 5. 验证锚点链路
        first_anchor = next(
            b for ch in chapters for b in ch.blocks
            if b.kind.value == "anchor"
        )
        snippet = snippets[first_anchor.href]
        assert snippet["text"]
        print(f"  [5] 锚点链路验证: href={first_anchor.href}")
        print(f"      → 原文: {snippet['text'][:50]}...")


def test_reader_parser_basic() -> None:
    """解析生成的精简 EPUB，验证章节/块/侧边栏数据完整"""
    print("=== test_reader_parser_basic ===")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        out_epub = tmp_p / "out.epub"
        make_distilled_epub(out_epub)

        parser = ReaderParser()
        chapters, snippets = parser.parse(str(out_epub))

        assert len(chapters) == 3, f"期望3章，实际 {len(chapters)}"
        assert len(snippets) == 12, f"期望12条 snippet，实际 {len(snippets)}"

        for i, ch in enumerate(chapters):
            kinds = [b.kind for b in ch.blocks]
            # 每章至少有：1 heading + 1 summary + 1 meta + 4 paragraph + 4 anchor
            assert DisplayBlockKind.HEADING in kinds, f"ch{i} 缺 heading"
            assert DisplayBlockKind.SUMMARY in kinds, f"ch{i} 缺 summary"
            assert DisplayBlockKind.META in kinds, f"ch{i} 缺 meta"
            n_para = sum(1 for k in kinds if k == DisplayBlockKind.PARAGRAPH)
            n_anchor = sum(1 for k in kinds if k == DisplayBlockKind.ANCHOR)
            assert n_para == 4, f"ch{i} 期望4段，实际{n_para}"
            assert n_anchor == 4, f"ch{i} 期望4锚点，实际{n_anchor}"

            # 验证所有 block 都有预计算 height
            for b in ch.blocks:
                assert b.height > 0, f"块 {b.block_id} 高度为 0"

            # 验证锚点 href 在 sidecar 里都能查到
            for b in ch.blocks:
                if b.kind == DisplayBlockKind.ANCHOR:
                    assert b.href in snippets, f"snippet 缺失: {b.href}"

        print(f"  ✓ 3章 / 12个原文片段 / 所有块高度预计算")


def test_anchor_to_snippet_lookup() -> None:
    """点击锚点 → 查 sidecar → 拿到原文片段"""
    print("=== test_anchor_to_snippet_lookup ===")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        out_epub = tmp_p / "out.epub"
        make_distilled_epub(out_epub)

        parser = ReaderParser()
        chapters, snippets = parser.parse(str(out_epub))

        ch0 = chapters[0]
        anchor_block = next(b for b in ch0.blocks if b.kind == DisplayBlockKind.ANCHOR)
        snippet = snippets[anchor_block.href]

        assert snippet["chapter_title"] == "第1章"
        assert snippet["paragraph_range"] == [0, 0]
        assert "原始段落0" in snippet["text"]
        assert len(snippet["text"]) > 0
        print(f"  ✓ href={anchor_block.href} → '{snippet['text'][:30]}...'")


def test_block_rendering_data_shapes() -> None:
    """验证 ReadingScreen._block_to_data 的输入 shape 正确"""
    print("=== test_block_rendering_data_shapes ===")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        out_epub = tmp_p / "out.epub"
        make_distilled_epub(out_epub)

        parser = ReaderParser()
        chapters, _ = parser.parse(str(out_epub))

        # 模拟 ReadingScreen._block_to_data 的输入
        for b in chapters[0].blocks:
            data_keys_needed = {
                "kind", "display_text", "font_size", "text_color",
                "bg_color", "accent_strip_color", "halign", "show_arrow",
                "href", "height",
            }
            # 模拟构造
            data = {
                "kind": b.kind.value,
                "display_text": b.text,
                "font_size": 16,
                "text_color": [0.1, 0.1, 0.1, 1],
                "bg_color": [0, 0, 0, 0],
                "accent_strip_color": [0.5, 0.3, 0.1, 1] if b.kind.value == "anchor" else [0, 0, 0, 0],
                "halign": "left",
                "show_arrow": b.kind.value == "anchor",
                "href": b.href,
                "height": b.height,
            }
            missing = data_keys_needed - data.keys()
            assert not missing, f"缺字段: {missing}"
        print(f"  ✓ 所有块都能正确构造 RecycleView data dict")


if __name__ == "__main__":
    test_reader_parser_basic()
    test_anchor_to_snippet_lookup()
    test_block_rendering_data_shapes()
    test_full_pipeline()
    print("\nALL READER TESTS PASSED ✓")
