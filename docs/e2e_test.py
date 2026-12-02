#!/usr/bin/env python3
"""DataVision 大屏端到端测试（headless Edge CDP）。

用法：
    python docs/e2e_test.py

若服务未启动会自动拉起。全部用例通过时退出码为 0。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

import websocket

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "http://127.0.0.1:18103/"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9352

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(("  [PASS] " if ok else "  [FAIL] ") + name + ((" — " + str(detail)) if detail else ""))


def http_json(path):
    with urllib.request.urlopen(URL + path, timeout=5) as r:
        return json.loads(r.read().decode())


def ensure_server():
    try:
        http_json("api/health")
        return None
    except Exception:
        pass
    print("[setup] 服务未启动，自动拉起 python run.py ...")
    proc = subprocess.Popen(
        [sys.executable, "run.py"], cwd=BASE,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        try:
            http_json("api/health")
            return proc
        except Exception:
            time.sleep(0.25)
    raise RuntimeError("服务启动失败，请手动运行 python run.py")


def cdp_http(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=5) as r:
        return json.loads(r.read().decode())


def main():
    server_proc = ensure_server()
    profile = tempfile.mkdtemp(prefix="dv_e2e_")
    edge = subprocess.Popen(
        [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
         f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
         "--user-data-dir=" + profile, "--window-size=1920,1080",
         "--hide-scrollbars", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        tabs = None
        for _ in range(60):
            try:
                tabs = cdp_http("/json/list")
                if tabs:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        if not tabs:
            raise RuntimeError("无法连接 Edge CDP")

        ws = websocket.create_connection(
            next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page"),
            timeout=30,
        )
        seq = [0]
        js_errors = []

        def cmd(method, params=None):
            seq[0] += 1
            mid = seq[0]
            ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("method") == "Runtime.exceptionThrown":
                    js_errors.append(msg["params"].get("exceptionDetails", {}).get("text", "exception"))
                if msg.get("method") == "Runtime.consoleAPICalled" and msg["params"].get("type") == "error":
                    args = msg["params"].get("args", [])
                    js_errors.append(" ".join(str(a.get("value", a.get("description", ""))) for a in args))
                if msg.get("id") == mid:
                    return msg.get("result", {})

        def js(expr):
            r = cmd("Runtime.evaluate", {
                "expression": expr, "returnByValue": True, "awaitPromise": True,
            })
            if "exceptionDetails" in r:
                return None
            return r.get("result", {}).get("value")

        cmd("Page.enable")
        cmd("Runtime.enable")
        cmd("Emulation.setDeviceMetricsOverride", {
            "width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False,
        })
        cmd("Page.navigate", {"url": URL})
        for _ in range(60):
            if js("document.getElementById('screen') && document.getElementById('screen').dataset.ready === '1'") is True:
                break
            time.sleep(0.2)
        time.sleep(1.2)

        # ---- 后端接口 ----
        h = http_json("api/health")
        check("01 健康检查 API 返回 ok", h.get("ok") is True, h)
        snap = http_json("api/snapshot")
        check("02 snapshot 数据结构完整",
              all(k in snap for k in ("revision", "timestamp", "kpis", "line", "bars", "pie", "gauge", "radar", "map", "feed", "words", "heat")))

        # ---- 页面基础 ----
        check("03 页面标题正确", "DataVision" in (js("document.title") or ""))
        check("04 大屏首屏数据已就绪", js("document.getElementById('screen').dataset.ready") == "1")
        check("05 实时时钟格式正确",
              bool(re.match(r"^\d{2}:\d{2}:\d{2}$", js("document.getElementById('clockTime').textContent") or "")))
        check("06 缩放适配已生效", "scale(" in (js("document.getElementById('screen').style.transform") or ""))

        # ---- KPI ----
        check("07 KPI 卡片数量为 6", js("document.querySelectorAll('.kpi-card').length") == 6)
        kpi_val = js("document.querySelector('.kpi-value').textContent.replace(/,/g,'')")
        check("08 KPI 数字已完成滚动动画", float(kpi_val or 0) > 0, kpi_val)
        check("09 迷你趋势线已渲染", js("document.querySelectorAll('.kpi-spark path').length") >= 12)

        # ---- 折线图 ----
        check("10 折线图 SVG 元素充足", (js("document.getElementById('lineChart').childElementCount") or 0) >= 35)
        check("11 双线趋势（主/对比）均存在",
              js("document.querySelectorAll('#lineChart .line-primary').length") == 1 and
              js("document.querySelectorAll('#lineChart .line-secondary').length") == 1)
        check("12 折线面积渐变已定义", js("!!document.getElementById('lineArea')") is True)
        check("13 折线图网格线已绘制", (js("document.querySelectorAll('#lineChart .grid-line').length") or 0) >= 4)

        # ---- 柱状图 ----
        check("14 柱状图 7 根柱子已渲染", js("document.querySelectorAll('#barChart .bar-rect').length") == 7)
        check("15 柱体高度非零", (js("document.querySelector('#barChart .bar-rect').getBBox().height") or 0) > 10)
        check("16 柱状图渐变已定义", js("!!document.getElementById('barGrad')") is True)

        # ---- 环形图 / 仪表盘 ----
        check("17 环形图含背景圈与 5 个扇区", (js("document.querySelectorAll('#pieChart circle').length") or 0) >= 6)
        check("18 环形图使用 stroke-dasharray 分段",
              bool(js("document.querySelectorAll('#pieChart circle')[1].getAttribute('stroke-dasharray')")))
        check("19 半圆仪表盘弧线已绘制", (js("document.querySelectorAll('#gaugeChart path').length") or 0) >= 2)
        check("20 仪表盘中心数值有效",
              float(js("document.querySelector('#gaugeChart text[font-size=\"40\"]').textContent") or 0) > 0)
        check("21 仪表盘渐变已定义", js("!!document.getElementById('gaugeGrad')") is True)

        # ---- 雷达 / 地图 ----
        check("22 雷达图含网格与双系列多边形", (js("document.querySelectorAll('#radarChart polygon').length") or 0) >= 6)
        check("23 中国地图轮廓已绘制", (js("document.querySelectorAll('#mapChart path').length") or 0) >= 3)
        check("24 地图城市点已渲染（36 城市 × 2 层）", (js("document.querySelectorAll('#mapChart circle').length") or 0) >= 72)
        check("25 地图飞线动画已应用", (js("document.querySelectorAll('#mapChart .map-fly').length") or 0) >= 4)
        check("26 地图渐变填充已定义", js("!!document.getElementById('mapFill')") is True)

        # ---- 底部组件 ----
        check("27 实时事件流水 7 条", js("document.querySelectorAll('.feed-item').length") == 7)
        check("28 热点词云 24 个词", js("document.querySelectorAll('.word-item').length") == 24)
        check("29 热力格 90 个（5×18）", js("document.querySelectorAll('.heat-cell').length") == 90)

        # ---- 交互 ----
        js("document.getElementById('themeBtn').click()")
        time.sleep(0.4)
        check("30 主题切换为浅色（screen + html 同步）",
              js("document.getElementById('screen').dataset.theme") == "light" and
              js("document.documentElement.dataset.theme") == "light")
        js("document.getElementById('themeBtn').click()")
        time.sleep(0.4)
        check("31 主题切回深色", js("document.getElementById('screen').dataset.theme") == "dark")
        check("32 全屏按钮存在", js("!!document.getElementById('fullscreenBtn')") is True)

        before = js("Number(document.getElementById('screen').dataset.refreshCount)")
        time.sleep(2.6)
        after = js("Number(document.getElementById('screen').dataset.refreshCount)")
        check("33 数据持续自动刷新（revision 递增）", after > before, f"{before} -> {after}")

        js("""(function(){var hit=document.getElementById('lineHit');var r=hit.getBoundingClientRect();
              hit.onmousemove({clientX:r.left+r.width*0.55,clientY:r.top+r.height*0.5});})()""")
        time.sleep(0.2)
        check("34 折线图 hover 显示 tooltip",
              js("document.getElementById('tooltip').classList.contains('show')") is True and
              "今日实时" in (js("document.getElementById('tooltip').innerHTML") or ""))
        js("document.getElementById('lineHit').onmouseleave()")

        check("35 无 JavaScript 运行时错误", len(js_errors) == 0, js_errors[:3])

        ws.close()
    finally:
        edge.terminate()
        try:
            edge.wait(timeout=5)
        except Exception:
            edge.kill()
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except Exception:
                server_proc.kill()

    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n结果: {passed}/{total} 项通过")
    if passed != total:
        print("失败用例:")
        for name, ok, detail in results:
            if not ok:
                print(f"  - {name} {detail}")
        return 1
    print("全部端到端测试通过 ✓")
    return 0


if __name__ == "__main__":
    sys.exit(main())
