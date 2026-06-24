"""测试点击事件：模拟点击 tab bar 按钮，看 switch_tab 是否被调用"""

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
from distiller.views.home_view import HomeScreen, TabButton


class TouchTestApp(App):
    def build(self):
        self.switch_count = 0
        sm = ScreenManager()
        home = HomeScreen(name="home")
        # Monkey-patch switch_tab to count
        original = home.switch_tab
        def counting_switch(idx):
            print(f">>> switch_tab 被调用! idx={idx}")
            self.switch_count += 1
            original(idx)
        home.switch_tab = counting_switch
        sm.add_widget(home)
        Clock.schedule_once(self._simulate_clicks, 1)
        return sm

    def _simulate_clicks(self, _dt):
        home = self.root.get_screen("home")
        print(f"HomeScreen current_tab (before): {home.current_tab}")
        for child in home.walk():
            if isinstance(child, TabButton) and child.tab_index == 1:
                print(f"Found TabButton idx=1 at pos={child.pos} size={child.size}")
                x = child.x + child.width / 2
                y = child.y + child.height / 2
                print(f"  click at ({x:.0f}, {y:.0f})")
                class FakeTouch:
                    def __init__(self, x, y):
                        self.x = x
                        self.y = y
                        self.pos = (x, y)
                        self.is_mouse_scrolling = False
                        self.is_touch = True
                touch = FakeTouch(x, y)
                child.on_touch_down(touch)
                break
        print(f"HomeScreen current_tab (after): {home.current_tab}")
        print(f"Total switch_count: {self.switch_count}")
        self.stop()


if __name__ == "__main__":
    TouchTestApp().run()
