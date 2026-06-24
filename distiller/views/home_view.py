"""主页：顶部品牌 + 状态 + 中间 ScreenManager(3 个 tab) + 底部 tab 切换"""

import os

from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.button import Button, ButtonBehavior
from kivy.uix.boxlayout import BoxLayout
from kivy.properties import StringProperty, ListProperty, NumericProperty, BooleanProperty, ObjectProperty
from kivy.lang import Builder
from kivy.metrics import dp, sp

from distiller.views.distill_tab import DistillTab
from distiller.views.library_panel import LibraryPanel
from distiller.views.settings_view import SettingsScreen


Builder.load_file(os.path.join(os.path.dirname(__file__), "home.kv"))


COLORS = {
    "bg":          [0.97, 0.96, 0.93, 1],
    "card":        [1, 1, 1, 1],
    "primary":     [0.29, 0.43, 0.65, 1],
    "accent":      [0.78, 0.48, 0.31, 1],
    "text":        [0.16, 0.16, 0.16, 1],
    "text_dim":    [0.45, 0.45, 0.45, 1],
    "text_faint":  [0.65, 0.65, 0.65, 1],
    "border":      [0.91, 0.89, 0.84, 1],
    "tab_active":  [0.29, 0.43, 0.65, 1],
    "tab_inactive":[0.6, 0.6, 0.6, 1],
}


class HomeScreen(Screen):
    """主页（tab 容器）"""

    bg_color = ListProperty(COLORS["bg"])
    card_bg = ListProperty(COLORS["card"])
    primary_color = ListProperty(COLORS["primary"])
    accent_color = ListProperty(COLORS["accent"])
    text_color = ListProperty(COLORS["text"])
    text_dim = ListProperty(COLORS["text_dim"])
    text_faint = ListProperty(COLORS["text_faint"])
    border_color = ListProperty(COLORS["border"])

    # 当前 tab 索引
    current_tab = NumericProperty(0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.project = None

    def on_kv_post(self, base_widget):
        """KV 加载完后把 manager 引用传给子面板"""
        sm = self.ids.panel_sm
        sm.get_screen("distill")._manager = self
        sm.get_screen("library")._manager = self

    def switch_tab(self, idx: int):
        self.current_tab = idx
        self.ids.panel_sm.current = ["distill", "library", "settings"][idx]
        if idx == 1:
            lib = self.ids.panel_sm.get_screen("library")
            if hasattr(lib, "_load_books"):
                lib._load_books()


# 通用扁平按钮（样式规则在 home.kv 中）
# 这里只是为了让 Kivy 知道有这个类，canvas.before 全部由 KV 处理
class AppButton(Button):
    """通用扁平按钮（带按压变暗效果）"""
    normal_color = ListProperty([0.29, 0.43, 0.65, 1])
    pressed_color = ListProperty([0.20, 0.32, 0.50, 1])


# 底部 tab 按钮
class TabButton(ButtonBehavior, BoxLayout):
    icon_text = StringProperty("")
    label_text = StringProperty("")
    tab_index = NumericProperty(0)
    is_active = BooleanProperty(False)
    active_color = ListProperty([0.29, 0.43, 0.65, 1])
    inactive_color = ListProperty([0.65, 0.65, 0.65, 1])
    home_screen = ObjectProperty(None, allownone=True)

    def switch_to(self, home_screen):
        if home_screen is not None:
            home_screen.switch_tab(self.tab_index)
