"""蒸馏 tab：路径输入 + 加载 + 提炼（之前主页的中间内容）"""

import os
import sys
import threading
from pathlib import Path

from kivy.uix.screenmanager import Screen
from kivy.uix.button import Button
from kivy.properties import StringProperty, ListProperty, NumericProperty, BooleanProperty
from kivy.lang import Builder
from kivy.clock import mainthread
from kivy.metrics import dp, sp

from distiller.models.book import CompressionLevel


Builder.load_file(os.path.join(os.path.dirname(__file__), "distill_tab.kv"))


class DistillTab(Screen):
    """蒸馏 tab"""

    status_text = StringProperty("点「加载文件」选 EPUB")
    path_input = StringProperty("")
    book_title = StringProperty("")
    book_info = StringProperty("")
    cost_estimate = StringProperty("")
    chapter_data = ListProperty([])
    progress_text = StringProperty("0 / 0")
    progress_value = NumericProperty(0)
    progress_max = NumericProperty(1)
    is_loaded = BooleanProperty(False)
    is_processing = BooleanProperty(False)
    # 压缩档位（UI 选项）
    selected_level = StringProperty("standard")
    level_options = ListProperty([
        ("brief", "精简 (~1/10)"),
        ("standard", "标准 (~1/5)"),
        ("deep", "深度 (~1/3)"),
    ])

    def __init__(self, manager=None, **kwargs):
        super().__init__(**kwargs)
        self._manager = manager
        self.project = None
        self._controller = None

    # ——— 加载 ———

    def load_path(self):
        """点「加载文件」→ 弹文件选择对话框 → 选完自动填路径并解析"""
        self._open_picker_and_load()

    def set_level(self, level: str):
        """设置压缩档位"""
        self.selected_level = level
        # 如果书已加载，更新费用预估
        if self.project is not None:
            self.project.level = CompressionLevel(level)
            self._update_cost_estimate()

    def _open_picker_and_load(self):
        """用 subprocess 跑独立 tkinter 进程（窗口永远在最前面）"""
        import subprocess
        import json
        from kivy.clock import Clock
        from distiller.utils.logger import get_logger
        log = get_logger("distill_tab")

        # 智能起始目录
        candidates = [
            Path("F:/mywork/epub"),
            Path("F:/"),
            Path.cwd() / "samples",
            Path.cwd(),
            Path.home(),
        ]
        start = str(Path.home())
        for c in candidates:
            if c.exists() and c.is_dir():
                start = str(c)
                break

        self.status_text = "[夹] 正在打开文件选择…"

        def _run():
            try:
                r = subprocess.run(
                    [sys.executable, "_native_picker.py", "file", start],
                    capture_output=True, text=True, timeout=120,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if r.returncode != 0:
                    self.status_text = "[X] 选择失败"
                    log.error("subprocess 失败: %s", r.stderr[:200])
                    return
                # 取最后一行 JSON
                lines = [ln for ln in r.stdout.strip().splitlines() if ln.strip()]
                if not lines:
                    self.status_text = "[X] 选择失败（无输出）"
                    return
                data = json.loads(lines[-1])
                if not data.get("ok"):
                    self.status_text = "[X] 选择失败"
                    return
                path = data.get("path", "")
                if not path:
                    self.status_text = "（未选择）"
                    return
                # 自动填路径并加载
                Clock.schedule_once(lambda dt: self._on_picked(path), 0)
            except subprocess.TimeoutExpired:
                self.status_text = "[X] 选择超时"
            except Exception as e:
                log.error("subprocess 异常: %s", e)
                self.status_text = f"[X] 异常: {e}"

        threading.Thread(target=_run, daemon=True).start()

    def _on_picked(self, path: str):
        """对话框返回后的回调：填路径 + 解析"""
        self.path_input = path
        self.status_text = f"OK 已选择: {Path(path).name}，正在解析..."
        self._on_file_picked(path)

    def load_sample_book(self):
        candidates = [
            Path("F:/mywork/epub/我在大清官场30年 (黄云凯) (Z-Library).epub"),
            Path.cwd() / "samples" / "thinking_fast_slow_sample.epub",
        ]
        for c in candidates:
            if c.is_file():
                self.path_input = str(c)
                self._on_file_picked(str(c))
                return
        self.status_text = "[X] 没找到示例书"

    def _on_file_picked(self, path: str):
        self.status_text = f"已选择: {Path(path).name}，正在解析..."
        from distiller.services.epub_parser import EPUBParser
        from distiller.models.project import DistillProject

        try:
            book = EPUBParser().parse(path)
        except Exception as e:
            self.status_text = f"[X] 解析失败: {e}"
            return

        self.project = DistillProject(book=book)
        if self._manager is not None:
            self._manager.project = self.project
        self._update_after_load()
        self.status_text = f"OK 已加载：{book.title}"

    def _update_after_load(self):
        book = self.project.book
        self.book_title = book.title
        self.book_info = f"{book.author} · {book.chapter_count}章 · {book.total_word_count}字"
        self._update_cost_estimate()
        self.chapter_data = [
            {"text": f"第{ch.index+1}章  {ch.title}  ({ch.original_word_count}字)"}
            for ch in book.chapters
        ]
        self.progress_max = len(self.chapter_data)
        self.is_loaded = True

    def _update_cost_estimate(self):
        """根据当前档位更新费用预估"""
        if not self.project:
            return
        from distiller.models.config import AppConfig
        from distiller.services.cost_calculator import CostCalculator
        cfg = AppConfig.load()
        book = self.project.book
        level = self.project.level
        input_chars = book.total_word_count
        output_chars = int(input_chars * level.ratio)
        cost = CostCalculator.estimate_by_chars(cfg.model, input_chars, output_chars)
        self.cost_estimate = (
            f"输入约 {input_chars:,} 字 → 输出约 {output_chars:,} 字\n"
            f"预计费用：{CostCalculator.format_cost(cost)}"
        )

    # ——— 提炼 ———

    def on_start_click(self):
        if not self.project:
            self.status_text = "[!] 请先加载 EPUB"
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

        self.is_processing = True
        self.status_text = ">> 启动提炼..."
        llm = LLMClient(cfg)
        store = CheckpointStore(cfg.effective_cache_dir)
        self._controller = DistillController(llm, cfg, store)

        run_async(
            self._controller.run(self.project, on_progress=self._on_progress),
            on_done=self._on_done,
            on_error=self._on_error,
        )

    @mainthread
    def _on_progress(self, processed, total):
        self.progress_value = processed
        self.progress_text = f"{processed} / {total}"
        self.status_text = (
            f"! 已处理 {processed}/{total} 章  累计 ${self.project.total_cost:.4f}"
        )

    @mainthread
    def _on_done(self, project):
        self.status_text = f"OK 提炼完成！共 ${project.total_cost:.4f}"
        self.is_processing = False
        self._generate_and_read()

    def _generate_and_read(self):
        from distiller.services.epub_generator import EPUBGenerator
        from distiller.utils.file_utils import safe_filename, ensure_dir

        out_dir = ensure_dir(Path.cwd() / "output")
        out_path = out_dir / f"{safe_filename(self.project.book.title)}_distilled.epub"
        self.project.output_path = str(out_path)
        try:
            EPUBGenerator().generate(self.project)
        except Exception as e:
            self.status_text = f"[X] 生成失败: {e}"
            return
        self.status_text = f"OK 已生成：{out_path.name}，跳转阅读页…"
        from kivy.app import App
        app = App.get_running_app()
        if app:
            app.goto_reading(str(out_path))

    @mainthread
    def _on_error(self, exc):
        self.status_text = f"[X] 失败: {exc}"
        self.is_processing = False


# ============ 档位选择按钮（带选中高亮）============
Builder.load_string("""
<LevelButton>:
    background_normal: ""
    background_down: ""
    background_color: 0, 0, 0, 0
    color: 1, 1, 1, 1
    font_size: sp(12)
    bold: root.is_selected
    canvas.before:
        Color:
            rgba: ([0.29, 0.43, 0.65, 1] if root.is_selected else [0.85, 0.85, 0.85, 1])
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(6)]
""")


class LevelButton(Button):
    """档位按钮：选中/未选中不同背景色"""
    is_selected = BooleanProperty(False)
    level_value = StringProperty("")
