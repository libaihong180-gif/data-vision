#!/usr/bin/env python3
"""DataVision 实时数据可视化大屏 —— 启动入口。

用法：
    python run.py
    python run.py --port 18103

零第三方依赖，仅使用 Python 标准库。启动后浏览器访问终端输出的地址即可。
"""
import os
import sys

# 保证以任意工作目录执行都能 import 到 app 包
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.server import main  # noqa: E402

if __name__ == "__main__":
    main()
