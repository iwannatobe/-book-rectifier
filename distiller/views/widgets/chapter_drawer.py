"""章节列表抽屉 - ModalView 实现，独立浮层，不挤压正文布局"""

import os
from kivy.uix.modalview import ModalView
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivy.properties import StringProperty, ListProperty, NumericProperty, BooleanProperty, ObjectProperty
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.graphics import Color, Rectangle


Builder.load_file(os.path.join(os.path.dirname(__file__), "chapter_drawer.kv"))


class ChapterDrawer(ModalView):
    """章节目录侧边栏（ModalView 实现：全屏覆盖，不挤压内容）"""

    chapter_data = ListProperty([])
    progress_text = StringProperty("0 / 0")
    current_chapter_idx = NumericProperty(0)
    select_callback = ObjectProperty(None)

    panel_bg = ListProperty([0.98, 0.97, 0.94, 1])
    header_bg = ListProperty([0.95, 0.93, 0.88, 1])
    text_color = ListProperty([0.15, 0.12, 0.10, 1])
    meta_color = ListProperty([0.5, 0.45, 0.40, 1])
    accent_color = ListProperty([0.55, 0.30, 0.10, 1])
    overlay_color = ListProperty([0, 0, 0, 0.4])

    def __init__(self, **kwargs):
        kwargs.setdefault("size_hint", (1, 1))
        kwargs.setdefault("auto_dismiss", True)
        super().__init__(**kwargs)
        self._build_content()

    def _build_content(self):
        root_box = BoxLayout(orientation="horizontal")

        # 左侧：章节列表面板
        panel = BoxLayout(size_hint_x=0.82, orientation="vertical")
        with panel.canvas.before:
            Color(*self.panel_bg)
            self._panel_rect = Rectangle(pos=panel.pos, size=panel.size)
        panel.bind(
            pos=lambda i, v: setattr(self._panel_rect, "pos", v),
            size=lambda i, v: setattr(self._panel_rect, "size", v),
        )

        # 标题栏
        header = BoxLayout(size_hint_y=None, height=dp(48), padding=(dp(16), 0))
        with header.canvas.before:
            Color(*self.header_bg)
            self._header_rect = Rectangle(pos=header.pos, size=header.size)
        header.bind(
            pos=lambda i, v: setattr(self._header_rect, "pos", v),
            size=lambda i, v: setattr(self._header_rect, "size", v),
        )
        header.add_widget(Label(
            text="章节目录",
            font_size="15sp",
            bold=True,
            color=self.text_color,
            halign="left",
            valign="middle",
        ))
        close_btn = Button(
            text="X",
            size_hint_x=None,
            width=dp(40),
            font_size="16sp",
            background_normal="",
            background_color=(0, 0, 0, 0),
            color=self.text_color,
        )
        close_btn.bind(on_release=lambda *_: self.dismiss())
        header.add_widget(close_btn)
        panel.add_widget(header)

        # 进度
        self._progress_label = Label(
            text=self.progress_text,
            font_size="11sp",
            color=self.meta_color,
            size_hint_y=None,
            height=dp(28),
            padding=(dp(16), 0),
            halign="left",
            valign="middle",
        )
        panel.add_widget(self._progress_label)

        # 章节列表（用 ScrollView + BoxLayout，不用 RecycleView）
        scroll = ScrollView(
            do_scroll_x=False,
            bar_width=dp(3),
            bar_color=self.meta_color,
        )
        self._list_box = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            spacing=dp(1),
            padding=(0, dp(2)),
        )
        self._list_box.bind(
            minimum_height=lambda i, v: setattr(self._list_box, "height", v),
        )
        scroll.add_widget(self._list_box)
        panel.add_widget(scroll)
        self._scroll = scroll

        root_box.add_widget(panel)
        # 右侧空白（点击关闭由 auto_dismiss 处理）
        root_box.add_widget(Widget(size_hint_x=0.18))

        self.add_widget(root_box)
        self._panel = panel
        # 首次填充
        self._refresh_list()

    def _refresh_list(self):
        """根据 chapter_data 重建章节列表"""
        from distiller.utils.logger import get_logger
        log = get_logger("chapter_drawer")
        log.info("_refresh_list: data len=%d", len(self.chapter_data))
        self._list_box.clear_widgets()
        for i, item in enumerate(self.chapter_data):
            row = self._make_row(i, item)
            self._list_box.add_widget(row)
        log.info("_refresh_list: added %d rows", len(self._list_box.children))

    def _make_row(self, index, item):
        """创建一个章节行"""
        is_current = item.get("is_current", False)
        title = item.get("title", "")
        subtitle = item.get("subtitle", "")
        title_color = item.get("title_color", self.text_color)
        subtitle_color = item.get("subtitle_color", self.meta_color)
        accent_color = item.get("accent_color", self.accent_color)
        item_bg = item.get("item_bg", [0, 0, 0, 0])

        row = BoxLayout(
            orientation="vertical",
            size_hint_y=None,
            height=dp(60),
            padding=(dp(16), dp(8), dp(16), dp(8)),
            spacing=dp(2),
        )
        with row.canvas.before:
            Color(*item_bg)
            self._row_bg = Rectangle(pos=row.pos, size=row.size)
        row.bind(
            pos=lambda i, v, r=row: setattr(self._row_bg, "pos", v),
            size=lambda i, v, r=row: setattr(self._row_bg, "size", v),
        )

        # 章节标题
        title_lbl = Label(
            text=title,
            font_size="14sp",
            bold=is_current,
            color=title_color,
            halign="left",
            valign="middle",
            shorten=True,
            max_lines=1,
        )
        row.add_widget(title_lbl)

        # 副标题
        sub_lbl = Label(
            text=subtitle,
            font_size="11sp",
            color=subtitle_color,
            halign="left",
            valign="middle",
            shorten=True,
            max_lines=1,
        )
        row.add_widget(sub_lbl)

        # 当前章节左侧色条
        if is_current:
            with row.canvas.after:
                Color(*accent_color)
                self._row_strip = Rectangle(pos=(row.x, row.y), size=(dp(3), row.height))
            row.bind(
                pos=lambda i, v, r=row: setattr(self._row_strip, "pos", (r.x, r.y)),
                size=lambda i, v, r=row: setattr(self._row_strip, "size", (dp(3), r.height)),
            )

        # 点击事件
        def on_touch_down(touch, r=row, idx=index):
            if r.collide_point(*touch.pos):
                if self.select_callback is not None:
                    self.select_callback(idx)
                touch.grab(r)
                return True
            return False
        row.on_touch_down = on_touch_down
        return row

    def on_chapter_data(self, instance, value):
        # Kivy property 变化时自动调用
        self._refresh_list()

    def on_progress_text(self, instance, value):
        if hasattr(self, "_progress_label"):
            self._progress_label.text = value

    def on_current_chapter_idx(self, instance, value):
        self._refresh_list()

    def show(self):
        """打开抽屉：总是刷新数据"""
        from distiller.utils.logger import get_logger
        log = get_logger("chapter_drawer")
        log.info("drawer.show() chapter_data len=%d", len(self.chapter_data))
        self._refresh_list()
        self._progress_label.text = self.progress_text
        self.open()
