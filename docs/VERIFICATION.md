# 完工核对与实测报告

日期：2026-12-02　环境：Debian 12 容器（Python 3.11，Node 22；本机无 Docker CLI/守护进程）

本轮新增：**框选试裁**（沿格缝矩形、裁透框内每层纸、四类整刀退回、缺口三视图标注、
裁后换折法/盖印按剩余纸层、单独撤回末刀）。原有翻折/盖印/退折能力全部回归通过。

## 1. 核对范围

- 核心几何引擎 `paperproof/engine.py`（纯标准库）：折叠反射、层栈倒序、
  面别翻转、方向换算、永久印记、快照退折、**裁切记录栈与 cut_map 派生、
  四类裁切校验（没纸/伤印/裁光/不连通）、LIFO 撤刀**、不变量。
- Flask 服务 `paperproof/server.py`：会话、JSON API、页面、`/api/demo`、
  **`/api/cut`、`/api/undo-cut`**。
- 前端 `paperproof/static/js/app.js` + `styles.css` + `templates/index.html`：
  SVG 网格、格缝选缝、八方向盖印、三视图、退折、一键演示、
  **裁切模式（拖框/两角点选、确认条、缺口与夹层角标渲染、裁切列表、撤刀）**。
- 部署：`Dockerfile`、`docker-compose.yml`、`requirements.txt`（本轮未改动）。

## 2. 裁切功能设计要点

- **裁切不删层**：`PaperSession.cuts` 是 CutRecord 栈，每刀记录被裁走的原纸格
  集合；层是否"已裁走"随时由 `cut_map()` 派生。因此：
  - 退折（恢复几何快照）后缺口仍在——快照不含裁切状态，裁切状态独立于板；
  - 撤回末刀 = 弹出末刀记录，被裁层立刻"回到"当前折叠位置，
    裁后做过的翻折、退折、盖印全部保留；
  - 网格坐标与板结构永不被裁切改变（坐标照旧）。
- **先校验后改动**：四类退回（框内没纸 → 裁到任一面有印的原纸格（含藏在叠层
  底部/背面的印）→ 裁光 → 展开余纸 4-邻接不连通）全部在改动前判定，
  拒绝时抛出中文原因，纸面与折痕必然保持原样。
- 盖印/换折法按剩余纸层处理：盖印落在栈内最上层**现存**纸；被裁层随折叠
  一起变换位置（叠放图上以「缺口格」或「夹层角标」标出）。

## 3. 自动化测试结果（全部通过）

### 3.1 引擎单元测试：28/28 OK

命令：`PYTHONPATH=/workspace python3 -m unittest discover -s tests -p 'test_*.py' -v`
完整输出：[`test_run.txt`](test_run.txt)。在上一轮 15 项（折叠/盖印/退折/随机性质）
基础上新增 13 项裁切测试：

- 缺口三视图标注与坐标照旧：裁后板尺寸不变、缺口格 `gone/depth=0/top=null`、
  展开正反面同坐标 `cut=true`、`cut_cells/remaining_cells` 计数正确；
- 四类整刀退回逐一断言中文原因且状态原样：框内没纸（重复裁同一范围）、
  裁到藏印（印记被折进叠层底部后裁其位置）、裁光（1×1/1×2）、
  不连通（裁整行使余纸分片）、非法矩形（越界/倒序/非整数边）；
- 裁后换折法 + 盖印按剩余纸层：4×4 横折后裁板 (0,0)-(1,0)，再竖折，
  上排格 2 现存 + 2 已裁；盖印落在最上层现存纸 (c2,r1) B 面、depth=2；
- 单独撤回末刀：裁后做过的竖折与盖印保留（折痕数、印记数、层位不变），
  缺口消失、16 层回板；多刀 LIFO（只能先撤末刀）；空裁切撤刀报错；
- 退折后缺口还在：裁 → 两道折 → 全部退折，缺口仍在原坐标标出；
- 40 组随机「折/盖/裁/退」混合（固定种子 20261203）：每步 `assert_invariants`
  （含新不变量：被裁格无印记、余纸非空且连通），逐刀撤完无缺口、
  逐道退完平铺、印记全保留。

### 3.2 HTTP 端到端：RESULT: PASS

脚本 [`../scripts/demo_api.py`](../scripts/demo_api.py)（标准库 urllib，带断言），
对 **gunicorn 同容器命令**（1 worker、8 threads、`paperproof.server:app`、
`0.0.0.0:8000`）运行，输出见 [`api_demo_run.txt`](api_demo_run.txt)。裁切场景实测：

```
[stamp] 平铺盖 ↑ -> 原纸第 1 行第 1 列 F 面
[fold] 横折后板 4x2，板格(1,2) 层数 2、面上无印（印已藏入叠层）
[cut 藏印] HTTP 400 -> 这一刀会裁到带印记的原纸格（第 1 行第 1 列，
        含藏在叠层里/背面的印），为保护印迹整刀退回，纸面与折痕保持原样
[cut 藏印] 整刀退回后状态原样：0 刀、1 印、板仍 4x2
[cut] 第 1 刀：叠放板列 1~2、行 1~1（板 4×2），裁透框内每层纸，共裁走 4 格原纸
[cut] 缺口已标出：叠放图 2 格、展开正反面各 4 格；余纸 12 格，坐标照旧
[cut 空框] HTTP 400 -> 框内没有纸可裁：该范围各格的纸层已被裁走，整刀退回
[fold 裁后] 竖折后板 2x2，各格现存层数 [2, 2, 4, 4]（上排含被裁层）
[stamp 裁后] 盖在剩余纸层 -> 原纸第 2 行第 3 列 B 面（该格现存 2 层）
[undo] 退掉竖折后缺口仍在板 (1,1)-(2,1)，印记 2 枚保留
[undo-cut] 撤回末刀（第 1 刀）
[undo-cut] 裁后操作保留：折痕 1 道、印记 2 枚、纸层 16 层
[undo] 全部展开：板 4x4，余纸 16 格，印记 2 枚
[cut 裁光] HTTP 400 -> 这一刀会把纸裁光：框内已是全部余纸，整刀退回
[cut 不连通] HTTP 400 -> 裁切后展开的余纸不能靠格边连成一片（会散成几块），整刀退回
RESULT: PASS
```

### 3.3 前端交互冒烟（jsdom + 真实 app.js + 真实 Flask）：47/47 PASS

[`../scripts/frontend_smoke.js`](../scripts/frontend_smoke.js) 输出
[`frontend_smoke_run.txt`](frontend_smoke_run.txt)。在上一轮 26 项基础上新增 21 项
裁切交互：裁切模式切换（缝热区关闭/按钮高亮/撤刀禁用态）、两角点选出框、
确认条范围文案、藏印拒裁（日志原因、计数不变、框选保留、可取消）、
合法裁切（缺口渲染、余纸计数、裁切记录入列表、撤刀可用）、展开正面缺口、
裁后换折法（夹层角标随层移动）、撤刀（缺口消失、余纸 16、折痕保留）、
全部展开复原。

### 3.4 真实 Chromium 浏览器核对：18/18，0 控制台错误

沙箱无浏览器与 Docker；本轮下载 Playwright Chromium headless shell，
并用 `apt-get download` 取齐 17 个运行库 `.deb` 与文泉驿正黑 CJK 字体解包到
`/tmp`（`LD_LIBRARY_PATH` 加载，不污染系统）。真实 headless Chromium 159
跑[` /tmp/brewtest/browser_cut_test.js`](../docs/playwright_run.txt)同构流程：
**真实鼠标拖框**（pointerdown/move/up 坐标级）、藏印拒裁 toast、合法裁切、
展开正面缺口、裁后换折法夹层角标、撤刀、移动端 390px 视口。
输出 [`playwright_run.txt`](playwright_run.txt)：`浏览器核对：18/18 通过，控制台/页面错误：无`。

截图（本目录）：

| 文件 | 状态 |
| --- | --- |
| `shot-6-cut-drag-frame.png` | 裁切模式拖框：红色虚线框 + 下刀确认条（列 1~2、行 2~2） |
| `shot-7-cut-rejected-hidden-stamp.png` | **藏印拒裁**：toast 说明「裁到带印记的原纸格（第 1 行第 1 列，含藏在叠层里/背面的印）」，框选保留、计数 0 |
| `shot-8-cut-holes-stack.png` | 裁切成功：叠放图 2 格缺口（深色虚线 + 「缺」），侧栏「1 刀已裁 · 余纸 12 格」 |
| `shot-9-unfolded-front-holes.png` | 展开正面：4 格缺口标「缺」、坐标照旧、第 1 行第 1 列印记完好 |
| `shot-10-cut-refold-buried.png` | 裁后换折法：竖折后 2×2，被裁层随折移动（上排 ×2 + 夹层角标） |
| `shot-11-cut-undone.png` | 撤回末刀：缺口消失、全部 ×4、两道折痕保留 |
| `shot-12-mobile-cutmode.png` | 390px 移动端裁切模式 |

另有 jsdom 导出的 SVG 快照 `snapshot-6-cut-frame.svg`（框选）、
`snapshot-7-cut-holes-stack.svg`（叠放缺口）、`snapshot-8-cut-holes-front.svg`
（展开正面缺口）。

过程中发现并修正了 2 个测试侧问题（非产品缺陷）：

1. jsdom 冒烟对「折后缺口」的期望写错：被裁行折下后与未裁行合并，
   格子是「1 层现存 + 1 层已裁」而非全缺口——据此为「叠层夹有被裁层」
   补了右下角虚线角标（`.cut-buried`）与图例，让裁切痕迹在叠放图始终可见。
2. 浏览器脚本把缝点击放在横竖缝**交点**上，浮点换算使坐标裁决偏向竖缝；
   改为点击缝的非交点位置（与上一轮 Playwright 脚本做法一致）。

## 4. Docker Compose 状态（如实说明）

- 本沙箱内**没有 docker / podman / nerdctl 二进制，也没有 `/var/run/docker.sock`**，
  因此无法在此实际执行 `docker compose up --build`；未伪造该结果。
- `Dockerfile` / `docker-compose.yml` 本轮无需改动：裁切功能全部在
  `paperproof` 包内（引擎 + Flask 路由 + 静态资源），容器启动命令不变。
- 已用与 Dockerfile `CMD` 等价的 gunicorn 命令（1 worker、8 threads、
  `paperproof.server:app`、`0.0.0.0:8000`）启动并通过全部 HTTP + jsdom +
  真实 Chromium 验证。在具备 Docker 的环境执行 `docker compose up --build`
  即可复现 `http://localhost:8000` 试印页。

## 5. 上一轮结论复核

上一轮（折叠/盖印/退折）全部测试在本轮代码上回归通过：28 项引擎单测含原有
15 项、47 项前端冒烟含原有 26 项、HTTP 端到端原有段落（多层盖印、逐道展开、
正反面定位朝向、非法缝位 400、`/api/demo` 6 帧）全部 PASS。
剧本几何的独立手算核对结论不变，见 git 历史中上一版 VERIFICATION.md。

## 6. 未完成项 / 已知限制

1. 未在本沙箱真正运行 `docker compose`（缺容器运行时）；Compose 文件沿用
   上一轮校验过的配置，容器内构建与启动需在有 Docker 的环境确认
   （命令与 gunicorn 实测路径一致，风险低）。
2. 会话与折痕/印记/裁切记录只存进程内存，Compose 固定 1 worker；
   服务重启或多副本不保留。
3. 裁切限定为沿格缝的轴对齐矩形、裁透框内全部现存纸层；不支持斜线/异形刀模、
   不支持只裁部分层。撤刀按 LIFO 逐刀撤回（末刀优先），无重做。
4. 方向支持八方向符号箭头，不支持任意角度/自定义图形/多色印章。
5. 折叠限定为当前板的整行/整列格缝、整侧矩形 180° 翻面；不支持斜折或局部自由折。
6. 前端自动化依赖 jsdom/Playwright（验证用，不在运行时依赖中）；
   运行时前端零依赖、无 CDN，容器镜像只装 Python 依赖。
