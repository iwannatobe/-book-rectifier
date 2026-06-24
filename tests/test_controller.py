"""DistillController 端到端测试（用 Mock LLM Client 替代真实 API）"""
from __future__ import annotations

import asyncio
import sys
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from distiller.models.book import Book, Chapter, CompressionLevel, Paragraph
from distiller.models.config import AppConfig
from distiller.models.project import DistillProject
from distiller.services.checkpoint_store import CheckpointStore
from distiller.services.epub_parser import EPUBParser
from distiller.controllers.distill_controller import DistillController
from tests.test_core import make_sample_epub


class MockLLMClient:
    """模拟 LLM 客户端：返回固定格式的提炼结果"""

    def __init__(self, config: AppConfig):
        self.config = config
        self.call_count = 0
        self.chapters_called: list[int] = []

    async def distill_chapter(
        self, chapter_title, chapter_content, level, chapter_index, total_chapters
    ) -> dict[str, Any]:
        self.call_count += 1
        self.chapters_called.append(chapter_index)
        # 模拟网络延迟
        await asyncio.sleep(0.01)
        return {
            "summary": f"本章({chapter_title})的精简总结。",
            "content": "精简段1。\n\n精简段2。\n\n精简段3。",
            "input_tokens": 100,
            "output_tokens": 50,
        }

    async def close(self):
        pass


def test_distill_controller_serial() -> None:
    """完整流程：解析 → 提炼 → 检查输出"""
    print("=== test_distill_controller_serial ===")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        src_epub = tmp_path / "src.epub"
        make_sample_epub(src_epub)

        book = EPUBParser().parse(str(src_epub))
        project = DistillProject(book=book, level=CompressionLevel.STANDARD)

        cfg = AppConfig(api_key="mock-key", max_concurrent_chapters=2)
        store = CheckpointStore(tmp_path / "checkpoints")
        llm = MockLLMClient(cfg)
        controller = DistillController(llm, cfg, store)

        # 同步跑 async
        progress_log: list[tuple[int, int]] = []
        result = asyncio.run(controller.run(
            project,
            on_progress=lambda p, t: progress_log.append((p, t)),
        ))

        assert result.status == "completed", f"status={result.status}"
        assert llm.call_count == 3, f"期望调用3次，实际 {llm.call_count}"
        assert result.distilled_book is not None
        assert len(result.distilled_book.chapters) == 3
        for ch in result.distilled_book.chapters:
            assert ch.summary
            assert len(ch.paragraphs) == 3  # mock 返回3段
            for p in ch.paragraphs:
                assert p.source is not None
                assert p.source.original_text  # sidecar 文本
        # token 太小可能 round 成 0，只验 ≥0
        assert result.total_cost >= 0
        assert result.processed_chapters == 3
        assert progress_log == [(1, 3), (2, 3), (3, 3)], f"progress={progress_log}"
        print(f"  ✓ 3章全部完成，费用 ${result.total_cost:.4f}，调用 {llm.call_count} 次")


def test_distill_resume_from_checkpoint() -> None:
    """断点续跑：已完成1章后重启，应跳过该章"""
    print("=== test_distill_resume_from_checkpoint ===")
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        src_epub = tmp_path / "src.epub"
        make_sample_epub(src_epub)

        book = EPUBParser().parse(str(src_epub))
        project = DistillProject(book=book, level=CompressionLevel.STANDARD)

        cfg = AppConfig(api_key="mock-key", max_concurrent_chapters=1)
        store = CheckpointStore(tmp_path / "checkpoints")
        llm = MockLLMClient(cfg)
        controller = DistillController(llm, cfg, store)

        # 第一次：跑完所有
        asyncio.run(controller.run(project))

        # 第二次启动：应该跳过全部（断点已清空，因为 run 结束会 clear）
        # 重新构造一个"已完成1章"的断点
        completed_ch = project.distilled_book.chapters[0]
        asyncio.run(store.save_chapter(
            project.id, 0, completed_ch,
            {"input_tokens": 100, "output_tokens": 50}
        ))

        # 新 controller，只调用剩下2章
        llm2 = MockLLMClient(cfg)
        controller2 = DistillController(llm2, cfg, store)
        project2 = DistillProject(book=book, level=CompressionLevel.STANDARD)
        project2.id = project.id  # 用同一个 ID 复用断点
        asyncio.run(controller2.run(project2))

        assert llm2.call_count == 2, f"应跳过1章只调2次，实际 {llm2.call_count}"
        assert llm2.chapters_called == [1, 2], f"调用顺序 {llm2.chapters_called}"
        assert len(project2.distilled_book.chapters) == 3
        # 第0章应是从断点恢复的，第1、2章是新提炼
        assert project2.distilled_book.chapters[0].title == completed_ch.title
        print(f"  ✓ 断点续跑：跳过1章，只调 {llm2.call_count} 次")


if __name__ == "__main__":
    test_distill_controller_serial()
    test_distill_resume_from_checkpoint()
    print("\nALL CONTROLLER TESTS PASSED ✓")
