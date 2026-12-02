#!/usr/bin/env python3
"""DataVision 后端：标准库 HTTP 服务 + 实时数据模拟器。

提供：
  GET /                 静态大屏页面
  GET /api/snapshot     当前数据快照（前端每 2 秒轮询一次）
  GET /api/health       健康检查

数据由 DataSimulator 每次请求时推进一个 tick，模拟中台实时推送的数据流。
"""
from __future__ import annotations

import argparse
import json
import os
import random
import socket
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB_DIR = os.path.join(BASE_DIR, "web")
DEFAULT_PORT = 18103

# ---------------------------------------------------------------------------
# 静态元数据
# ---------------------------------------------------------------------------

KPI_META = [
    {"key": "gmv", "label": "今日交易总额", "unit": "元", "base": 28476532.0, "wave": 0.0018, "icon": "¥"},
    {"key": "orders", "label": "实时订单量", "unit": "单", "base": 186432.0, "wave": 0.0035, "icon": "▦"},
    {"key": "users", "label": "活跃用户数", "unit": "人", "base": 92841.0, "wave": 0.0022, "icon": "♙"},
    {"key": "conversion", "label": "转化率", "unit": "%", "base": 4.87, "wave": 0.006, "icon": "↗", "decimals": 2},
    {"key": "latency", "label": "平均响应", "unit": "ms", "base": 42.6, "wave": 0.012, "icon": "⚡", "decimals": 1},
    {"key": "revenue", "label": "本月营收", "unit": "元", "base": 683420900.0, "wave": 0.0009, "icon": "◎"},
]

REGIONS = ["华东", "华北", "华南", "西南", "华中", "东北", "西北"]
REGION_BASE = [892, 731, 654, 512, 487, 336, 214]

PIE_META = [
    {"label": "电商零售", "value": 38.5, "color": "#00d4ff"},
    {"label": "企业服务", "value": 26.2, "color": "#7c3aed"},
    {"label": "金融科技", "value": 18.7, "color": "#10b981"},
    {"label": "智慧物流", "value": 10.4, "color": "#f59e0b"},
    {"label": "其他业务", "value": 6.2, "color": "#64748b"},
]

RADAR_DIMS = ["流量规模", "转化效率", "客单价", "复购率", "用户留存", "服务体验"]
RADAR_BASE_A = [86, 78, 92, 71, 83, 88]
RADAR_BASE_B = [64, 85, 69, 88, 75, 72]

# 中国主要城市（经度, 纬度, 权重）
CITIES = [
    ("北京", 116.40, 39.90, 96), ("上海", 121.47, 31.23, 99),
    ("广州", 113.26, 23.13, 91), ("深圳", 114.06, 22.55, 94),
    ("杭州", 120.15, 30.28, 87), ("成都", 104.07, 30.67, 82),
    ("武汉", 114.30, 30.60, 79), ("西安", 108.94, 34.34, 72),
    ("重庆", 106.55, 29.56, 76), ("南京", 118.80, 32.06, 80),
    ("天津", 117.20, 39.13, 68), ("苏州", 120.58, 31.30, 74),
    ("青岛", 120.38, 36.07, 66), ("长沙", 112.94, 28.23, 70),
    ("郑州", 113.62, 34.75, 69), ("福州", 119.30, 26.08, 61),
    ("昆明", 102.83, 24.88, 58), ("沈阳", 123.43, 41.80, 57),
    ("哈尔滨", 126.53, 45.80, 52), ("乌鲁木齐", 87.62, 43.82, 44),
    ("拉萨", 91.14, 29.65, 35), ("兰州", 103.83, 36.06, 41),
    ("银川", 106.28, 38.47, 33), ("呼和浩特", 111.75, 40.84, 38),
    ("南宁", 108.37, 22.82, 45), ("海口", 110.20, 20.04, 36),
    ("贵阳", 106.71, 26.58, 43), ("南昌", 115.86, 28.68, 53),
    ("合肥", 117.28, 31.86, 56), ("济南", 117.00, 36.65, 62),
    ("太原", 112.55, 37.87, 46), ("石家庄", 114.51, 38.04, 51),
    ("长春", 125.32, 43.82, 48), ("西宁", 101.78, 36.62, 30),
    ("香港", 114.17, 22.32, 78), ("台北", 121.50, 25.03, 60),
]

WORDS = [
    "实时数仓", "ClickHouse", "湖仓一体", "数据治理", "指标平台", "BI 看板",
    "实时大屏", "数据资产", "ETL 调度", "用户画像", "智能预警", "归因分析",
    "多维分析", "数据质量", "流批一体", "特征工程", "A/B 测试", "增长黑客",
    "可视化", "数据中台", "OLAP", "埋点体系", "数据血缘", "隐私计算",
]

ALERT_TEMPLATES = [
    ("info", "订单流水中转成功，批次 #{id}，共计 {n} 条记录入库"),
    ("info", "华东区域流量峰值已记录，QPS 达到 {n}"),
    ("info", "数据仓库增量同步完成，耗时 {n}s"),
    ("info", "风控模型完成一轮推理，拦截异常 {n} 笔"),
    ("warn", "华南节点响应时间超过阈值：{n}ms"),
    ("warn", "支付回调队列积压 {n} 条，正在扩容消费者"),
    ("warn", "指标 {id} 同比波动 {n}%，请关注"),
    ("error", "数据源连接重试 {n} 次后恢复"),
    ("info", "缓存命中率更新为 {n}%"),
    ("info", "新用户注册 {n} 人，创近一小时新高"),
]

# 简化版中国轮廓（经度, 纬度），顺时针
CHINA_OUTLINE = [
    (73.5, 39.4), (75.9, 40.5), (78.2, 41.0), (80.2, 42.9), (82.6, 45.1),
    (85.0, 47.0), (87.3, 49.1), (89.0, 47.8), (90.9, 45.2), (93.5, 44.9),
    (96.4, 42.8), (100.0, 42.5), (104.5, 41.8), (108.0, 42.5), (111.0, 43.5),
    (115.0, 45.0), (117.8, 46.5), (119.4, 46.7), (120.7, 50.2), (122.0, 53.5),
    (124.0, 53.2), (125.8, 51.0), (127.5, 50.2), (130.7, 48.9), (134.8, 48.4),
    (133.0, 45.2), (131.3, 43.5), (130.6, 42.3), (128.0, 41.5), (125.0, 40.0),
    (121.5, 39.0), (119.0, 37.0), (120.2, 37.8), (122.7, 37.5), (121.0, 34.5),
    (119.5, 32.0), (121.9, 30.9), (120.0, 27.0), (119.5, 25.5), (117.0, 23.5),
    (114.0, 22.5), (111.0, 21.5), (108.5, 21.6), (106.7, 22.0), (104.5, 22.8),
    (101.5, 21.5), (99.0, 22.5), (97.5, 24.0), (98.5, 27.5), (96.0, 29.0),
    (92.0, 27.5), (88.0, 27.5), (85.0, 28.3), (81.0, 30.5), (78.5, 32.5),
    (76.0, 35.5), (74.5, 37.0),
]

HAINAN = [(108.6, 20.1), (110.6, 20.1), (111.0, 19.2), (110.0, 18.2), (108.7, 18.9)]
TAIWAN = [(121.0, 25.3), (121.9, 25.0), (121.6, 22.6), (120.7, 21.9), (120.1, 23.0)]


class DataSimulator:
    """以 tick 为步长持续演进的内存数据模拟器。"""

    def __init__(self):
        self.rng = random.Random()
        self.tick_count = 0
        self.start = datetime.now().replace(second=0, microsecond=0)
        self.sim_time = self.start - timedelta(minutes=15 * 5)
        self.kpi_values = {m["key"]: m["base"] for m in KPI_META}
        self.region_values = list(REGION_BASE)
        self.pie_values = [p["value"] for p in PIE_META]
        self.radar_a = list(RADAR_BASE_A)
        self.radar_b = list(RADAR_BASE_B)
        self.gauge = 87.6
        self.line_a, self.line_b = self._seed_line(16, 58, 44)
        self.line_labels = [
            (self.sim_time + timedelta(minutes=5 * i)).strftime("%H:%M")
            for i in range(16)
        ]
        self.city_values = {c[0]: c[3] for c in CITIES}
        self.feed = []
        self.word_weights = [self.rng.randint(20, 95) for _ in WORDS]
        self.heat = [[self.rng.randint(8, 100) for _ in range(18)] for _ in range(5)]
        self.seq = 100000
        for _ in range(12):
            self._push_feed()

    # ------------------------------------------------------------------
    def _seed_line(self, n, base_a, base_b):
        a, b = [], []
        va, vb = float(base_a), float(base_b)
        for _ in range(n):
            va = max(8.0, min(96.0, va + self.rng.uniform(-6, 6)))
            vb = max(8.0, min(96.0, vb + self.rng.uniform(-5, 5)))
            a.append(round(va, 1))
            b.append(round(vb, 1))
        return a, b

    def _push_feed(self):
        level, tpl = self.rng.choice(ALERT_TEMPLATES)
        self.seq += self.rng.randint(1, 9)
        text = tpl.format(id=self.seq, n=self.rng.randint(3, 980))
        self.feed.insert(0, {
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": level,
            "text": text,
            "id": self.seq,
        })
        del self.feed[40:]

    def _clamp_walk(self, value, wave, lo=None, hi=None):
        v = value * (1.0 + self.rng.uniform(-wave, wave))
        if lo is not None:
            v = max(lo, v)
        if hi is not None:
            v = min(hi, v)
        return v

    def tick(self):
        """推进一个时间步，更新全部指标。"""
        self.tick_count += 1
        self.sim_time += timedelta(minutes=5)

        # KPI 随机游走
        for meta in KPI_META:
            k = meta["key"]
            self.kpi_values[k] = self._clamp_walk(
                self.kpi_values[k], meta["wave"],
                lo=meta["base"] * 0.82, hi=meta["base"] * 1.18,
            )

        # 区域柱状图
        self.region_values = [
            self._clamp_walk(v, 0.05, lo=120, hi=1050) for v in self.region_values
        ]

        # 饼图占比（归一化到 100）
        self.pie_values = [
            self._clamp_walk(v, 0.035, lo=2, hi=55) for v in self.pie_values
        ]
        total = sum(self.pie_values)
        self.pie_values = [round(v / total * 100, 1) for v in self.pie_values]

        # 雷达图
        self.radar_a = [self._clamp_walk(v, 0.025, 30, 100) for v in self.radar_a]
        self.radar_b = [self._clamp_walk(v, 0.025, 30, 100) for v in self.radar_b]

        # 仪表盘
        self.gauge = self._clamp_walk(self.gauge, 0.012, 62, 98)

        # 折线图：滚动窗口
        na = self._clamp_walk(self.line_a[-1], 0.09, 12, 95)
        nb = self._clamp_walk(self.line_b[-1], 0.08, 10, 90)
        self.line_a = self.line_a[1:] + [round(na, 1)]
        self.line_b = self.line_b[1:] + [round(nb, 1)]
        self.line_labels = self.line_labels[1:] + [self.sim_time.strftime("%H:%M")]

        # 城市脉冲
        for name in self.city_values:
            self.city_values[name] = self._clamp_walk(
                self.city_values[name], 0.07, 20, 100
            )

        # 词云与热力格
        self.word_weights = [
            int(self._clamp_walk(w, 0.09, 18, 100)) for w in self.word_weights
        ]
        for _ in range(12):
            r = self.rng.randrange(len(self.heat))
            c = self.rng.randrange(len(self.heat[0]))
            self.heat[r][c] = self.rng.randint(8, 100)

        # 流水
        for _ in range(self.rng.randint(1, 3)):
            self._push_feed()

    # ------------------------------------------------------------------
    def snapshot(self):
        """生成可 JSON 序列化的快照，并在生成前推进一个 tick。"""
        self.tick()
        now = datetime.now()
        kpis = []
        for meta in KPI_META:
            v = self.kpi_values[meta["key"]]
            decimals = meta.get("decimals", 0)
            kpis.append({
                "key": meta["key"],
                "label": meta["label"],
                "unit": meta["unit"],
                "icon": meta["icon"],
                "value": round(v, decimals),
                "yoy": round(self.rng.uniform(-4, 22), 1),
                "mom": round(self.rng.uniform(-3, 9), 1),
                "spark": [round(x, 2) for x in self._seed_line(12, 50, 50)[0]],
            })

        return {
            "revision": self.tick_count,
            "timestamp": now.strftime("%Y-%m-%d %H:%M:%S"),
            "kpis": kpis,
            "line": {
                "labels": self.line_labels,
                "series": [
                    {"name": "今日实时", "data": self.line_a, "color": "#00d4ff"},
                    {"name": "昨日同期", "data": self.line_b, "color": "#7c3aed"},
                ],
            },
            "bars": [
                {"label": REGIONS[i], "value": round(self.region_values[i])}
                for i in range(len(REGIONS))
            ],
            "pie": [
                {"label": PIE_META[i]["label"], "value": self.pie_values[i], "color": PIE_META[i]["color"]}
                for i in range(len(PIE_META))
            ],
            "gauge": {"value": round(self.gauge, 1), "label": "年度目标完成率"},
            "radar": {
                "labels": RADAR_DIMS,
                "series": [
                    {"name": "本季度", "values": [round(v, 1) for v in self.radar_a], "color": "#00d4ff"},
                    {"name": "上季度", "values": [round(v, 1) for v in self.radar_b], "color": "#7c3aed"},
                ],
            },
            "map": {
                "cities": [
                    {"name": c[0], "lng": c[1], "lat": c[2], "value": round(self.city_values[c[0]])}
                    for c in CITIES
                ],
                "outline": CHINA_OUTLINE,
                "hainan": HAINAN,
                "taiwan": TAIWAN,
            },
            "feed": self.feed[:18],
            "words": [
                {"text": WORDS[i], "weight": self.word_weights[i]}
                for i in range(len(WORDS))
            ],
            "heat": self.heat,
        }


SIMULATOR = DataSimulator()


# ---------------------------------------------------------------------------
# HTTP 层
# ---------------------------------------------------------------------------

class DashboardHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_DIR, **kwargs)

    def log_message(self, fmt, *args):
        # 降低轮询日志噪音
        if "/api/" in (self.path or ""):
            return
        super().log_message(fmt, *args)

    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/snapshot":
            self._send_json(SIMULATOR.snapshot())
            return
        if path == "/api/health":
            self._send_json({"ok": True, "tick": SIMULATOR.tick_count, "service": "DataVision"})
            return
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def end_headers(self):
        # 禁用静态资源缓存，保证开发期即时生效
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()


def find_free_port(start=DEFAULT_PORT, tries=50):
    """从 start 起寻找一个可用端口。"""
    for port in range(start, start + tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            # 不设置 SO_REUSEADDR：Windows 下该选项会允许重复绑定同一端口，
            # 导致误判端口可用。
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    raise RuntimeError(f"端口 {start}~{start + tries - 1} 均被占用")


def main():
    parser = argparse.ArgumentParser(description="DataVision 实时数据可视化大屏")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="首选端口（被占用时自动探测）")
    args = parser.parse_args()

    port = find_free_port(args.port)
    server = ThreadingHTTPServer(("0.0.0.0", port), DashboardHandler)
    print("=" * 56)
    print("  DataVision 实时数据可视化大屏")
    print("=" * 56)
    print(f"  访问地址: http://127.0.0.1:{port}/")
    print(f"  数据接口: http://127.0.0.1:{port}/api/snapshot")
    print(f"  首选端口: {args.port}  实际端口: {port}")
    print("  按 Ctrl+C 停止服务")
    print("=" * 56)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
