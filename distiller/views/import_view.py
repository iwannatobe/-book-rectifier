"""导入页：选择 EPUB 文件"""

import os
import sys
import threading
from pathlib import Path

from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty
from kivy.lang import Builder
from kivy.metrics import dp


Builder.load_file(os.path.join(os.path.dirname(__file__), "import.kv"))


class ImportScreen(Screen):
    """导入页"""

    status_text = StringProperty("输入 EPUB 路径，或点击「浏览」选文件")
    picked_path = StringProperty("")
    path_input = StringProperty("")

    def on_enter(self):
        self.status_text = "输入 EPUB 路径，或点击「浏览」选文件"
        self.picked_path = ""
        self.path_input = ""

    # ——— 三种导入方式 ———

    def open_file_picker(self):
        """用 tkinter.filedialog 选文件（Windows 桌面稳定）"""
        def _pick():
            try:
                import tkinter as tk
                from tkinter import filedialog
                # 创建并立即隐藏根窗口
                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                path = filedialog.askopenfilename(
                    title="选择 EPUB 文件",
                    filetypes=[("EPUB 文件", "*.epub"), ("所有文件", "*.*")],
                )
                root.destroy()
                if path:
                    from kivy.clock import Clock
                    Clock.schedule_once(lambda dt: self._on_file_picked(path), 0)
            except Exception as e:
                from kivy.clock import Clock
                Clock.schedule_once(lambda dt: self._on_error(f"文件选择失败: {e}"), 0)

        threading.Thread(target=_pick, daemon=True).start()

    def open_dir_picker(self):
        """用 tkinter 选文件夹，自动找所有 .epub"""
        def _pick():
            try:
                import tkinter as tk
                from tkinter import filedialog
                root = tk.Tk()
                root.withdraw()
                root.attributes("-topmost", True)
                folder = filedialog.askdirectory(title="选择包含 EPUB 的文件夹")
                root.destroy()
                if folder:
                    from kivy.clock import Clock
                    Clock.schedule_once(lambda dt: self._on_dir_picked(folder), 0)
            except Exception as e:
                from kivy.clock import Clock
                Clock.schedule_once(lambda dt: self._on_error(f"文件夹选择失败: {e}"), 0)

        threading.Thread(target=_pick, daemon=True).start()

    def submit_path(self):
        """用户直接在输入框敲路径后点确定"""
        path = self.path_input.strip().strip('"').strip("'")
        if not path:
            self.status_text = "[!] 请先输入路径"
            return
        if not Path(path).exists():
            self.status_text = f"[X] 路径不存在: {path}"
            return
        self._on_file_picked(path)

    # ——— 解析并跳转 ———

    def _on_dir_picked(self, folder: str):
        """从文件夹中选第一本 EPUB（多本暂不支持）"""
        epubs = sorted(Path(folder).glob("*.epub"))
        if not epubs:
            self.status_text = f"[X] 文件夹中没有 .epub: {folder}"
            return
        self.status_text = f"找到 {len(epubs)} 本 EPUB，自动选第一本"
        self._on_file_picked(str(epubs[0]))

    def _on_file_picked(self, path: str):
        """文件已选，解析并跳转到处理页"""
        self.picked_path = path
        self.status_text = f"已选择: {Path(path).name}，正在解析..."

        from distiller.services.epub_parser import EPUBParser
        from distiller.models.project import DistillProject

        try:
            book = EPUBParser().parse(path)
        except Exception as e:
            self.status_text = f"解析失败: {e}"
            return

        project = DistillProject(book=book)
        self.manager.project = project
        self.status_text = (
            f"OK 解析成功：{book.title}\n"
            f"作者：{book.author} · {book.chapter_count}章 · {book.total_word_count}字"
        )
        self.manager.current = "processing"

    def _on_error(self, msg: str):
        self.status_text = msg

    def goto_home(self):
        self.manager.current = "home"
