"""简化版追踪：直接看 HomeScreen.on_touch_down 的行为"""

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
from kivy.clock import Clock
from distiller.views.home_view import HomeScreen


class TouchApp(App):
    def build(self):
        sm = ScreenManager()
        home = HomeScreen(name="home")
        # Override HomeScreen.on_touch_down
        from kivy.uix.widget import Widget
        orig = home.on_touch_down
        def new_on_touch_down(self, touch):
            print(f"[HomeScreen] touch at {touch.pos}, children={len(self.children)}")
            for i, child in enumerate(self.children):
                print(f"  child {i}: {type(child).__name__} pos={child.pos} size={child.size} collide={child.collide_point(*touch.pos)}")
            return orig(self, touch)
        import types
        home.on_touch_down = types.MethodType(new_on_touch_down, home)
        sm.add_widget(home)
        Clock.schedule_once(self._simulate, 1)
        return sm

    def _simulate(self, _dt):
        home = self.root.get_screen("home")
        print(f"=== 模拟点击 (200, 30) ===")
        class FakeTouch:
            def __init__(self, x, y):
                self.x, self.y = x, y
                self.pos = (x, y)
                self.is_mouse_scrolling = False
                self.is_touch = True
            def grab(self, w): pass
        touch = FakeTouch(200, 30)
        home.on_touch_down(touch)
        self.stop()


if __name__ == "__main__":
    TouchApp().run()
