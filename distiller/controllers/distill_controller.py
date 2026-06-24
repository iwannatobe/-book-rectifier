"""AI 提炼流程调度
特性：
- 并发处理（受配置 max_concurrent_chapters 限流）
- 自动重试（由 LLMClient 处理）
- 断点续跑（每章完成即写盘）
- 可中途取消
"""

from __future__ import annotations

import asyncio
from typing import Callable, Optional

from distiller.models.book import Book, Chapter, CompressionLevel, Paragraph, SourceLocation
from distiller.models.config import AppConfig
from distiller.models.project import DistillProject
from distiller.services.checkpoint_store import CheckpointStore
from distiller.services.cost_calculator import CostCalculator
from distiller.services.llm_client import LLMClient
from distiller.utils.logger import get_logger


logger = get_logger("distill_controller")


class DistillController:
    """AI 提炼流程调度器"""

    def __init__(
        self,
        llm_client: LLMClient,
        config: AppConfig,
        checkpoint_store: CheckpointStore,
    ):
        self.llm = llm_client
        self.config = config
        self.checkpoint = checkpoint_store
        self._cancel_event = asyncio.Event()

    def cancel(self) -> None:
        """外部调用，请求取消当前任务"""
        self._cancel_event.set()

    # ——— 公开入口 ———

    async def run(
        self,
        project: DistillProject,
        on_progress: Optional[Callable] = None,
        on_chapter_done: Optional[Callable] = None,
    ) -> DistillProject:
        """执行完整提炼流程

        启动前自动加载断点，已完成的章节会跳过。
        """
        self._cancel_event.clear()
        project.status = "processing"
        project.config = self.config

        completed = await self.checkpoint.load_completed(project.id)
        if completed and project.distilled_book is None:
            project.distilled_book = self._restore_distilled_book(project, completed)

        chapters = project.book.chapters
        total = len(chapters)
        pending = [i for i in range(total) if i not in completed]
        logger.info("提炼启动: 总%d章，待处理%d章", total, len(pending))

        sem = asyncio.Semaphore(self.config.max_concurrent_chapters)
        done_counter = 0  # asyncio 单线程，安全递增

        async def process_one(idx: int) -> None:
            nonlocal done_counter
            if self._cancel_event.is_set():
                return
            async with sem:
                if self._cancel_event.is_set():
                    return
                chapter = chapters[idx]
                try:
                    result = await self._distill_chapter(
                        chapter, project.level, idx, total
                    )
                    distilled_chapter = self._build_distilled_chapter(
                        chapter, result, idx
                    )

                    # 内存中的 distilled_book（供 EPUBGenerator 使用）
                    if project.distilled_book is None:
                        project.distilled_book = Book(
                            title=f"【{project.level.value}】{project.book.title}",
                            author=project.book.author,
                        )
                    project.distilled_book.chapters.append(distilled_chapter)

                    # 写盘（断点）
                    await self.checkpoint.save_chapter(
                        project.id, idx, distilled_chapter, result
                    )

                    cost = CostCalculator.compute_by_tokens(
                        self.config.model,
                        result["input_tokens"],
                        result["output_tokens"],
                    )
                    project.total_cost += cost
                    done_counter += 1
                    project.processed_chapters = done_counter

                    if on_chapter_done:
                        on_chapter_done(idx, result)
                    if on_progress:
                        on_progress(project.processed_chapters, total)

                except Exception as e:
                    logger.error("第%d章失败: %s", idx + 1, e)
                    project.status = "failed"
                    raise

        tasks = [asyncio.create_task(process_one(i)) for i in pending]
        try:
            await asyncio.gather(*tasks)
        except Exception:
            for t in tasks:
                t.cancel()
            raise

        if self._cancel_event.is_set():
            project.status = "cancelled"
            raise asyncio.CancelledError()

        # 并发完成后，按章节原始顺序排序
        # （并发时章节完成的顺序是 1→3→2→5，存储顺序会乱）
        if project.distilled_book is not None:
            project.distilled_book.chapters.sort(key=lambda c: c.index)

        project.status = "completed"
        await self.checkpoint.clear(project.id)
        return project

    # ——— 内部 ———

    async def _distill_chapter(
        self, chapter: Chapter, level: CompressionLevel, index: int, total: int
    ) -> dict:
        content = "\n\n".join(p.text for p in chapter.paragraphs)
        return await self.llm.distill_chapter(
            chapter_title=chapter.title,
            chapter_content=content,
            level=level.value,
            chapter_index=index,
            total_chapters=total,
        )

    def _build_distilled_chapter(
        self, original: Chapter, result: dict, index: int
    ) -> Chapter:
        """构建精简版章节，原文坐标改为范围记录"""
        raw_paragraphs = [
            p.strip() for p in result["content"].split("\n\n") if p.strip()
        ]
        n_orig = max(len(original.paragraphs), 1)
        n_new = max(len(raw_paragraphs), 1)

        paragraphs: list[Paragraph] = []
        for j, text in enumerate(raw_paragraphs):
            start = int(j / n_new * n_orig)
            end = int((j + 1) / n_new * n_orig) - 1
            end = min(max(end, start), n_orig - 1)

            original_slice = "\n\n".join(
                original.paragraphs[k].text
                for k in range(start, end + 1)
                if k < len(original.paragraphs)
            )

            source = SourceLocation(
                chapter_index=index,
                chapter_title=original.title,
                start_index=start,
                end_index=end,
                original_text=original_slice,
            )
            paragraphs.append(Paragraph(text=text, source=source))

        return Chapter(
            index=index,
            title=original.title,
            paragraphs=paragraphs,
            summary=result["summary"],
            original_word_count=original.original_word_count,
            distilled_word_count=len(result["content"]),
        )

    @staticmethod
    def _restore_distilled_book(
        project: DistillProject, completed: dict[int, Chapter]
    ) -> Book:
        """从断点恢复精简版 Book"""
        book = Book(
            title=f"【{project.level.value}】{project.book.title}",
            author=project.book.author,
        )
        for i in sorted(completed.keys()):
            book.chapters.append(completed[i])
        return book
