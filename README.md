# 包装方向标 · 翻折盖印试印台（Flask）

包装打样员核对纸包方向标的工具：在一张至多 **16×16 格**的纸上，
点击横/竖格缝、选择一侧翻面叠到另一侧（已有多层随之倒序），
折好后选择箭头方向、点击格子盖印——**只盖最上层朝上的一面**；
已盖箭头永久留在原纸格的某一面上，随翻折一起转动；
叠放时只显示最上层露在外面的印记；可逐道退折、换折法，
并可在「展开·正面 / 展开·反面」两个归正视图中核对印记落在哪一面、朝哪边
（两面都让**原纸上边朝上**，反面视图左右镜像归正）。

还支持**框选试裁**：在叠放图上框一个沿格缝的矩形，下刀裁透框内每层纸；
框内没纸、裁到任一面有印的原纸格（含藏印）、裁光、或展开余纸不能靠格边
连成一片，都会**整刀退回**并说明原因，纸面与折痕保持原样。裁后网格坐标照旧，
缺口标在叠放图与展开正反面；退折后缺口仍在，换折法和盖印都按剩余纸层处理；
可单独撤回末刀，裁后做过的翻折、退折和盖印都保留。

## 快速启动（Docker Compose，推荐）

```bash
docker compose up --build
# 浏览器打开 http://localhost:8000
```

`docker-compose.yml` 构建 `Dockerfile`（python:3.12-slim + Flask + gunicorn，
单 worker / 8 线程以保证进程内会话一致），映射 `8000:8000`，
带 `/api/health` 健康检查。停止：`docker compose down`。

> 本仓库的开发/验证环境本身没有 Docker 守护进程，因此 Compose 未能在该沙箱内
> 实际执行；已用与容器相同的启动命令 `gunicorn paperproof.server:app`
> （1 worker、8 threads、`0.0.0.0:8000`）在本机完整跑通全部 API 与浏览器流程，
> 详见 `docs/VERIFICATION.md`。

## 本地直接运行（无 Docker）

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=. python3 -m paperproof.server
# 打开 http://localhost:8000
```

也可以用 gunicorn（与容器一致）：

```bash
gunicorn --workers 1 --threads 8 --bind 0.0.0.0:8000 paperproof.server:app
```

页面 URL 支持 `?demo=1`：打开后自动播放「4×4 双折 → 四层盖印 → 两步展开 → 反面核对」
演示；也可以点右上角红色按钮手动播放同一剧本。

## 页面操作

1. **纸张规格**：输入行数/列数（1–16）或点 4×4 / 8×8 / 16×16 预设，「新建纸张」。
2. **选缝折叠**：在「叠放操作视图」点击琥珀色虚线格缝（热区按坐标裁决，
   横竖缝交点不会误选），折叠条中选择：
   - 横缝：`上侧 k 行 ↓ 向下叠` 或 `下侧 (H-k) 行 ↑ 向上叠`；
   - 竖缝：`左侧 k 列 → 向右叠` 或 `右侧 (W-k) 列 ← 向左叠`。
   被翻纸包中每个栈整体**倒序**、各层翻面（正↔反）、方向符号按反射变换，
   然后整包叠到目标栈上方。不等长折法（如 4 行在第 3 条横缝折上侧 3 行）
   会正确产生搭接与外伸，折后板尺寸沿折轴为 `max(k, 边长-k)`，始终为完整矩形。
3. **盖印**：在方向盘选 8 个方向之一（默认 ↑），点击叠放格。
   服务端解析该格栈顶 `stack[-1]`，把板坐标方向按该层朝向**反变换回原纸材料坐标**，
   把箭头记到 `(原始列, 原始行, 当前朝上物理面)` 上。
   同格可多次盖印（多枚箭头）；「清空印记」可重置。
4. **退折 / 换折法**：「↩ 退折一步」逐道回退；「全部展开」一次回退；
   历史列表每条有「退到此道前」。退折只恢复叠放几何快照，**不擦除印记**；
   回退后可点另一条缝尝试不同折法。
5. **展开核对**：切到「展开·正面」「展开·反面」（只读核对视图，不改变折叠状态）：
   - 正面：原纸第 1 行在上方，箭头方向即原纸正面方向；
   - 反面：同样原纸上边朝上，原纸左右与正面镜像，箭头按 `(-dx, dy)` 归正绘制；
   - 视图带行列坐标与「▲ 原纸上边（视图中朝上）」标注。
6. 悬停格子可读到该格层数、最上层对应的原始格与正/反面、可见箭头数。
7. **框选试裁**：点「✂ 框选裁切」进入裁切模式，在叠放图上**拖框**（或先后点击
   两个对角格）框一个沿格缝的矩形，确认条里点「下刀裁切」：
   - 裁透框内每层纸；缺口（深色虚线格标「缺」）留在叠放图与展开正反面，
     网格坐标不变；叠层中夹有被裁层的格子带右下角虚线角标；
   - 框内没纸、裁到任一面有印的原纸格（含折进叠层/背面的藏印）、裁光、
     展开余纸不能靠格边连成一片 → 整刀退回并说明原因，纸面与折痕保持原样；
   - 裁后可继续翻折、退折、盖印（都按剩余纸层处理，缺口随层移动）；
   - 「↩ 撤回末刀」单独撤销最近一次裁切，裁后做过的翻折、退折和盖印都保留。

## 实现结构

```
paperproof/
  engine.py          # 纯标准库几何引擎：Layer/PaperSession、折叠、盖印、裁切、payload、不变量自检
  demo.py            # 一键演示剧本（服务端 / 命令行 / 网页共用同一条引擎路径）
  server.py          # Flask 应用：SessionStore + JSON API + 页面路由 + /api/demo
  templates/index.html
  static/css/styles.css
  static/js/app.js   # 原生 JS + SVG 渲染、事件、演示播放（无前端依赖/CDN）
tests/test_engine.py # 28 个 unittest：手算小例子、不等折、演示剧本、裁切四类退回、
                     # 裁后换折法/撤刀、60 组随机折法 + 40 组随机折/盖/裁混合性质
scripts/demo_api.py  # 标准库 urllib 的端到端 HTTP 演示/断言（含裁切场景）
scripts/frontend_smoke.js  # jsdom 驱动真实 app.js 的 47 项交互冒烟（含裁切交互）
scripts/snapshot_svg.js     # 从真实渲染导出关键状态 SVG
Dockerfile / docker-compose.yml / requirements.txt
docs/                # 实测记录、测试输出、浏览器截图与 SVG 快照
```

### 几何模型要点

- 原纸材料坐标 `P=(px,py)`：`px` 沿原始列向右，`py` 沿原始行向下（朝原纸下边）；
  箭头方向以符号向量 `(dx,dy)` 永久保存在 `(c,r,face)`。
- 叠放板坐标 `B=(bx,by)`：屏幕向右/向下；`board[y][x]` 是自底向上的层栈。
- 每层记录 `(oc, orow, face, mx, my)`，其中 `B = (mx·Px, my·Py)`，
  折缝均为轴对齐 180° 翻面，故 `mx,my ∈ {+1,-1}`：
  - 横折：落点 `y' = 2k-1-y`，`my` 取反，`face` 翻转，移动栈 `reversed` 后上叠；
  - 竖折：落点 `x' = 2k-1-x`，`mx` 取反，其余对称。
- 盖印时用 `P = (mx·bx, my·by)`（符号矩阵逆为自身）把画面方向写回材料坐标。
- 反面归正视图固定 `B_screen = (-Px, Py)`，保证原纸上边朝上。
- 每次折前深拷贝板作为快照入历史；退折即恢复快照。任何时刻
  `Σ 栈层数 = rows×cols` 且每个原始格恰好出现一次（`assert_invariants`）。
- **裁切不删层**：`cuts` 记录栈保存每刀裁走的原纸格集合，层是否"已裁走"随时由
  `cut_map()` 派生。因此退折（恢复快照）后缺口仍在；撤回末刀只需弹出记录，
  裁后的翻折/退折/盖印天然保留；网格坐标与板结构始终不变。
  下刀前校验：框内没纸 → 裁到任一面有印的原纸格 → 裁光 → 展开余纸
  4-邻接连通性，任一不过都整刀退回（先校验后改动，状态必然原样）。

## HTTP API（JSON）

| 方法与路径 | 说明 |
| --- | --- |
| `GET /api/health` | 健康检查 |
| `POST /api/session` | `{rows,cols}` → `{sid,state}`（同时写 Cookie） |
| `POST /api/session/reset` | 重置（可带已有 `sid`） |
| `GET /api/state?sid=` | 取当前完整渲染状态 |
| `POST /api/fold` | `{sid,axis:"h"|"v",k,side}`；h: `top/bottom`，v: `left/right` |
| `POST /api/stamp` | `{sid,x,y,dir:[dx,dy]}`（八方向符号向量） |
| `POST /api/undo` | `{sid,steps?}` 逐道退折 |
| `POST /api/cut` | `{sid,x0,y0,x1,y1}` 沿格缝矩形试裁（板坐标闭区间）；四类校验不过整刀退回 400 |
| `POST /api/undo-cut` | `{sid}` 单独撤回末刀，裁后操作保留 |
| `POST /api/clear-marks` | 清空全部印记 |
| `POST /api/demo` | 服务端跑完整剧本，返回 6 帧 trace（每帧含 state） |

`sid` 可放在 JSON `sid` 字段、`X-Session-Id` 头或 `paperproof_sid` Cookie。
错误返回 HTTP 400 与 `{ok:false,error:"中文原因"}`。`GET /` 与 `GET /proof`
都返回试印页。

## 自检与实测

```bash
# 引擎单测（28 项，含 60 组随机折法 + 40 组随机折/盖/裁混合性质）
PYTHONPATH=/workspace python3 -m unittest discover -s tests -p 'test_*.py' -v

# 启动服务后，端到端 HTTP 演示（带断言，含裁切场景）
python3 scripts/demo_api.py http://127.0.0.1:8000

# 前端 jsdom 冒烟（需先 npm install jsdom）
NODE_PATH=/path/to/node_modules node scripts/frontend_smoke.js
```

实测结果与浏览器截图见 `docs/VERIFICATION.md`。

## 已知边界 / 未完成项

- 会话保存在单进程内存中；Compose 固定 1 worker。多副本/重启会丢会话
  （印记与折痕不持久化到磁盘/数据库）。
- 箭头为八方向符号箭头；未做任意角度、文字或多颜色印章。
- 折法限定为沿当前板整行/整列格缝、把整侧矩形翻面（与题目「点格缝选一侧」一致）；
  不支持斜折、局部折、折痕位置脱离整数格缝。
- 裁切限定为沿格缝的轴对齐矩形、裁透框内全部现存纸层；不支持斜线/异形刀模、
  不支持只裁部分层。撤刀按 LIFO 逐刀撤回（末刀优先）。
- 沙箱内无 Docker 守护进程，Compose 未在本机实际 `up`；已用 gunicorn 同命令验证。
