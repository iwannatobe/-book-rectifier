"""详细追踪：逐级看 on_touch_down"""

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
from kivy.uix.widget import Widget
from distiller.views.home_view import HomeScreen, TabButton


# 给所有 widget 实例添加 on_touch_down 追踪
_original_widget_on_touch_down = Widget.on_touch_down

def traced_on_touch_down(self, touch):
    if not self.collide_point(*touch.pos):
        return False
    cls_name = type(self).__name__
    print(f"  → {cls_name} (pos={self.pos}, size={self.size}, children={len(self.children)})")
    # 调原始
    result = _original_widget_on_touch_down(self, touch)
    return result

Widget.on_touch_down = traced_on_touch_down


class TouchApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        Clock.schedule_once(self._simulate, 1)
        return sm

    def _simulate(self, _dt):
        home = self.root.get_screen("home")
        print(f"\n=== 模拟点击 (200, 30) — tab 1 区域 ===")
        from kivy.input.motionevent import MotionEvent
        class FakeTouch(MotionEvent):
            def __init__(self, x, y):
                super().__init__(device='fake', id='fake', args=[])
                self.x, self.y = x, y
                self.is_touch = True
            def depack(self, args): pass
        touch = FakeTouch(200, 30)
        home.dispatch("on_touch_down", touch)
        self.stop()


if __name__ == "__main__":
    TouchApp().run()
