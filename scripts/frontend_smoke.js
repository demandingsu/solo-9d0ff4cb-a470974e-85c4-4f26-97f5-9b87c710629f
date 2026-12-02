/* 前端冒烟测试：用 jsdom 加载真实 index.html + app.js，
 * 对正在运行的 Flask 服务模拟「选缝 → 折叠 → 盖印 → 退折 → 切反面 →
 * 框选裁切（藏印拒裁/合法裁/裁后换折法/撤刀）→ 一键演示」。
 *
 * 运行（需先 npm install jsdom，或指定 NODE_PATH）：
 *   NODE_PATH=/tmp/jsdomtest/node_modules node scripts/frontend_smoke.js
 * 可选环境变量 BASE_URL（默认 http://127.0.0.1:8000）。
 */
const fs = require("fs");
const path = require("path");
const { JSDOM } = require("jsdom");

const ROOT = path.resolve(__dirname, "..");
const BASE = process.env.BASE_URL || "http://127.0.0.1:8000";
const results = [];
function check(name, cond, extra) {
  results.push({ name, ok: !!cond, extra: extra || "" });
  console.log(`${cond ? "PASS" : "FAIL"}  ${name}${extra ? "  :: " + extra : ""}`);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function waitFor(fn, timeout = 8000, label) {
  const t0 = Date.now();
  let lastErr;
  while (Date.now() - t0 < timeout) {
    try {
      const v = fn();
      if (v) return v;
    } catch (e) { lastErr = e; }
    await sleep(60);
  }
  throw new Error("waitFor timeout: " + (label || "") + (lastErr ? " / " + lastErr.message : ""));
}

(async () => {
  const html = fs.readFileSync(path.join(ROOT, "paperproof", "templates", "index.html"), "utf8");
  const appJs = fs.readFileSync(path.join(ROOT, "paperproof", "static", "js", "app.js"), "utf8");

  const dom = new JSDOM(html, {
    url: BASE + "/",
    runScripts: "outside-only",
    pretendToBeVisual: true,
  });
  const { window } = dom;
  // jsdom 不提供 fetch，桥接到 Node 22 全局 fetch（指向真实 Flask）
  window.fetch = (url, opts) => fetch(new URL(url, BASE).toString(), opts);
  window.confirm = () => true;

  const doc = window.document;
  const svg = doc.getElementById("boardSvg");

  // 执行真实前端脚本
  window.eval(appJs);

  // 1) 初始 4×4 渲染
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 224", 8000, "initial render");
  check("初始 viewBox 为 4×4 格 (224x224)", svg.getAttribute("viewBox") === "0 0 224 224");
  check("初始 16 个格子热区", svg.querySelectorAll(".cell-hit").length === 16,
        String(svg.querySelectorAll(".cell-hit").length));
  check("初始 6 条格缝热区", svg.querySelectorAll(".seam-hit").length === 6,
        String(svg.querySelectorAll(".seam-hit").length));
  check("连接状态变 ok", doc.getElementById("connDot").dataset.state === "ok",
        doc.getElementById("connText").textContent);

  function click(el) {
    el.dispatchEvent(new window.MouseEvent("click", { bubbles: true, cancelable: true }));
  }
  function seam(axis, k) {
    return svg.querySelector(`[data-kind="seam"][data-axis="${axis}"][data-k="${k}"]`);
  }
  function cell(x, y) {
    return svg.querySelector(`[data-kind="cell"][data-x="${x}"][data-y="${y}"]`);
  }

  // 2) 选横缝 k=2 → 折叠上半向下
  click(seam("h", 2));
  await waitFor(() => !doc.getElementById("foldBar").hidden, 2000, "fold bar shown");
  check("选中横缝后出现翻侧选择条", !doc.getElementById("foldBar").hidden);
  check("横折 A 按钮对应 top 侧", doc.getElementById("foldChoiceA").dataset.side === "top");
  click(doc.getElementById("foldChoiceA"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 112", 8000, "after h fold");
  check("横折后板为 4×2 (viewBox 224x112)", svg.getAttribute("viewBox") === "0 0 224 112");
  check("横折后格缝热区 4 条", svg.querySelectorAll(".seam-hit").length === 4,
        String(svg.querySelectorAll(".seam-hit").length));
  check("横折后出现 8 个 ×2 层数徽标", svg.querySelectorAll(".depth-badge").length === 8,
        String(svg.querySelectorAll(".depth-badge").length));
  check("横折后 8 个格角标为反面朝上", svg.querySelectorAll(".face-chip text")[0]
        .textContent === "反");

  // 3) 选竖缝 k=2 → 左半向右
  click(seam("v", 2));
  await waitFor(() => doc.getElementById("foldChoiceA").dataset.side === "left", 2000, "v choice");
  click(doc.getElementById("foldChoiceA"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 112 112", 8000, "after v fold");
  check("竖折后板为 2×2 (viewBox 112x112)", svg.getAttribute("viewBox") === "0 0 112 112");
  check("双折后 4 个 ×4 层数徽标",
    Array.from(svg.querySelectorAll(".depth-badge text")).every((t) => t.textContent === "×4"),
    Array.from(svg.querySelectorAll(".depth-badge text")).map((t) => t.textContent).join(","));

  // 4) 默认方向 ↑，点击 (0,0) 盖印
  click(cell(0, 0));
  await waitFor(() => doc.getElementById("markCount").textContent === "1", 8000, "stamp");
  check("盖印后印记计数为 1", doc.getElementById("markCount").textContent === "1");
  check("叠放 SVG 中绘制了红色箭头", svg.querySelectorAll('path[fill="#d43d2a"]').length === 1);
  const logText = doc.getElementById("logList").textContent;
  check("操作记录写出盖印定位（原纸第 3 行第 2 列反面）",
        logText.includes("原纸第 3 行第 2 列的反面"), logText.split("\n").pop());

  // 5) 退折两步
  click(doc.getElementById("btnUndo"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 112", 8000, "undo 1");
  check("退第一道（竖折）后回到 4×2", svg.getAttribute("viewBox") === "0 0 224 112");
  click(doc.getElementById("btnUndo"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 224", 8000, "undo 2");
  check("退第二道（横折）后回到 4×4", svg.getAttribute("viewBox") === "0 0 224 224");
  check("退折后印记仍在（计数 1）", doc.getElementById("markCount").textContent === "1");
  check("退折后撤销按钮禁用", doc.getElementById("btnUndo").disabled === true);

  // 6) 切到展开反面视图
  click(doc.querySelector('.tab[data-view="back"]'));
  await waitFor(() => svg.getAttribute("viewBox") !== "0 0 224 224", 2000, "back view");
  check("反面视图 viewBox 含坐标留白 (288x282)",
        svg.getAttribute("viewBox") === "0 0 288 282", svg.getAttribute("viewBox"));
  check("反面视图仍绘制该箭头", svg.querySelectorAll('path[fill="#d43d2a"]').length === 1);
  check("反面说明包含『原纸上边仍朝上』",
        doc.getElementById("viewCaption").textContent.includes("原纸上边仍朝上"));
  click(doc.querySelector('.tab[data-view="front"]'));
  await sleep(150);
  check("正面视图无该反面箭头", svg.querySelectorAll('path[fill="#d43d2a"]').length === 0);

  // 7) 框选裁切：进入裁切模式
  click(doc.querySelector('.tab[data-view="stack"]'));
  await sleep(120);
  click(doc.getElementById("btnCutMode"));
  await sleep(120);
  check("裁切模式下不渲染格缝热区", svg.querySelectorAll(".seam-hit").length === 0);
  check("裁切模式按钮高亮", doc.getElementById("btnCutMode").classList.contains("is-active"));
  check("撤刀按钮初始禁用", doc.getElementById("btnUndoCut").disabled === true);

  // 8) 会伤到藏印的裁切：印记在 (c1,r2)，框 (1,2)-(2,3) 必须整刀退回
  click(cell(1, 2));
  await sleep(80);
  check("第一角后画出起点标记", !!svg.querySelector(".cut-anchor"));
  click(cell(2, 3));
  await waitFor(() => !doc.getElementById("cutBar").hidden, 2000, "cut bar shown");
  check("框选后出现下刀确认条", !doc.getElementById("cutBar").hidden);
  check("确认条标注框选范围", doc.getElementById("cutBarTitle").textContent.includes("列 2~3"),
        doc.getElementById("cutBarTitle").textContent);
  click(doc.getElementById("btnCutConfirm"));
  await waitFor(() => doc.getElementById("logList").textContent.includes("裁切整刀退回"), 4000, "cut rejected");
  check("裁到藏印整刀退回并说明原因",
        doc.getElementById("logList").textContent.includes("带印记的原纸格"));
  check("拒裁后裁切计数仍为 0", doc.getElementById("cutCount").textContent === "0");
  check("拒裁后框选保留可调整", !doc.getElementById("cutBar").hidden);
  click(doc.getElementById("btnCutCancel"));
  await sleep(80);
  check("取消框选后确认条隐藏", doc.getElementById("cutBar").hidden === true);

  // 9) 合法裁切：框 (0,0)-(1,0)，裁透 2 格
  click(cell(0, 0));
  await sleep(60);
  click(cell(1, 0));
  await waitFor(() => !doc.getElementById("cutBar").hidden, 2000, "cut bar 2");
  click(doc.getElementById("btnCutConfirm"));
  await waitFor(() => doc.getElementById("cutCount").textContent === "1", 4000, "cut done");
  check("裁切后叠放图标出 2 格缺口", svg.querySelectorAll(".cut-hole").length === 2,
        String(svg.querySelectorAll(".cut-hole").length));
  check("余纸 14 格", doc.getElementById("remainCells").textContent === "14");
  check("撤刀按钮变为可用", doc.getElementById("btnUndoCut").disabled === false);
  check("裁切记录入列表", doc.getElementById("cutList").textContent.includes("第 1 刀"));

  // 10) 展开正面同样标出缺口
  click(doc.querySelector('.tab[data-view="front"]'));
  await sleep(150);
  check("展开正面标出 2 格缺口", svg.querySelectorAll(".cut-hole").length === 2);
  click(doc.querySelector('.tab[data-view="stack"]'));
  await sleep(120);

  // 11) 裁后换折法：退出裁切模式，横缝 k=2 上侧向下。
  // 被裁的上排行翻下后与未裁行合并：缺口层夹在有纸格中（角标提示），坐标照旧。
  click(doc.getElementById("btnCutMode"));
  await sleep(80);
  click(seam("h", 2));
  await waitFor(() => !doc.getElementById("foldBar").hidden, 2000, "fold bar after cut");
  click(doc.getElementById("foldChoiceA"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 112", 4000, "fold after cut");
  check("裁后换折法成功（板 4×2）", svg.getAttribute("viewBox") === "0 0 224 112");
  check("折后被裁层随层移动（2 格带夹层角标）", svg.querySelectorAll(".cut-buried").length === 2,
        String(svg.querySelectorAll(".cut-buried").length));

  // 12) 单独撤回末刀：裁后折痕保留
  click(doc.getElementById("btnUndoCut"));
  await waitFor(() => doc.getElementById("cutCount").textContent === "0", 4000, "undo cut");
  check("撤刀后缺口消失", svg.querySelectorAll(".cut-hole").length === 0);
  check("撤刀后余纸 16 格", doc.getElementById("remainCells").textContent === "16");
  check("撤刀后裁后折痕保留（可退折）", doc.getElementById("btnUndo").disabled === false);
  click(doc.getElementById("btnUnfoldAll"));
  await waitFor(() => svg.getAttribute("viewBox") === "0 0 224 224", 4000, "unfold all");
  check("全部展开回 4×4", svg.getAttribute("viewBox") === "0 0 224 224");

  // 13) 一键演示按钮（真实异步序列 + 自动切反面）
  click(doc.getElementById("btnDemo"));
  await waitFor(() => doc.getElementById("logList").textContent.includes("核对结果"), 15000, "demo done");
  check("一键演示跑完并输出核对结果",
        doc.getElementById("logList").textContent.includes("箭头留在 原纸第 3 行、第 2 列的反面"));
  await waitFor(() => doc.querySelector('.tab[data-view="back"]').classList.contains("is-active"),
                3000, "demo switches to back");
  check("演示结束自动停在反面视图",
        doc.querySelector('.tab[data-view="back"]').classList.contains("is-active"));
  check("演示结束后反面视图有箭头", svg.querySelectorAll('path[fill="#d43d2a"]').length >= 1);

  const failed = results.filter((r) => !r.ok);
  console.log(`\n前端冒烟：${results.length - failed.length}/${results.length} 通过`);
  dom.window.close();
  process.exit(failed.length ? 1 : 0);
})().catch((e) => { console.error("SMOKE HARNESS ERROR:", e); process.exit(2); });
