"""日志工具"""

import logging
import sys


def get_logger(name: str) -> logging.Logger:
    """获取命名 logger，stdout 输出，统一格式"""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(
            "%(asctime)s [%(name)s] %(levelname)s: %(message)s",
            datefmt="%H:%M:%S",
        ))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        # 不让日志冒泡到 root 重复输出
        logger.propagate = False
    return logger
