"""Kivy App 入口"""

import os
import sys

# 把项目根加入 path，便于以 `python run.py` 或 `python -m distiller.main` 启动
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

# 必须先注册字体再创建任何 UI
from distiller.utils.fonts import register_fonts
register_fonts()

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager

from distiller.views.home_view import HomeScreen
from distiller.views.import_view import ImportScreen
from distiller.views.settings_view import SettingsScreen
from distiller.views.processing_view import ProcessingScreen
from distiller.views.reading_view import ReadingScreen


class DistillerApp(App):
    """知识蒸馏器主 App"""

    def build(self):
        self.title = "知识蒸馏器"
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        sm.add_widget(ImportScreen(name="import"))
        sm.add_widget(SettingsScreen(name="settings"))
        sm.add_widget(ProcessingScreen(name="processing"))
        sm.add_widget(ReadingScreen(name="reading", epub_path=""))  # path 在跳转前注入
        # 当前 project 跨页面共享
        sm.project = None
        sm.pending_reading_path = ""
        return sm

    def goto_reading(self, epub_path: str):
        """从处理页调起阅读页"""
        sm = self.root
        sm.remove_widget(sm.get_screen("reading"))
        sm.add_widget(ReadingScreen(name="reading", epub_path=epub_path))
        sm.current = "reading"


if __name__ == "__main__":
    DistillerApp().run()
