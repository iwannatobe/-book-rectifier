"""设置页：API Key / 模型选择 / 提炼参数"""

import os
from kivy.uix.screenmanager import Screen
from kivy.properties import StringProperty
from kivy.lang import Builder


Builder.load_file(os.path.join(os.path.dirname(__file__), "settings.kv"))


class SettingsScreen(Screen):
    """设置页"""

    api_key_input = StringProperty("")
    model_label = StringProperty("")
    level_label = StringProperty("")
    concurrency_input = StringProperty("")
    status_text = StringProperty("")

    def on_enter(self):
        from distiller.models.config import AppConfig
        cfg = AppConfig.load()
        self.api_key_input = cfg.api_key
        self.model_label = cfg.model
        self.level_label = cfg.default_level.label
        self.concurrency_input = str(cfg.max_concurrent_chapters)
        self.status_text = ""

    def save(self):
        from distiller.models.config import AppConfig
        cfg = AppConfig.load()
        cfg.api_key = self.api_key_input.strip()
        cfg.model = self.model_label
        cfg.max_concurrent_chapters = int(self.concurrency_input or "3")
        try:
            cfg.save()
            self.status_text = "OK 已保存"
        except Exception as e:
            self.status_text = f"保存失败: {e}"

    def pick_model(self, model: str):
        self.model_label = model

    def pick_level(self, level_label: str):
        self.level_label = level_label

    def goto_home(self):
        """返回：在主页 tab 模式下，切换到「蒸馏」tab"""
        # 向上找 HomeScreen，再调用 switch_tab
        w = self.parent
        while w is not None:
            if hasattr(w, "switch_tab") and callable(w.switch_tab):
                w.switch_tab(0)
                return
            w = w.parent
