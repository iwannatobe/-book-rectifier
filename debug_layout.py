"""快速布局验证：构造 HomeScreen，dump 实际尺寸，找出按钮不可点的原因"""

import sys
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))

from kivy.config import Config
Config.set("graphics", "width", "400")
Config.set("graphics", "height", "720")

from distiller.utils.fonts import register_fonts
register_fonts()

from kivy.app import App
from kivy.uix.screenmanager import ScreenManager
from distiller.views.home_view import HomeScreen, TabButton
from distiller.views.distill_panel import DistillPanel
from distiller.views.library_panel import LibraryPanel
from distiller.views.settings_view import SettingsScreen


class DebugApp(App):
    def build(self):
        from kivy.clock import Clock
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        # 5s 后 dump 布局并退出
        Clock.schedule_once(self._dump_and_quit, 2)
        return sm

    def _dump_and_quit(self, _dt):
        home = self.root.get_screen("home")
        print(f"HomeScreen size: {home.size}")
        print(f"HomeScreen pos: {home.pos}")

        # 找所有子 widget
        def walk(w, depth=0):
            indent = "  " * depth
            try:
                pos_str = f"pos=({w.x:.0f},{w.y:.0f})" if hasattr(w, "x") else "no pos"
                size_str = f"size=({w.width:.0f}x{w.height:.0f})" if hasattr(w, "width") else "no size"
                cls = type(w).__name__
                disabled = getattr(w, "disabled", "N/A")
                print(f"{indent}{cls} {pos_str} {size_str} disabled={disabled}")
            except Exception as e:
                print(f"{indent}{type(w).__name__} (err: {e})")
            for child in w.children:
                walk(child, depth + 1)
        walk(home)
        self.stop()


if __name__ == "__main__":
    DebugApp().run()
