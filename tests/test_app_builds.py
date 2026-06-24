"""Kivy App 启动冒烟测试：检查所有 KV/模块可加载，不实际开窗

会创建一个临时 App 实例，build ScreenManager 后立即退出。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT))

# 强制 Kivy 不开窗：用 dummy provider
os.environ.setdefault("KIVY_NO_ARGS", "1")
os.environ.setdefault("KIVY_WINDOW", "sdl2")

from kivy.config import Config
Config.set("graphics", "width", "400")
Config.set("graphics", "height", "600")
Config.set("input", "mouse", "mouse,multitouch_on_demand")


def test_app_builds():
    """仅构造 ScreenManager，验证 KV 解析无错"""
    from kivy.app import App
    from kivy.uix.screenmanager import ScreenManager
    from distiller.views.home_view import HomeScreen
    from distiller.views.import_view import ImportScreen
    from distiller.views.settings_view import SettingsScreen
    from distiller.views.processing_view import ProcessingScreen
    from distiller.views.reading_view import ReadingScreen

    class TestApp(App):
        def build(self):
            sm = ScreenManager()
            sm.add_widget(HomeScreen(name="home"))
            sm.add_widget(ImportScreen(name="import"))
            sm.add_widget(SettingsScreen(name="settings"))
            sm.add_widget(ProcessingScreen(name="processing"))
            sm.add_widget(ReadingScreen(name="reading", epub_path=""))
            return sm

    app = TestApp()
    # build() 会在 App.run() 中调用；这里直接调用验证 KV 解析
    root = app.build()
    assert root is not None
    assert len(root.screens) == 5, f"期望 5 个 Screen，实际 {len(root.screens)}"
    for screen in root.screens:
        assert screen.name in ("home", "import", "settings", "processing", "reading")
    print(f"✓ App 启动验证通过，{len(root.screens)} 个 Screen 注册成功: {[s.name for s in root.screens]}")


if __name__ == "__main__":
    test_app_builds()
    print("\nALL SMOKE TESTS PASSED ✓")
