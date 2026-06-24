"""追踪 on_touch_down 调用链：看触摸事件流到哪里断了"""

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


def patch_widget(cls, name):
    orig = cls.on_touch_down
    def new(self, touch):
        in_range = self.collide_point(*touch.pos)
        if in_range:
            print(f"  [{name}] collide at {touch.pos}")
        result = orig(self, touch)
        return result
    cls.on_touch_down = new


# 追踪所有相关 widget
for cls_name in ['BoxLayout', 'ScreenManager', 'Screen', 'FloatLayout',
                 'TabButton', 'Button', 'Label', 'ScrollView']:
    import kivy.uix
    try:
        if cls_name == 'BoxLayout':
            patch_widget(kivy.uix.boxlayout.BoxLayout, 'BoxLayout')
        elif cls_name == 'ScreenManager':
            patch_widget(kivy.uix.screenmanager.ScreenManager, 'ScreenManager')
        elif cls_name == 'Screen':
            patch_widget(kivy.uix.screenmanager.Screen, 'Screen')
        elif cls_name == 'FloatLayout':
            patch_widget(kivy.uix.floatlayout.FloatLayout, 'FloatLayout')
        elif cls_name == 'Button':
            patch_widget(kivy.uix.button.Button, 'Button')
        elif cls_name == 'Label':
            patch_widget(kivy.uix.label.Label, 'Label')
        elif cls_name == 'ScrollView':
            patch_widget(kivy.uix.scrollview.ScrollView, 'ScrollView')
    except AttributeError:
        pass


class TouchTraceApp(App):
    def build(self):
        sm = ScreenManager()
        sm.add_widget(HomeScreen(name="home"))
        Clock.schedule_once(self._simulate, 1)
        return sm

    def _simulate(self, _dt):
        home = self.root.get_screen("home")
        print(f"\n>>> 模拟点击 (200, 30) — 应该命中 tab 1 按钮")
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
    TouchTraceApp().run()
