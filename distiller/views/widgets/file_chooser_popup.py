"""Kivy 原生文件/文件夹选择器（Popup）

完全用 Python 构造，避免 Builder.load_string 时机问题
"""

import os
from pathlib import Path

from kivy.uix.popup import Popup
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.filechooser import FileChooserListView
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.properties import StringProperty
from kivy.metrics import dp, sp


class FileChooserPopup(Popup):
    """文件选择器（单选 .epub）"""

    def __init__(self, rootpath=None, on_confirm=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "选择 EPUB 文件"
        self.size_hint = (0.9, 0.85)
        self._on_confirm_cb = on_confirm
        self.selected_path = ""

        rp = rootpath or str(Path.home())

        layout = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        # 路径显示
        self._path_label = Label(
            text=rp,
            size_hint_y=None,
            height=dp(28),
            font_size=sp(11),
            color=(0.4, 0.4, 0.4, 1),
            halign="left",
            valign="middle",
        )
        self._path_label.bind(size=self._update_path_text)
        layout.add_widget(self._path_label)

        # 文件列表
        self._chooser = FileChooserListView(
            filters=["*.epub"],
            rootpath=rp,
            path=rp,
            dirselect=False,
        )
        self._chooser.bind(selection=self._on_selection)
        self._chooser.bind(path=self._on_path_change)
        layout.add_widget(self._chooser)

        # 按钮
        btn_bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        cancel_btn = Button(text="取消", font_size=sp(13))
        cancel_btn.bind(on_release=lambda *_: self.dismiss())
        self._confirm_btn = Button(
            text="选择",
            font_size=sp(13),
            background_normal="",
            background_color=(0.29, 0.43, 0.65, 1),
            color=(1, 1, 1, 1),
            disabled=True,
        )
        self._confirm_btn.bind(on_release=self._do_confirm)
        btn_bar.add_widget(cancel_btn)
        btn_bar.add_widget(self._confirm_btn)
        layout.add_widget(btn_bar)

        self.content = layout

    def _on_selection(self, chooser, selection):
        if selection:
            self.selected_path = selection[0]
            self._path_label.text = selection[0]
            self._confirm_btn.disabled = False

    def _on_path_change(self, chooser, path):
        self._path_label.text = path

    def _update_path_text(self, *_):
        self._path_label.text_size = (self._path_label.width, None)

    def _do_confirm(self, *_):
        if self.selected_path and self._on_confirm_cb:
            self._on_confirm_cb(self.selected_path)
        self.dismiss()


class DirChooserPopup(Popup):
    """文件夹选择器"""

    def __init__(self, rootpath=None, on_confirm=None, **kwargs):
        super().__init__(**kwargs)
        self.title = "选择文件夹"
        self.size_hint = (0.9, 0.85)
        self._on_confirm_cb = on_confirm
        self.selected_path = ""

        rp = rootpath or str(Path.home())

        layout = BoxLayout(orientation="vertical", padding=dp(8), spacing=dp(6))

        # 当前路径
        self._path_label = Label(
            text=rp,
            size_hint_y=None,
            height=dp(28),
            font_size=sp(11),
            color=(0.4, 0.4, 0.4, 1),
            halign="left",
            valign="middle",
        )
        self._path_label.bind(size=self._update_path_text)
        layout.add_widget(self._path_label)

        # 文件夹列表
        self._chooser = FileChooserListView(
            dirselect=True,
            rootpath=rp,
            path=rp,
        )
        self._chooser.bind(path=self._on_path_change)
        # 双击进入 = 选中并确认
        # 实际通过 "选择" 按钮确认
        layout.add_widget(self._chooser)

        # 按钮
        btn_bar = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        cancel_btn = Button(text="取消", font_size=sp(13))
        cancel_btn.bind(on_release=lambda *_: self.dismiss())
        self._confirm_btn = Button(
            text="选择当前文件夹",
            font_size=sp(13),
            background_normal="",
            background_color=(0.4, 0.6, 0.5, 1),
            color=(1, 1, 1, 1),
        )
        self._confirm_btn.bind(on_release=self._do_confirm)
        btn_bar.add_widget(cancel_btn)
        btn_bar.add_widget(self._confirm_btn)
        layout.add_widget(btn_bar)

        self.content = layout

    def _on_path_change(self, chooser, path):
        self.selected_path = path
        self._path_label.text = path

    def _update_path_text(self, *_):
        self._path_label.text_size = (self._path_label.width, None)

    def _do_confirm(self, *_):
        if self.selected_path and self._on_confirm_cb:
            self._on_confirm_cb(self.selected_path)
        self.dismiss()
