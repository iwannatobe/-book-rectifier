"""RecycleView 块渲染器（5 种 kind 共享）"""

from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, NumericProperty, ListProperty, BooleanProperty
from kivy.lang import Builder
from kivy.metrics import dp, sp
import os


Builder.load_file(os.path.join(os.path.dirname(__file__), "display_block.kv"))


class DisplayBlockView(BoxLayout):
    """RecycleView 渲染块（5 种 kind 共享）

    通过 kind 属性切换样式：
    - paragraph:  普通正文
    - anchor:     可点击锚点（左侧色条 + 右侧箭头）
    - heading:    二级标题
    - summary:    章节摘要
    - meta:       元信息（压缩比等）

    锚点点击通过向上找 on_anchor_clicked 方法回调。
    """
    kind = StringProperty("paragraph")
    display_text = StringProperty("")
    font_size = NumericProperty(16)
    text_color = ListProperty([0.12, 0.12, 0.12, 1])
    bg_color = ListProperty([0, 0, 0, 0])
    h_padding = NumericProperty(0)
    v_padding = NumericProperty(2)
    halign = StringProperty("left")
    accent_strip_color = ListProperty([0, 0, 0, 0])
    show_arrow = BooleanProperty(False)
    href = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._apply_kind_style()

    def on_kind(self, *_):
        self._apply_kind_style()

    def _apply_kind_style(self):
        if self.kind == "heading":
            self.h_padding, self.v_padding = dp(8), dp(8)
        elif self.kind == "summary":
            self.h_padding, self.v_padding = dp(12), dp(2)
        elif self.kind == "meta":
            self.h_padding, self.v_padding = dp(12), dp(2)
        elif self.kind == "anchor":
            self.h_padding, self.v_padding = dp(8), dp(4)
        else:  # paragraph
            self.h_padding, self.v_padding = dp(4), dp(4)

    def on_touch_down(self, touch):
        if (
            self.kind == "anchor"
            and touch.is_mouse_scrolling is False
            and self.collide_point(*touch.pos)
        ):
            w = self.parent
            while w is not None:
                if hasattr(w, "on_anchor_clicked") and callable(w.on_anchor_clicked):
                    w.on_anchor_clicked(self.href)
                    touch.grab(self)
                    return True
                w = w.parent
            return True
        return super().on_touch_down(touch)
