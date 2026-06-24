"""蒸馏面板：导入 EPUB + 选择档位 + 启动提炼

合并了原来的 import_view 和 processing_view，作为主页的"蒸馏"tab。
"""

import os
import sys
import threading
from pathlib import Path

from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty, ListProperty, NumericProperty, BooleanProperty
from kivy.lang import Builder
from kivy.clock import mainthread
from kivy.metrics import dp


Builder.load_file(os.path.join(os.path.dirname(__file__), "distill_panel.kv"))


# 主题色
COLORS = {
    "bg":         [0.97, 0.96, 0.93, 1],
    "card":       [1, 1, 1, 1],
    "card_border": [0.91, 0.89, 0.84, 1],
    "primary":    [0.29, 0.43, 0.65, 1],   # 钢蓝
    "accent":     [0.78, 0.48, 0.31, 1],   # 赭石
    "success":    [0.40, 0.65, 0.40, 1],
    "danger":     [0.80, 0.40, 0.40, 1],
    "text":       [0.16, 0.16, 0.16, 1],
    "text_dim":   [0.45, 0.45, 0.45, 1],
    "text_faint": [0.65, 0.65, 0.65, 1],
}


class DistillPanel(Screen):
    """蒸馏面板：导入 → 配置 → 启动 → 进度"""

    status_text = StringProperty("输入 EPUB 路径，或点「浏览」选文件")
    picked_path = StringProperty("")
    path_input = StringProperty("")
    book_title = StringProperty("")
    book_info = StringProperty("")
    cost_estimate = StringProperty("")
    chapter_data = ListProperty([])
    progress_text = StringProperty("")
    progress_value = NumericProperty(0)
    progress_max = NumericProperty(1)
    is_processing = BooleanProperty(False)
    is_loaded = BooleanProperty(False)
    primary_color = ListProperty(COLORS["primary"])
    accent_color = ListProperty(COLORS["accent"])
    card_bg = ListProperty(COLORS["card"])
    text_color = ListProperty(COLORS["text"])
    text_dim = ListProperty(COLORS["text_dim"])
    text_faint = ListProperty(COLORS["text_faint"])

    def __init__(self, manager=None, **kwargs):
        super().__init__(**kwargs)
        self._manager = manager
        self._project = None
        self._controller = None

    # ——— 文件选择 ———

    def open_file_picker(self):
        """保留接口（不再使用，UI 已移除）"""
        pass

    def open_dir_picker(self):
        """保留接口（不再使用，UI 已移除）"""
        pass

    def load_sample_book(self):
        """一键加载示例书（你最常用的一本）"""
        from distiller.utils.logger import get_logger
        log = get_logger("distill_picker")
        # 智能查找示例书
        candidates = [
            Path("F:/mywork/epub/我在大清官场30年 (黄云凯) (Z-Library).epub"),
            Path("F:/mywork/epub"),
            Path.cwd() / "samples" / "thinking_fast_slow_sample.epub",
        ]
        target = None
        for c in candidates:
            if c.is_file():
                target = c
                break
        if target is None:
            self.status_text = "[X] 没找到示例书，先把 EPUB 放到 F:\\mywork\\epub\\"
            return
        log.info("加载示例书: %s", target)
        self._on_file_picked(str(target))

    def open_dir_picker(self):
        """用 Kivy 原生文件夹选择器"""
        from distiller.utils.logger import get_logger
        log = get_logger("distill_picker")
        log.info("open_dir_picker 被点击！")
        from distiller.views.widgets.file_chooser_popup import DirChooserPopup

        def _on_pick(path):
            log.info("文件夹被选择: %s", path)
            self._on_dir_picked(path)

        try:
            popup = DirChooserPopup(rootpath=str(Path.home()))
            popup._on_confirm = _on_pick
            popup.open()
            log.info("dir popup open() 返回")
        except Exception as e:
            log.error("文件夹选择器出错: %s", e)
            import traceback
            log.error(traceback.format_exc())

    def submit_path(self):
        path = self.path_input.strip().strip('"').strip("'")
        if not path:
            self.status_text = "[!] 请先输入路径"
            return
        if not Path(path).exists():
            self.status_text = f"[X] 路径不存在: {path}"
            return
        self._on_file_picked(path)

    # ——— 解析 & 加载 ———

    def _on_dir_picked(self, folder: str):
        epubs = sorted(Path(folder).glob("*.epub"))
        if not epubs:
            self.status_text = f"[X] 文件夹中没有 .epub: {folder}"
            return
        self.status_text = f"找到 {len(epubs)} 本 EPUB，自动选第一本"
        self._on_file_picked(str(epubs[0]))

    def _on_file_picked(self, path: str):
        self.picked_path = path
        self.status_text = f"已选择: {Path(path).name}，正在解析..."

        from distiller.services.epub_parser import EPUBParser
        from distiller.models.project import DistillProject

        try:
            book = EPUBParser().parse(path)
        except Exception as e:
            self.status_text = f"[X] 解析失败: {e}"
            return

        self._project = DistillProject(book=book)
        # 让 manager 也持有，方便其他面板（如 Library）能引用
        if self._manager is not None:
            self._manager.project = self._project
        self._update_after_load()
        self.status_text = f"OK 已加载"

    def _update_after_load(self):
        if not self._project:
            return
        book = self._project.book
        self.book_title = book.title
        self.book_info = f"{book.author} · {book.chapter_count}章 · {book.total_word_count}字"
        self._update_cost()
        self._update_chapters()
        self.is_loaded = 1

    def _update_cost(self):
        from distiller.models.config import AppConfig
        from distiller.services.cost_calculator import CostCalculator

        cfg = AppConfig.load()
        level = self._project.level
        input_chars = self._project.book.total_word_count
        output_chars = int(input_chars * level.ratio)
        cost = CostCalculator.estimate_by_chars(cfg.model, input_chars, output_chars)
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
            for ch in self._project.book.chapters
        ]
        self.progress_max = len(self.chapter_data)

    # ——— 启动提炼 ———

    def on_start_click(self):
        if not self._project:
            self.status_text = "[!] 请先导入 EPUB"
            return

        from distiller.models.config import AppConfig
        from distiller.services.llm_client import LLMClient
        from distiller.services.checkpoint_store import CheckpointStore
        from distiller.controllers.distill_controller import DistillController
        from distiller.controllers.kivy_async_bridge import run_async

        cfg = AppConfig.load()
        if not cfg.api_key:
            self.status_text = "[!] 请先到「设置」配置 API Key"
            return

        self.is_processing = 1
        self.status_text = ">> 启动提炼..."

        llm = LLMClient(cfg)
        store = CheckpointStore(cfg.effective_cache_dir)
        self._controller = DistillController(llm, cfg, store)

        run_async(
            self._controller.run(
                self._project,
                on_progress=self._on_progress_kivy,
            ),
            on_done=self._on_done,
            on_error=self._on_error_async,
        )

    @mainthread
    def _on_progress_kivy(self, processed, total):
        self.progress_value = processed
        self.progress_text = f"{processed} / {total}"
        self.status_text = (
            f"! 已处理 {processed}/{total} 章  "
            f"累计 ${self._project.total_cost:.4f}"
        )

    @mainthread
    def _on_done(self, project):
        self.status_text = f"OK 提炼完成！共 ${project.total_cost:.4f}"
        self.is_processing = 0
        self._generate_and_read()

    def _generate_and_read(self):
        from distiller.services.epub_generator import EPUBGenerator
        from distiller.utils.file_utils import safe_filename, ensure_dir

        out_dir = ensure_dir(Path.cwd() / "output")
        out_path = out_dir / f"{safe_filename(self._project.book.title)}_distilled.epub"
        self._project.output_path = str(out_path)

        try:
            EPUBGenerator().generate(self._project)
        except Exception as e:
            self.status_text = f"[X] 生成失败: {e}"
            return

        self.status_text = f"OK 已生成：{out_path.name}，跳转阅读页…"
        from kivy.app import App
        app = App.get_running_app()
        if app:
            app.goto_reading(str(out_path))

    @mainthread
    def _on_error_async(self, exc):
        self.status_text = f"[X] 失败: {exc}"
        self.is_processing = 0

    def _on_error(self, msg: str):
        self.status_text = msg

    # ——— 外部调用 ———

    def load_project(self, project):
        """从 library 跳过来时直接加载一个已生成的 project"""
        self._project = project
        self._update_after_load()
        self.status_text = f"[蒸] 已加载：{project.book.title}"
