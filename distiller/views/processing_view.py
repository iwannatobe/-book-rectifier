"""处理页：章节列表 + 启动提炼"""

import os
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, ListProperty, NumericProperty
from kivy.lang import Builder
from kivy.clock import mainthread


Builder.load_file(os.path.join(os.path.dirname(__file__), "processing.kv"))


class ProcessingScreen(Screen):
    """处理页"""

    book_title = StringProperty("")
    book_info = StringProperty("")
    cost_estimate = StringProperty("")
    chapter_data = ListProperty([])
    status_text = StringProperty("")
    progress_text = StringProperty("0 / 0")
    progress_value = NumericProperty(0)
    progress_max = NumericProperty(1)
    is_processing = False

    def on_enter(self):
        project = getattr(self.manager, "project", None)
        if project is None:
            self.status_text = "未导入书籍"
            return
        self.project = project
        self._update_ui()

    def _update_ui(self):
        book = self.project.book
        self.book_title = book.title
        self.book_info = f"{book.author} · {book.chapter_count}章 · {book.total_word_count}字"
        self._update_cost()
        self._update_chapters()

    def _update_cost(self):
        from distiller.models.config import AppConfig
        from distiller.services.cost_calculator import CostCalculator
        from distiller.models.book import CompressionLevel

        cfg = AppConfig.load()
        level = self.project.level
        input_chars = self.project.book.total_word_count
        output_chars = int(input_chars * level.ratio)
        cost = CostCalculator.estimate_by_chars(
            cfg.model, input_chars, output_chars
        )
        self.cost_estimate = (
            f"输入约 {input_chars:,} 字 → 输出约 {output_chars:,} 字\n"
            f"预计费用：{CostCalculator.format_cost(cost)}"
        )

    def _update_chapters(self):
        self.chapter_data = [
            {
                "text": (
                    f"第{ch.index + 1}章  {ch.title}  "
                    f"({ch.original_word_count}字 / {len(ch.paragraphs)}段)"
                )
            }
            for ch in self.project.book.chapters
        ]
        self.progress_max = len(self.chapter_data)

    def on_start_click(self):
        """启动提炼"""
        from distiller.models.config import AppConfig
        from distiller.services.llm_client import LLMClient
        from distiller.services.checkpoint_store import CheckpointStore
        from distiller.controllers.distill_controller import DistillController
        from distiller.controllers.kivy_async_bridge import run_async

        cfg = AppConfig.load()
        if not cfg.api_key:
            self.status_text = "[!] 请先到设置页配置 API Key"
            return

        self.is_processing = True
        self.status_text = "正在提炼..."

        llm = LLMClient(cfg)
        store = CheckpointStore(cfg.effective_cache_dir)
        self.controller = DistillController(llm, cfg, store)

        run_async(
            self.controller.run(
                self.project,
                on_progress=self._on_progress_kivy,
            ),
            on_done=self._on_done,
            on_error=self._on_error,
        )

    @mainthread
    def _on_progress_kivy(self, processed: int, total: int):
        self.progress_value = processed
        self.progress_text = f"{processed} / {total}"
        self.status_text = f"已处理 {processed}/{total} 章，累计费用 ${self.project.total_cost:.4f}"

    @mainthread
    def _on_done(self, project):
        self.status_text = f"OK 提炼完成！总费用 ${project.total_cost:.4f}"
        self.is_processing = False
        # 生成 EPUB + 跳转到阅读页
        self._generate_and_read()

    def _generate_and_read(self):
        from distiller.services.epub_generator import EPUBGenerator
        from distiller.utils.file_utils import safe_filename, ensure_dir
        from pathlib import Path

        # 输出路径：<项目根>/output/<书名>_distilled.epub
        out_dir = ensure_dir(Path.cwd() / "output")
        out_path = out_dir / f"{safe_filename(self.project.book.title)}_distilled.epub"
        self.project.output_path = str(out_path)

        try:
            EPUBGenerator().generate(self.project)
        except Exception as e:
            self.status_text = f"生成失败: {e}"
            return

        self.status_text = f"OK 已生成：{out_path.name}"
        # 跳转到阅读页
        from kivy.app import App
        app = App.get_running_app()
        if app:
            app.goto_reading(str(out_path))

    @mainthread
    def _on_error(self, exc):
        self.status_text = f"✗ 失败: {exc}"
        self.is_processing = False

    def goto_home(self):
        if self.is_processing:
            return
        self.manager.current = "home"
