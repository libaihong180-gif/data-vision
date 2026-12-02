#!/usr/bin/env python3
"""生成 4 张真实截图（headless Edge + CDP，1920×1080）。

用法：
    python run.py                       # 另开终端先启动服务
    python docs/capture_screenshots.py

依赖：websocket-client（pip install websocket-client），系统自带 Microsoft Edge。
"""
import base64
import json
import os
import subprocess
import tempfile
import time
import urllib.request

import websocket

URL = "http://127.0.0.1:18103/"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
PORT = 9344
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "screenshots")


def cdp_http(path):
    with urllib.request.urlopen(f"http://127.0.0.1:{PORT}{path}", timeout=5) as r:
        return json.loads(r.read().decode())


def main():
    os.makedirs(OUT, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="dv_shot_")
    proc = subprocess.Popen(
        [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox",
         f"--remote-debugging-port={PORT}", "--remote-allow-origins=*",
         "--user-data-dir=" + profile, "--window-size=1920,1080",
         "--hide-scrollbars", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        tabs = None
        for _ in range(50):
            try:
                tabs = cdp_http("/json/list")
                if tabs:
                    break
            except Exception:
                time.sleep(0.3)
        if not tabs:
            raise RuntimeError("无法连接 Edge CDP，请检查 Edge 路径与端口")

        ws = websocket.create_connection(
            next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page"),
            timeout=30,
        )
        seq = [0]

        def cmd(method, params=None):
            seq[0] += 1
            mid = seq[0]
            ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
            while True:
                msg = json.loads(ws.recv())
                if msg.get("id") == mid:
                    if "error" in msg:
                        raise RuntimeError(f"CDP {method} 失败: {msg['error']}")
                    return msg.get("result", {})

        def js(expr):
            r = cmd("Runtime.evaluate", {
                "expression": expr, "returnByValue": True, "awaitPromise": True,
            })
            if "exceptionDetails" in r:
                raise RuntimeError(f"JS 执行失败: {expr} -> {r['exceptionDetails']}")
            return r.get("result", {}).get("value")

        def shot(name, clip=None):
            params = {"format": "png", "captureBeyondViewport": False}
            if clip:
                params["clip"] = dict(clip, scale=1)
            data = base64.b64decode(cmd("Page.captureScreenshot", params)["data"])
            path = os.path.join(OUT, name)
            with open(path, "wb") as f:
                f.write(data)
            print(f"  [OK] {name}  {len(data):,} bytes")

        cmd("Page.enable")
        cmd("Runtime.enable")
        # 固定 1920×1080 视口，确保截图分辨率准确
        cmd("Emulation.setDeviceMetricsOverride", {
            "width": 1920, "height": 1080, "deviceScaleFactor": 1, "mobile": False,
        })
        cmd("Page.navigate", {"url": URL})

        # 等待首屏数据渲染
        for _ in range(50):
            try:
                if js("document.getElementById('screen') && document.getElementById('screen').dataset.ready === '1'"):
                    break
            except Exception:
                pass
            time.sleep(0.2)
        time.sleep(1.6)

        # 1. 深色科技风全景
        print("[1/4] 深色大屏全景")
        shot("01-dark-overview.png")

        # 2. 浅色商务风
        print("[2/4] 浅色主题")
        js("document.getElementById('themeBtn').click()")
        time.sleep(1.4)
        shot("02-light-theme.png")

        # 3. 图表细节（切回深色，截取主图表区，hover 柱状图）
        print("[3/4] 图表细节")
        js("document.getElementById('themeBtn').click()")
        time.sleep(1.2)
        js("""(function(){
            var r = document.getElementById('barChart').getBoundingClientRect();
            var e = document.createEvent('MouseEvents');
            e.initMouseEvent('mousemove', true, true, window, 0,
                r.left + r.width * 0.55, r.top + r.height * 0.5, false, false, false, false, 0, null);
            document.getElementById('barChart').dispatchEvent(e);
        })()""")
        time.sleep(0.5)
        shot("03-chart-detail.png", clip={"x": 28, "y": 214, "width": 1864, "height": 620})

        # 4. 交互态（折线图 hover tooltip + 数字滚动中的全屏画面）
        print("[4/4] 交互态")
        js("""(function(){
            var hit = document.getElementById('lineHit');
            var r = hit.getBoundingClientRect();
            hit.onmousemove({clientX: r.left + r.width * 0.62, clientY: r.top + r.height * 0.5});
        })()""")
        time.sleep(0.35)
        shot("04-interaction.png")

        ws.close()
        print("截图完成，输出目录:", OUT)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
