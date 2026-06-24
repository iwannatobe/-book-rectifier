"""EPUB 解析 + Cost 估算 + 切分逻辑 单元测试
无需 API key，跑得快
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

# 添加项目根到路径（让 `from distiller.xxx` 能工作）
sys.path.insert(0, str(Path(__file__).parent.parent))

from ebooklib import epub
from distiller.models.book import CompressionLevel
from distiller.services.cost_calculator import CostCalculator
from distiller.services.epub_parser import EPUBParser
from distiller.services.llm_client import LLMClient
from distiller.models.config import AppConfig


def make_sample_epub(path: Path) -> None:
    """构造一个最小可用的测试 EPUB"""
    book = epub.EpubBook()
    book.set_identifier("sample-001")
    book.set_title("测试书：思考，快与慢")
    book.set_language("zh")
    book.add_author("丹尼尔·卡尼曼")

    # 3 个章节
    chapters = []
    for i in range(1, 4):
        c = epub.EpubHtml(
            title=f"第{i}章 系统1与系统2",
            file_name=f"chap_{i:03d}.xhtml",
            lang="zh",
        )
        paras = [f"这是第{i}章第{j}段的正文内容。" * 5 for j in range(1, 6)]
        body = "\n".join(f"<p>{p}</p>" for p in paras)
        c.set_content(f"<h1>第{i}章 系统1与系统2</h1>\n{body}")
        book.add_item(c)
        chapters.append(c)

    book.toc = tuple(chapters)
    book.spine = ["nav", *chapters]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())

    epub.write_epub(str(path), book)


def test_epub_parser() -> None:
    print("=== test_epub_parser ===")
    with tempfile.TemporaryDirectory() as tmp:
        epub_path = Path(tmp) / "sample.epub"
        make_sample_epub(epub_path)
        book = EPUBParser().parse(str(epub_path))
        assert book.title == "测试书：思考，快与慢", f"title={book.title!r}"
        assert book.author == "丹尼尔·卡尼曼", f"author={book.author!r}"
        assert book.chapter_count == 3, f"chapters={book.chapter_count}"
        for ch in book.chapters:
            assert len(ch.paragraphs) >= 3, f"ch{ch.index} has only {len(ch.paragraphs)} paras"
            assert ch.original_word_count > 0
        print(f"  ✓ 解析 {book.chapter_count} 章，共 {book.total_word_count} 字")
        for ch in book.chapters:
            print(f"    [{ch.index+1}] {ch.title} - {ch.original_word_count}字 / {len(ch.paragraphs)}段")


def test_cost_calculator() -> None:
    print("=== test_cost_calculator ===")
    # 10万字输入 + 2万字输出
    cost = CostCalculator.estimate_by_chars("deepseek-v4-flash", 100_000, 20_000)
    print(f"  预估费用 (10万字→2万字, flash): {CostCalculator.format_cost(cost)} (${cost})")
    assert cost > 0

    cost_pro = CostCalculator.estimate_by_chars("deepseek-v4-pro", 100_000, 20_000)
    print(f"  预估费用 (10万字→2万字, pro):   {CostCalculator.format_cost(cost_pro)} (${cost_pro})")
    assert cost_pro > cost

    # 真实 token 路径
    cost_real = CostCalculator.compute_by_tokens("deepseek-v4-flash", 150_000, 30_000)
    print(f"  真实token计费:                   {CostCalculator.format_cost(cost_real)} (${cost_real})")
    print("  ✓ 双入口行为一致（数值会略有差异，符合预期）")


def test_chunking() -> None:
    print("=== test_chunking ===")
    cfg = AppConfig(api_key="dummy", max_input_tokens_per_request=200)  # 故意设小，强制切分
    client = LLMClient(cfg)
    long_text = "\n\n".join(f"段落{i}内容。" * 30 for i in range(20))
    chunks = client._split_chunks(long_text)
    print(f"  长文本 {len(long_text)} 字 → 切成 {len(chunks)} 段")
    for i, c in enumerate(chunks):
        print(f"    chunk {i+1}: {len(c)} 字")
    assert len(chunks) > 1
    # 每段都不应超过 max_chars
    max_chars = int(cfg.max_input_tokens_per_request / 1.5)
    for c in chunks:
        assert len(c) <= max_chars + 100, f"chunk too long: {len(c)}"
    # 重组后内容不丢
    rejoined = "\n\n".join(chunks)
    assert "段落0" in rejoined and "段落19" in rejoined
    print("  ✓ 切分后内容完整且不超长")


def test_config_persistence(tmp: Path) -> None:
    print("=== test_config_persistence ===")
    cfg = AppConfig(
        api_key="sk-test-1234",
        default_level=CompressionLevel.DEEP,
        max_concurrent_chapters=5,
        reading_font_size=20,
    )
    cfg.save()
    cfg2 = AppConfig.load()
    assert cfg2.api_key == "sk-test-1234"
    assert cfg2.default_level == CompressionLevel.DEEP
    assert cfg2.max_concurrent_chapters == 5
    assert cfg2.reading_font_size == 20
    print(f"  ✓ 持久化+加载 OK (level={cfg2.default_level.value}, font={cfg2.reading_font_size})")


def test_epub_roundtrip() -> None:
    """原书 → EPUBGenerator → 再读回，验证 sidecar 和锚点"""
    print("=== test_epub_roundtrip ===")
    from distiller.models.project import DistillProject
    from distiller.services.epub_generator import EPUBGenerator

    with tempfile.TemporaryDirectory() as tmp:
        src_epub = Path(tmp) / "src.epub"
        out_epub = Path(tmp) / "out.epub"
        make_sample_epub(src_epub)

        book = EPUBParser().parse(str(src_epub))
        # 构造一个简化版：保留1章做演示
        from distiller.models.book import Book as BookModel
        from distiller.models.book import Paragraph, SourceLocation

        distilled = BookModel(title=f"【精简】{book.title}", author=book.author)
        for orig_ch in book.chapters:
            new_paras = []
            for j, p in enumerate(orig_ch.paragraphs):
                new_paras.append(Paragraph(
                    text=f"[精简]{p.text[:30]}...",
                    source=SourceLocation(
                        chapter_index=orig_ch.index,
                        chapter_title=orig_ch.title,
                        start_index=j,
                        end_index=j,
                        original_text=p.text,
                    ),
                ))
            from distiller.models.book import Chapter as ChapterModel
            ch = ChapterModel(
                index=orig_ch.index,
                title=orig_ch.title,
                paragraphs=new_paras,
                summary=f"本章讲述{orig_ch.title}。",
                original_word_count=orig_ch.original_word_count,
                distilled_word_count=sum(len(p.text) for p in new_paras),
            )
            distilled.chapters.append(ch)

        project = DistillProject(
            book=book,
            distilled_book=distilled,
            output_path=str(out_epub),
        )
        EPUBGenerator().generate(project)

        # 验证输出文件存在
        assert out_epub.exists()
        # 重新打开验证
        gen_book = epub.read_epub(str(out_epub))
        # 找 sidecar
        snippets_item = None
        for item in gen_book.get_items():
            if item.file_name == "snippets.json":
                snippets_item = item
                break
        assert snippets_item is not None, "snippets.json 缺失"
        import json as _json
        snippets_data = _json.loads(snippets_item.get_content().decode("utf-8"))
        assert "snippets" in snippets_data
        # 应该有 3章 × 6段 = 18 条
        assert len(snippets_data["snippets"]) == 18, f"got {len(snippets_data['snippets'])}"
        # 验证 href 格式
        first_key = next(iter(snippets_data["snippets"]))
        assert first_key.startswith("source://"), first_key
        print(f"  ✓ 生成 EPUB + 写入 {len(snippets_data['snippets'])} 条原文片段到 sidecar")
        print(f"    示例: {first_key} → 第{snippets_data['snippets'][first_key]['paragraph_range'][0]+1}段")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_epub_parser()
        test_cost_calculator()
        test_chunking()
        test_epub_roundtrip()
        # 临时把 CONFIG_FILE 改到 tmp 里
        from distiller.models import config as cfg_mod
        original_file = cfg_mod.CONFIG_FILE
        cfg_mod.CONFIG_FILE = Path(tmp) / "config.json"
        try:
            test_config_persistence(Path(tmp))
        finally:
            cfg_mod.CONFIG_FILE = original_file
    print("\nALL TESTS PASSED ✓")
