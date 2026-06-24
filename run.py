"""项目根目录启动脚本"""

import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from distiller.main import DistillerApp

if __name__ == "__main__":
    DistillerApp().run()
