#!/usr/bin/env python3
"""端到端 HTTP 演示脚本：对正在运行的 Flask 服务走完整流程并打印核对结果。

用法：
    # 先启动服务（任选其一）：
    PYTHONPATH=/workspace:/tmp/pylibs python3 -m paperproof.server
    # 或 docker compose up --build
    python3 scripts/demo_api.py [BASE_URL]

脚本只使用标准库（urllib），不依赖 requests。
"""

import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000"


def call(method: str, path: str, payload=None):
    url = BASE + path
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                return resp.status, json.loads(raw)
            except json.JSONDecodeError:
                return resp.status, {"raw": raw}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            return exc.code, json.loads(body)
        except json.JSONDecodeError:
            return exc.code, {"raw": body}


def dir_name(d):
    table = {(0, -1): "上", (1, -1): "右上", (1, 0): "右", (1, 1): "右下",
             (0, 1): "下", (-1, 1): "左下", (-1, 0): "左", (-1, -1): "左上"}
    return table.get((d[0], d[1]), str(d))


def main() -> int:
    failures = []

    status, health = call("GET", "/api/health")
    print(f"[health] HTTP {status} -> {health}")
    if status != 200 or not health.get("ok"):
        print("!! 服务不可用，请先启动 Flask / Docker Compose")
        return 2

    status, created = call("POST", "/api/session", {"rows": 4, "cols": 4})
    assert status == 200 and created.get("ok"), created
    sid = created["sid"]
    state = created["state"]
    print(f"[session] sid={sid} 初始板 {state['board']['w']}x{state['board']['h']}")

    steps = [
        ("/api/fold", {"axis": "h", "k": 2, "side": "top"}, "第一道横折：上半向下"),
        ("/api/fold", {"axis": "v", "k": 2, "side": "left"}, "第二道竖折：左半向右"),
    ]
    for i, (path, body, desc) in enumerate(steps):
        body["sid"] = sid
        status, resp = call("POST", path, body)
        assert status == 200 and resp.get("ok"), resp
        st = resp["state"]
        depths = [c["depth"] for c in st["board"]["cells"]]
        print(f"[fold] {desc} -> HTTP {status}，板 {st['board']['w']}x{st['board']['h']}，"
              f"各格层数 {depths}")
        expected = [2] * (st["board"]["w"] * st["board"]["h"]) if i == 0 else [4, 4, 4, 4]
        if sorted(depths) != sorted(expected):
            failures.append(f"第 {i + 1} 道折后层数不符，期望 {expected}，实际 {depths}")

    status, resp = call("POST", "/api/stamp",
                        {"sid": sid, "x": 0, "y": 0, "dir": [0, -1]})
    assert status == 200 and resp.get("ok"), resp
    stamp = resp["stamp"]
    print(f"[stamp] 叠放格(1,1) 盖 ↑ -> {json.dumps(stamp, ensure_ascii=False)}")
    if stamp["face"] not in ("F", "B"):
        failures.append("盖印返回缺少 face")

    status, resp = call("POST", "/api/undo", {"sid": sid, "steps": 1})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    print(f"[undo 1] 退回 {resp['undone']} 道，板 {st['board']['w']}x{st['board']['h']}，"
          f"剩余折痕 {st['fold_count']}，印记 {st['mark_count']} 枚")
    if (st["board"]["w"], st["board"]["h"]) != (4, 2):
        failures.append("退竖折后应为 4x2")

    status, resp = call("POST", "/api/undo", {"sid": sid, "steps": 1})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    print(f"[undo 2] 退回 {resp['undone']} 道，板 {st['board']['w']}x{st['board']['h']}，"
          f"剩余折痕 {st['fold_count']}，印记 {st['mark_count']} 枚")
    if (st["board"]["w"], st["board"]["h"]) != (4, 4) or st["fold_count"] != 0:
        failures.append("全部退折后应为 4x4 且无折痕")
    if st["mark_count"] != 1:
        failures.append("退折后印记必须保留")

    pc = stamp["paper_cell"]
    view_name = "back" if stamp["face"] == "B" else "front"
    view = st["unfolded"][view_name]
    cell = next(c for c in view["cells"] if c["c"] == pc["c"] and c["r"] == pc["r"])
    arrow = cell["arrows"][-1]
    print(f"[unfold] 展开{('反面' if view_name == 'back' else '正面')}：印记位于原纸 "
          f"第 {pc['r'] + 1} 行、第 {pc['c'] + 1} 列（{stamp['face']} 面），"
          f"原纸上边归正后箭头朝『{dir_name(arrow['dir'])}』 dir={arrow['dir']}")

    # 错误路径核对
    status, bad = call("POST", "/api/fold",
                       {"sid": sid, "axis": "h", "k": 9, "side": "top"})
    print(f"[error-case] 非法缝位 -> HTTP {status} {bad.get('error')}")
    if status != 400:
        failures.append("非法 fold 应返回 400")

    status, page = call("GET", "/")
    page_html = page.get("raw", "") if isinstance(page, dict) else ""
    has_app = "包装方向标" in page_html and "/static/js/app.js" in page_html
    print(f"[page] GET / -> HTTP {status}, HTML {len(page_html)} 字节，试印页内容={'有' if has_app else '缺失'}")
    if status != 200 or not has_app:
        failures.append("首页 HTML 未正确返回试印页")

    # 服务端一键演示接口
    status, demo = call("POST", "/api/demo", {"rows": 4, "cols": 4})
    if status == 200 and demo.get("ok"):
        print(f"[demo-api] /api/demo 返回 {len(demo['trace'])} 帧轨迹，"
              f"终态印记 {demo['state']['mark_count']} 枚，sid={demo['sid'][:8]}")
    else:
        failures.append(f"/api/demo 失败：{demo}")

    # ==================== 裁切场景：藏印拒裁 → 合法裁 → 裁后换折法 → 撤刀 ====================
    print("── 裁切场景 ──")
    status, created = call("POST", "/api/session", {"rows": 4, "cols": 4})
    assert status == 200 and created.get("ok"), created
    sid = created["sid"]

    # 1) 平铺时在 (1,1) 盖 ↑（落在原纸第 1 行第 1 列正面）
    status, resp = call("POST", "/api/stamp", {"sid": sid, "x": 0, "y": 0, "dir": [0, -1]})
    assert status == 200 and resp.get("ok"), resp
    print(f"[stamp] 平铺盖 ↑ -> 原纸第 1 行第 1 列 {resp['stamp']['face']} 面")

    # 2) 横折 k=2 上半向下：该印被折进板 (1,2) 栈底、正面朝下（藏印）
    status, resp = call("POST", "/api/fold", {"sid": sid, "axis": "h", "k": 2, "side": "top"})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    cell01 = next(c for c in st["board"]["cells"] if c["x"] == 0 and c["y"] == 1)
    if cell01["arrows"]:
        failures.append("藏印场景：板 (1,2) 面上不应看见箭头")
    print(f"[fold] 横折后板 4x2，板格(1,2) 层数 {cell01['depth']}、面上无印（印已藏入叠层）")

    # 3) 会伤到藏印的裁切：框住板 (1,2)-(2,2)，必须整刀退回
    status, resp = call("POST", "/api/cut", {"sid": sid, "x0": 0, "y0": 1, "x1": 1, "y1": 1})
    print(f"[cut 藏印] HTTP {status} -> {resp.get('error')}")
    if status != 400 or "印记" not in resp.get("error", ""):
        failures.append("裁到藏印应 400 整刀退回并说明印记原因")
    status, resp = call("GET", f"/api/state?sid={sid}")
    st = resp["state"]
    if st["cut_count"] != 0 or st["mark_count"] != 1 or (st["board"]["w"], st["board"]["h"]) != (4, 2):
        failures.append("藏印拒裁后纸面/折痕应保持原样")
    else:
        print("[cut 藏印] 整刀退回后状态原样：0 刀、1 印、板仍 4x2")

    # 4) 合法裁切：框板 (1,1)-(2,1)，裁透 2 格 × 2 层 = 4 格原纸
    status, resp = call("POST", "/api/cut", {"sid": sid, "x0": 0, "y0": 0, "x1": 1, "y1": 0})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    cut_info = resp["cut"]
    print(f"[cut] {cut_info['label']}")
    by_xy = {(c["x"], c["y"]): c for c in st["board"]["cells"]}
    if not (by_xy[(0, 0)]["gone"] and by_xy[(1, 0)]["gone"]):
        failures.append("裁切后叠放图应标出缺口")
    if (st["board"]["w"], st["board"]["h"]) != (4, 2):
        failures.append("裁切后网格坐标应照旧（板仍 4x2）")
    if st["cut_cells"] != 4 or st["remaining_cells"] != 12:
        failures.append(f"裁切计数不符：{st['cut_cells']}/{st['remaining_cells']}")
    front = {(c["c"], c["r"]): c for c in st["unfolded"]["front"]["cells"]}
    back = {(c["c"], c["r"]): c for c in st["unfolded"]["back"]["cells"]}
    if not (front[(0, 1)]["cut"] and front[(0, 2)]["cut"] and back[(1, 1)]["cut"]):
        failures.append("展开正反面应标出缺口")
    print(f"[cut] 缺口已标出：叠放图 2 格、展开正反面各 4 格；余纸 {st['remaining_cells']} 格，坐标照旧")

    # 5) 框内没纸：同一范围再裁 → 整刀退回
    status, resp = call("POST", "/api/cut", {"sid": sid, "x0": 0, "y0": 0, "x1": 1, "y1": 0})
    print(f"[cut 空框] HTTP {status} -> {resp.get('error')}")
    if status != 400 or "框内没有纸" not in resp.get("error", ""):
        failures.append("重复裁同一范围应 400（框内没有纸）")

    # 6) 裁后换折法：竖缝 k=2 左侧向右 → 2×2；盖印按剩余纸层
    status, resp = call("POST", "/api/fold", {"sid": sid, "axis": "v", "k": 2, "side": "left"})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    by_xy = {(c["x"], c["y"]): c for c in st["board"]["cells"]}
    depths = [by_xy[(x, y)]["depth"] for y in range(2) for x in range(2)]
    print(f"[fold 裁后] 竖折后板 2x2，各格现存层数 {depths}（上排含被裁层）")
    if depths != [2, 2, 4, 4]:
        failures.append(f"裁后换折法层数不符，期望 [2,2,4,4]，实际 {depths}")
    status, resp = call("POST", "/api/stamp", {"sid": sid, "x": 0, "y": 0, "dir": [0, -1]})
    assert status == 200 and resp.get("ok"), resp
    st2 = resp["stamp"]
    print(f"[stamp 裁后] 盖在剩余纸层 -> 原纸第 {st2['paper_cell']['r']+1} 行第 "
          f"{st2['paper_cell']['c']+1} 列 {st2['face']} 面（该格现存 {st2['depth']} 层）")
    if st2["paper_cell"] != {"c": 2, "r": 1} or st2["face"] != "B" or st2["depth"] != 2:
        failures.append("裁后盖印应落在最上层现存纸 (c2,r1) B 面、depth 2")

    # 7) 退折后缺口还在
    status, resp = call("POST", "/api/undo", {"sid": sid, "steps": 1})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    by_xy = {(c["x"], c["y"]): c for c in st["board"]["cells"]}
    if not (by_xy[(0, 0)]["gone"] and by_xy[(1, 0)]["gone"]):
        failures.append("退折后缺口应仍在")
    else:
        print("[undo] 退掉竖折后缺口仍在板 (1,1)-(2,1)，印记 2 枚保留")

    # 8) 单独撤回末刀：裁后做过的翻折、退折、盖印都保留
    status, resp = call("POST", "/api/undo-cut", {"sid": sid})
    assert status == 200 and resp.get("ok"), resp
    st = resp["state"]
    print(f"[undo-cut] 撤回末刀（第 {resp['undone_cut']['seq']} 刀）")
    by_xy = {(c["x"], c["y"]): c for c in st["board"]["cells"]}
    if st["cut_count"] != 0 or any(c["gone"] for c in by_xy.values()):
        failures.append("撤刀后不应再有缺口")
    if st["fold_count"] != 1 or st["mark_count"] != 2:
        failures.append(f"撤刀后折痕/印记应保留（折 {st['fold_count']}、印 {st['mark_count']}）")
    if sum(c["depth"] for c in st["board"]["cells"]) != 16:
        failures.append("撤刀后 16 层纸应全部回到板上")
    print(f"[undo-cut] 裁后操作保留：折痕 {st['fold_count']} 道、印记 {st['mark_count']} 枚、"
          f"纸层 {sum(c['depth'] for c in st['board']['cells'])} 层")

    # 9) 再撤一刀应 400；全部退折后 16 格完整
    status, resp = call("POST", "/api/undo-cut", {"sid": sid})
    if status != 400:
        failures.append("没有裁切时撤刀应 400")
    status, resp = call("POST", "/api/undo", {"sid": sid, "steps": 1})
    st = resp["state"]
    if (st["board"]["w"], st["board"]["h"]) != (4, 4) or st["remaining_cells"] != 16 or st["mark_count"] != 2:
        failures.append("全部退折后应恢复 4x4、16 格、2 印")
    print(f"[undo] 全部展开：板 4x4，余纸 {st['remaining_cells']} 格，印记 {st['mark_count']} 枚")

    # 10) 裁光与不连通（独立小会话）
    status, created = call("POST", "/api/session", {"rows": 1, "cols": 1})
    sid1 = created["sid"]
    status, resp = call("POST", "/api/cut", {"sid": sid1, "x0": 0, "y0": 0, "x1": 0, "y1": 0})
    print(f"[cut 裁光] HTTP {status} -> {resp.get('error')}")
    if status != 400 or "裁光" not in resp.get("error", ""):
        failures.append("1x1 裁唯一格应 400（裁光）")
    status, created = call("POST", "/api/session", {"rows": 4, "cols": 4})
    sid4 = created["sid"]
    status, resp = call("POST", "/api/cut", {"sid": sid4, "x0": 0, "y0": 1, "x1": 3, "y1": 1})
    print(f"[cut 不连通] HTTP {status} -> {resp.get('error')}")
    if status != 400 or "连成一片" not in resp.get("error", ""):
        failures.append("裁整行使余纸分片应 400（连成一片）")

    print()
    if failures:
        print("RESULT: FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("RESULT: PASS —— 多层盖印、逐道展开、正反面定位朝向、框选裁切（藏印拒裁/裁后换折法/撤刀）全部符合预期")
    return 0


if __name__ == "__main__":
    sys.exit(main())
