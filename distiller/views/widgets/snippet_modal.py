"""原文片段弹窗 - 使用 ModalView 标准行为 + 立即关闭"""

import os
from kivy.uix.modalview import ModalView
from kivy.properties import StringProperty, ListProperty, NumericProperty
from kivy.lang import Builder
import traceback


Builder.load_file(os.path.join(os.path.dirname(__file__), "snippet_modal.kv"))


class SnippetModal(ModalView):
    """点击锚点后弹出，展示对应原文片段"""

    snippet_subtitle_text = StringProperty("")
    snippet_body_text = StringProperty("")
    modal_bg = ListProperty([0.98, 0.96, 0.92, 1])
    modal_title_color = ListProperty([0.4, 0.25, 0.10, 1])
    text_color = ListProperty([0.15, 0.12, 0.10, 1])
    meta_color = ListProperty([0.5, 0.4, 0.3, 1])
    divider_color = ListProperty([0.8, 0.75, 0.7, 1])
    font_size = NumericProperty(15)

    def show(self, snippet: dict) -> None:
        from distiller.utils.logger import get_logger
        log = get_logger("snippet_modal")
        log.info("show 被调用 _is_open=%s parent=%s", self._is_open, self.parent)
        chapter_title = snippet.get("chapter_title", "")
        para_range = snippet.get("paragraph_range", [0, 0])
        text = snippet.get("text", "")

        if para_range[0] == para_range[1]:
            range_text = f"第{para_range[0] + 1}段"
        else:
            range_text = f"第{para_range[0] + 1}-{para_range[1] + 1}段"

        self.snippet_subtitle_text = f"[蒸] {chapter_title} · {range_text}"
        self.snippet_body_text = text
        if not self._is_open:
            self.open()

    def dismiss(self, *args, **kwargs):
        """立即关闭（跳过动画），防止点击穿透到下层 anchor"""
        from distiller.utils.logger import get_logger
        log = get_logger("snippet_modal")
        was_open = self._is_open
        self._is_open = False
        if self.parent:
            self.parent.remove_widget(self)
        log.info("dismiss _is_open: %s → False, parent=%s", was_open, self.parent)
        return True

    def on_open(self, *args):
        from distiller.utils.logger import get_logger
        get_logger("snippet_modal").info("on_open _is_open=%s parent=%s", self._is_open, self.parent)

    def on_x_clicked(self):
        """X 按钮点击回调（带日志）"""
        from distiller.utils.logger import get_logger
        log = get_logger("snippet_modal")
        log.info("X 按钮被点击！调用 dismiss()")
        self.dismiss()
