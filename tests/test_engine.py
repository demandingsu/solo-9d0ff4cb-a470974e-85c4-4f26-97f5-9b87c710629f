"""翻折引擎的单元测试：手工推导的小例子 + 随机折法性质检查。

运行：
    PYTHONPATH=/workspace python3 -m unittest tests.test_engine -v
（在 /workspace 下；引擎本身只用标准库。）
"""

import random
import unittest

from paperproof.engine import PaperError, PaperSession
from paperproof.demo import execute as run_demo


class TestInitialState(unittest.TestCase):
    def test_default_and_bounds(self):
        s = PaperSession(4, 4)
        self.assertEqual((len(s.board), len(s.board[0])), (4, 4))
        self.assertEqual(s.mark_count(), 0)
        self.assertFalse(s.payload()["can_undo"])

    def test_size_limits(self):
        PaperSession(1, 1)
        PaperSession(16, 16)
        for bad in [(0, 4), (17, 4), (4, 0), (4, 17), ("4", 4)]:
            with self.assertRaises(PaperError):
                PaperSession(*bad)

    def test_invariants_initial(self):
        s = PaperSession(3, 5)
        s.assert_invariants()
        ids = s.layer_identity_multiset()
        self.assertEqual(len(ids), 15)
        self.assertEqual({(c, r) for c, r, _ in ids},
                         {(c, r) for r in range(3) for c in range(5)})
        self.assertTrue(all(face == "F" for _, _, face in ids))


class TestSingleHorizontalFold(unittest.TestCase):
    """2 行 × 2 列，横缝 k=1，上侧向下。

    手算：上格 r=0 反射到板行 y=1（平移后 y'=0），与原下格 r=1 合并；
    合并栈自底向上 = [原(r=1) 正面(+1,+1), 原(r=0) 反面(my=-1)]，
    最上层是原纸第 1 行（r=0）的反面。
    """

    def setUp(self):
        self.s = PaperSession(2, 2)
        self.rec = self.s.fold("h", 1, "top")

    def test_dimensions_and_depth(self):
        self.assertEqual((self.rec.to_w, self.rec.to_h), (2, 1))
        self.assertEqual((len(self.s.board), len(self.s.board[0])), (1, 2))
        self.assertEqual([len(st) for row in self.s.board for st in row], [2, 2])
        self.s.assert_invariants()

    def test_stack_order_and_orientation(self):
        stack = self.s.board[0][0]  # 板格 (x=0,y=0)
        bottom, top = stack
        self.assertEqual((bottom.oc, bottom.orow, bottom.face), (0, 1, "F"))
        self.assertEqual((bottom.mx, bottom.my), (1, 1))
        self.assertEqual((top.oc, top.orow, top.face), (0, 0, "B"))
        self.assertEqual((top.mx, top.my), (1, -1))

    def test_stamp_board_up_maps_to_material_down_on_back(self):
        # 用户在叠放格朝屏幕上方盖 ↑；最上层是 r=0 的反面，my=-1
        info = self.s.stamp(0, 0, 0, -1)
        self.assertEqual(info["paper_cell"], {"c": 0, "r": 0})
        self.assertEqual(info["face"], "B")
        # 板向量 (0,-1) = (mx*px, my*py) => py = (+1)：材料方向指向原纸下边
        self.assertEqual(info["material_dir"], [0, 1])
        self.assertEqual(self.s.mark_count(), 1)

        payload = self.s.payload()
        board_cell = payload["board"]["cells"][0]
        self.assertEqual(board_cell["arrows"][0]["dir"], [0, -1])  # 叠放视图仍朝上
        back_cell = payload["unfolded"]["back"]["cells"][0]  # c=0,r=0 排在最前
        self.assertEqual(back_cell["arrows"][0]["dir"], [0, 1])  # 反面归正后朝下
        front_cell = payload["unfolded"]["front"]["cells"][0]
        self.assertEqual(front_cell["arrows"], [])

    def test_undo_restores_board_but_keeps_mark(self):
        self.s.stamp(0, 0, 0, -1)
        done = self.s.undo(1)
        self.assertEqual(done, 1)
        self.assertEqual((len(self.s.board), len(self.s.board[0])), (2, 2))
        self.assertEqual(self.s.mark_count(), 1)  # 印记不随退折消失
        top00 = self.s.board[0][0][-1]
        self.assertEqual((top00.oc, top00.orow, top00.face, top00.my), (0, 0, "F", 1))
        p = self.s.payload()
        self.assertEqual(p["history"], [])
        self.assertTrue(p["unfolded"]["back"]["cells"][0]["arrows"])


class TestSingleVerticalFoldMirror(unittest.TestCase):
    """2 列 × 1 行，竖缝 k=1，左侧向右：左格 c=0 翻到 c=1 上，mx=-1，反面朝上。"""

    def setUp(self):
        self.s = PaperSession(1, 2)
        self.s.fold("v", 1, "left")

    def test_mapping(self):
        self.assertEqual(len(self.s.board[0]), 1)
        self.assertEqual(len(self.s.board), 1)
        stack = self.s.board[0][0]  # 唯一板格 x=0（归一化后）
        bottom, top = stack
        self.assertEqual((bottom.oc, bottom.orow, bottom.face), (1, 0, "F"))
        self.assertEqual((top.oc, top.orow, top.face), (0, 0, "B"))
        self.assertEqual(top.mx, -1)
        self.assertEqual(top.my, 1)

    def test_stamp_board_left_maps_material_right(self):
        # 板上 ← (dx=-1) 盖在 c=0 反面（mx=-1）=> 材料 px = mx*dx = +1（原纸右）
        info = self.s.stamp(0, 0, -1, 0)
        self.assertEqual(info["material_dir"], [1, 0])
        p = self.s.payload()
        back = p["unfolded"]["back"]["cells"][0]  # c=0,r=0
        # 反面归正左右镜像：材料右 (+1,0) -> 屏幕左 (-1,0)
        self.assertEqual(back["arrows"][0]["dir"], [-1, 0])


class TestUnequalFoldOverhang(unittest.TestCase):
    """4 行，横缝 k=3，上侧 3 行向下：新板高 max(3,1)=3。

    目标行（归一化）：旧 r=3 静止 -> y=0（与移动的 r=2 落点合并）；
    移动 r=2 -> 反射 raw=3 -> y=0；r=1 -> raw=4 -> y=1；r=0 -> raw=5 -> y=2。
    各板格深度依次为 2、1、1，总层 4。
    """

    def test_depths_and_identities(self):
        s = PaperSession(4, 1)
        s.fold("h", 3, "top")
        self.assertEqual((len(s.board), len(s.board[0])), (3, 1))
        depths = [len(st) for row in s.board for st in row]
        self.assertEqual(depths, [2, 1, 1])
        y0 = s.board[0][0]
        self.assertEqual([(L.orow, L.face) for L in y0], [(3, "F"), (2, "B")])
        self.assertEqual((s.board[1][0][-1].orow, s.board[1][0][-1].face), (1, "B"))
        self.assertEqual((s.board[2][0][-1].orow, s.board[2][0][-1].face), (0, "B"))
        s.assert_invariants()

    def test_bottom_larger_side(self):
        # 4 行，缝 k=1，下侧 3 行向上：新板高 3；移动 r=1 -> raw=1? 公式 2*1-1-1=0
        # min raw = min(静止 r=0 ->0, 移动 raw: r1->0,r2->-1,r3->-2) = -2；归一化后
        # 静止 r0 -> y=2；移动 r1 raw0 -> y=2 合并；r2 -> y=1；r3 -> y=0
        s = PaperSession(4, 1)
        s.fold("h", 1, "bottom")
        self.assertEqual((len(s.board), len(s.board[0])), (3, 1))
        self.assertEqual([len(st) for row in s.board for st in row], [1, 1, 2])
        self.assertEqual((s.board[2][0][0].orow, s.board[2][0][0].face), (0, "F"))
        self.assertEqual((s.board[2][0][-1].orow, s.board[2][0][-1].face), (1, "B"))
        s.assert_invariants()


class TestDemoScenario(unittest.TestCase):
    def test_full_demo_trace_and_final_mark(self):
        s, trace = run_demo()
        self.assertEqual(len(trace), 6)  # step 0..5
        # 第 2 帧（两道折完成）：2×2，每格 4 层
        folded = trace[2]["state"]["board"]
        self.assertEqual((folded["h"], folded["w"]), (2, 2))
        self.assertTrue(all(c["depth"] == 4 for c in folded["cells"]))
        # 第 3 帧盖印；最终会话已在第 4/5 帧逐道退完
        stamp_step = trace[3]["stamp"]
        pc = stamp_step["paper_cell"]
        face = stamp_step["face"]
        self.assertEqual(stamp_step["board_dir"], [0, -1])
        self.assertEqual(s.mark_count(), 1)

        # 最终回到 4×4 平铺
        self.assertEqual((len(s.board), len(s.board[0])), (4, 4))
        self.assertTrue(all(len(st) == 1 for row in s.board for st in row))
        self.assertTrue(all(L.face == "F" and L.mx == 1 and L.my == 1
                            for row in s.board for st in row for L in st))
        self.assertEqual(s.history, [])

        p = s.payload()
        view = p["unfolded"]["front" if face == "F" else "back"]
        cell = next(c for c in view["cells"] if c["c"] == pc["c"] and c["r"] == pc["r"])
        self.assertEqual(len(cell["arrows"]), 1)
        # 归正视图中的方向必须与盖印时板上方向经完整几何链一致
        if face == "B":
            self.assertEqual(cell["arrows"][0]["dir"],
                             [-stamp_step["material_dir"][0], stamp_step["material_dir"][1]])
        else:
            self.assertEqual(cell["arrows"][0]["dir"], stamp_step["material_dir"])

        # 轨迹每帧都带完整 state，可直接驱动网页回放
        for frame in trace:
            self.assertIn("state", frame)
            self.assertTrue(frame["state"]["board"]["cells"])


class TestRandomFoldProperties(unittest.TestCase):
    def test_random_folds_then_full_undo(self):
        rng = random.Random(20261202)
        for trial in range(60):
            rows = rng.randint(1, 10)
            cols = rng.randint(1, 10)
            s = PaperSession(rows, cols)
            marks = 0
            folds = 0
            for _ in range(rng.randint(1, 12)):
                H, W = len(s.board), len(s.board[0])
                choices = []
                if H >= 2:
                    for k in range(1, H):
                        choices += [("h", k, "top"), ("h", k, "bottom")]
                if W >= 2:
                    for k in range(1, W):
                        choices += [("v", k, "left"), ("v", k, "right")]
                if not choices:
                    break
                axis, k, side = rng.choice(choices)
                s.fold(axis, k, side)
                folds += 1
                s.assert_invariants()
                # 偶尔在随机格盖印
                if rng.random() < 0.6:
                    x = rng.randrange(len(s.board[0]))
                    y = rng.randrange(len(s.board))
                    d = rng.choice([(0, -1), (1, 0), (0, 1), (-1, 0), (1, -1), (-1, 1)])
                    s.stamp(x, y, *d)
                    marks += 1
                s.assert_invariants()

            mark_keys = sorted(s.marks.keys())
            total_marks = s.mark_count()
            self.assertEqual(total_marks, marks)

            # 全部退折：板必须逐格恢复初始身份/面/符号
            done = s.undo_all()
            self.assertEqual(done, folds)
            self.assertEqual(len(s.history), 0)
            self.assertEqual((len(s.board), len(s.board[0])), (rows, cols))
            for r in range(rows):
                for c in range(cols):
                    st = s.board[r][c]
                    self.assertEqual(len(st), 1)
                    L = st[0]
                    self.assertEqual((L.oc, L.orow, L.face, L.mx, L.my), (c, r, "F", 1, 1))
            # 印记全部保留
            self.assertEqual(s.mark_count(), marks)
            self.assertEqual(sorted(s.marks.keys()), mark_keys)
            s.assert_invariants()

    def test_undo_then_refold_different_method(self):
        """逐道退折后换一种折法：历史序号正确、不变量成立、印记保留。"""
        s = PaperSession(4, 4)
        s.fold("h", 2, "top")
        s.fold("v", 2, "left")
        s.stamp(0, 0, 0, -1)
        self.assertEqual(s.mark_count(), 1)
        # 退掉竖折，回到横折后的 4 列 × 2 行
        self.assertEqual(s.undo(1), 1)
        self.assertEqual((len(s.board), len(s.board[0])), (2, 4))
        self.assertEqual(len(s.history), 1)
        # 换折法：改在横折后的板上沿竖缝 k=1 把左侧 1 列向右折
        rec = s.fold("v", 1, "left")
        self.assertEqual(rec.seq, 2)
        self.assertEqual(len(s.history), 2)
        self.assertEqual((rec.to_w, rec.to_h), (3, 2))  # max(1,4-1)=3 列
        s.assert_invariants()
        self.assertEqual(s.mark_count(), 1)  # 印记仍在原纸面
        # 全部退完仍恢复初始
        self.assertEqual(s.undo_all(), 2)
        self.assertEqual((len(s.board), len(s.board[0])), (4, 4))
        s.assert_invariants()
        self.assertEqual(s.mark_count(), 1)

    def test_invalid_ops(self):
        s = PaperSession(3, 3)
        with self.assertRaises(PaperError):
            s.fold("h", 0, "top")
        with self.assertRaises(PaperError):
            s.fold("h", 3, "top")   # k 必须 <= H-1
        with self.assertRaises(PaperError):
            s.fold("v", 1, "top")    # axis/side 不匹配
        with self.assertRaises(PaperError):
            s.fold("x", 1, "top")
        with self.assertRaises(PaperError):
            s.stamp(5, 0, 0, -1)
        with self.assertRaises(PaperError):
            s.stamp(0, 0, 0, 0)
        with self.assertRaises(PaperError):
            s.stamp(0, 0, 2, 0)
        with self.assertRaises(PaperError):
            s.undo(0)


class TestCutBasics(unittest.TestCase):
    """框选裁切：缺口、坐标照旧、四类整刀退回。"""

    def test_cut_marks_holes_and_keeps_grid(self):
        s = PaperSession(4, 4)
        rec = s.cut(0, 0, 1, 0)  # 板第 1 行第 1~2 列
        self.assertEqual(rec.seq, 1)
        self.assertEqual(rec.cells, [(0, 0), (1, 0)])
        s.assert_invariants()
        p = s.payload()
        # 网格坐标照旧：板仍是 4×4，缺口留在原坐标
        self.assertEqual((p["board"]["w"], p["board"]["h"]), (4, 4))
        by_xy = {(c["x"], c["y"]): c for c in p["board"]["cells"]}
        self.assertTrue(by_xy[(0, 0)]["gone"])
        self.assertTrue(by_xy[(1, 0)]["gone"])
        self.assertEqual(by_xy[(0, 0)]["depth"], 0)
        self.assertIsNone(by_xy[(0, 0)]["top"])
        self.assertFalse(by_xy[(2, 0)]["gone"])
        self.assertEqual(by_xy[(2, 0)]["depth"], 1)
        # 展开正/反面同一坐标标出缺口
        for view in ("front", "back"):
            cells = {(c["c"], c["r"]): c for c in p["unfolded"][view]["cells"]}
            self.assertTrue(cells[(0, 0)]["cut"])
            self.assertTrue(cells[(1, 0)]["cut"])
            self.assertFalse(cells[(2, 0)]["cut"])
        self.assertEqual(p["cut_count"], 1)
        self.assertEqual(p["cut_cells"], 2)
        self.assertEqual(p["remaining_cells"], 14)
        self.assertTrue(p["can_undo_cut"])

    def test_reject_empty_frame(self):
        s = PaperSession(4, 4)
        s.cut(0, 0, 1, 0)
        with self.assertRaises(PaperError) as ctx:
            s.cut(0, 0, 1, 0)  # 同一范围已裁走，框内没纸
        self.assertIn("框内没有纸", str(ctx.exception))
        self.assertEqual(s.payload()["cut_cells"], 2)  # 状态原样

    def test_reject_cut_into_hidden_stamp(self):
        """藏印：印记被折进叠层底部/背面，裁到它仍整刀退回。"""
        s = PaperSession(4, 4)
        s.stamp(0, 0, 0, -1)          # 平铺时盖在 (c0,r0) 正面
        s.fold("h", 2, "top")          # 该格被折到板 (0,1) 栈底、正面朝下藏起来
        p = s.payload()
        cell = next(c for c in p["board"]["cells"] if c["x"] == 0 and c["y"] == 1)
        self.assertEqual(cell["depth"], 2)
        self.assertEqual(cell["arrows"], [])  # 面上看不见印（藏印）
        with self.assertRaises(PaperError) as ctx:
            s.cut(0, 1, 1, 1)          # 框住板 (0,1)-(1,1)，会伤到藏印
        msg = str(ctx.exception)
        self.assertIn("印记", msg)
        self.assertIn("第 1 行第 1 列", msg)
        # 整刀退回：纸面与折痕保持原样
        p2 = s.payload()
        self.assertEqual(p2["cut_count"], 0)
        self.assertEqual(p2["mark_count"], 1)
        self.assertEqual((len(s.board), len(s.board[0])), (2, 4))
        self.assertEqual(len(s.history), 1)
        s.assert_invariants()

    def test_reject_cut_everything(self):
        s = PaperSession(1, 1)
        with self.assertRaises(PaperError) as ctx:
            s.cut(0, 0, 0, 0)
        self.assertIn("裁光", str(ctx.exception))
        s2 = PaperSession(1, 2)
        with self.assertRaises(PaperError):
            s2.cut(0, 0, 1, 0)
        self.assertEqual(s2.payload()["cut_count"], 0)

    def test_reject_disconnected_remainder(self):
        s = PaperSession(4, 4)
        with self.assertRaises(PaperError) as ctx:
            s.cut(0, 1, 3, 1)  # 裁掉整行，余纸上下分片
        self.assertIn("连成一片", str(ctx.exception))
        self.assertEqual(s.payload()["cut_count"], 0)
        s.assert_invariants()

    def test_reject_bad_rect(self):
        s = PaperSession(4, 4)
        for bad in [(-1, 0, 0, 0), (0, 0, 4, 0), (0, 0, 0, 4), (2, 0, 1, 0), (0, 2, 0, 1)]:
            with self.assertRaises(PaperError):
                s.cut(*bad)
        with self.assertRaises(PaperError):
            s.cut(0, 0, 0.5, 1)  # 边必须落在格缝上（整格）
        self.assertEqual(s.payload()["cut_count"], 0)

    def test_undo_cut_requires_cut(self):
        s = PaperSession(4, 4)
        with self.assertRaises(PaperError):
            s.undo_cut()


class TestCutWithFoldsAndStamps(unittest.TestCase):
    """裁后换折法、盖印按剩余纸层、退折后缺口还在、单独撤回末刀。"""

    def _session_with_cut(self):
        """4×4 → 横折 k=2 上半向下（板 4×2）→ 裁板 (0,0)-(1,0) 两格（4 层）。"""
        s = PaperSession(4, 4)
        s.fold("h", 2, "top")
        rec = s.cut(0, 0, 1, 0)
        return s, rec

    def test_refold_after_cut_and_stamp_on_remaining(self):
        s, rec = self._session_with_cut()
        self.assertEqual(rec.cells, [(0, 1), (0, 2), (1, 1), (1, 2)])
        s.assert_invariants()
        # 裁后换折法：竖缝 k=2 左侧向右
        s.fold("v", 2, "left")
        s.assert_invariants()
        p = s.payload()
        self.assertEqual((p["board"]["w"], p["board"]["h"]), (2, 2))
        by_xy = {(c["x"], c["y"]): c for c in p["board"]["cells"]}
        # 上排两格：2 层现存 + 2 层已裁（被翻过来的缺口层压在上方）
        self.assertEqual(by_xy[(0, 0)]["depth"], 2)
        self.assertEqual(by_xy[(0, 0)]["cut_depth"], 2)
        self.assertEqual(by_xy[(1, 0)]["depth"], 2)
        self.assertEqual(by_xy[(0, 1)]["depth"], 4)
        self.assertEqual(by_xy[(1, 1)]["depth"], 4)
        # 盖印按剩余纸层：最上层现存纸是原纸 (c2,r1) 的反面
        info = s.stamp(0, 0, 0, -1)
        self.assertEqual(info["paper_cell"], {"c": 2, "r": 1})
        self.assertEqual(info["face"], "B")
        self.assertEqual(info["depth"], 2)
        s.assert_invariants()
        return s

    def test_undo_last_cut_keeps_later_ops(self):
        s = self.test_refold_after_cut_and_stamp_on_remaining()
        # 单独撤回末刀：裁后做过的竖折与盖印都保留
        rec = s.undo_cut()
        self.assertEqual(rec.seq, 1)
        s.assert_invariants()
        p = s.payload()
        self.assertEqual(p["cut_count"], 0)
        self.assertFalse(p["can_undo_cut"])
        self.assertEqual(p["fold_count"], 2)          # 两道折仍在
        self.assertEqual(p["mark_count"], 1)          # 裁后盖的印仍在
        by_xy = {(c["x"], c["y"]): c for c in p["board"]["cells"]}
        self.assertTrue(all(not c["gone"] for c in by_xy.values()))
        self.assertEqual(by_xy[(0, 0)]["depth"], 4)   # 裁走的层回来了
        # 退折两步回到平铺，印记与纸层完整
        s.undo_all()
        s.assert_invariants()
        p = s.payload()
        self.assertEqual((p["board"]["w"], p["board"]["h"]), (4, 4))
        self.assertEqual(p["remaining_cells"], 16)
        self.assertEqual(p["mark_count"], 1)

    def test_hole_survives_unfold(self):
        """退折后缺口还在：裁 → 折 → 逐道退折，缺口始终标出。"""
        s = PaperSession(4, 4)
        s.cut(0, 0, 0, 0)
        s.fold("h", 2, "top")
        s.fold("v", 2, "left")
        s.assert_invariants()
        self.assertEqual(s.undo_all(), 2)
        s.assert_invariants()
        p = s.payload()
        self.assertEqual((p["board"]["w"], p["board"]["h"]), (4, 4))
        by_xy = {(c["x"], c["y"]): c for c in p["board"]["cells"]}
        self.assertTrue(by_xy[(0, 0)]["gone"])
        front = {(c["c"], c["r"]): c for c in p["unfolded"]["front"]["cells"]}
        back = {(c["c"], c["r"]): c for c in p["unfolded"]["back"]["cells"]}
        self.assertTrue(front[(0, 0)]["cut"])
        self.assertTrue(back[(0, 0)]["cut"])
        self.assertEqual(p["remaining_cells"], 15)

    def test_cuts_undone_lifo(self):
        s = PaperSession(4, 4)
        s.cut(0, 0, 0, 0)
        s.cut(3, 3, 3, 3)
        self.assertEqual(s.payload()["cut_cells"], 2)
        rec = s.undo_cut()  # 只能撤回末刀（第 2 刀）
        self.assertEqual(rec.seq, 2)
        p = s.payload()
        self.assertEqual(p["cut_cells"], 1)
        front = {(c["c"], c["r"]): c for c in p["unfolded"]["front"]["cells"]}
        self.assertTrue(front[(0, 0)]["cut"])
        self.assertFalse(front[(3, 3)]["cut"])
        s.undo_cut()
        self.assertEqual(s.payload()["cut_cells"], 0)
        with self.assertRaises(PaperError):
            s.undo_cut()

    def test_stamp_on_hole_rejected(self):
        s = PaperSession(4, 4)
        s.cut(0, 0, 0, 0)
        with self.assertRaises(PaperError) as ctx:
            s.stamp(0, 0, 0, -1)
        self.assertIn("裁走", str(ctx.exception))
        # 旁边的格仍可盖
        info = s.stamp(1, 0, 0, -1)
        self.assertEqual(info["paper_cell"], {"c": 1, "r": 0})


class TestCutRandomProperties(unittest.TestCase):
    def test_random_folds_cuts_undos(self):
        """随机折/盖/裁/退混合操作后的性质：不变量、LIFO 撤刀、全退恢复。"""
        rng = random.Random(20261203)
        for _trial in range(40):
            rows = rng.randint(2, 6)
            cols = rng.randint(2, 6)
            s = PaperSession(rows, cols)
            marks = 0
            for _ in range(rng.randint(2, 10)):
                op = rng.random()
                H, W = len(s.board), len(s.board[0])
                if op < 0.45:
                    choices = []
                    if H >= 2:
                        for k in range(1, H):
                            choices += [("h", k, "top"), ("h", k, "bottom")]
                    if W >= 2:
                        for k in range(1, W):
                            choices += [("v", k, "left"), ("v", k, "right")]
                    if choices:
                        s.fold(*rng.choice(choices))
                elif op < 0.65:
                    x = rng.randrange(W)
                    y = rng.randrange(H)
                    try:
                        s.stamp(x, y, 0, -1)
                        marks += 1
                    except PaperError:
                        pass  # 盖到缺口是合法拒绝
                elif op < 0.85:
                    x0 = rng.randrange(W)
                    y0 = rng.randrange(H)
                    x1 = min(W - 1, x0 + rng.randrange(2))
                    y1 = min(H - 1, y0 + rng.randrange(2))
                    try:
                        s.cut(x0, y0, x1, y1)
                    except PaperError:
                        pass  # 四类整刀退回都是合法拒绝
                else:
                    if s.cuts and rng.random() < 0.5:
                        s.undo_cut()
                    elif s.history:
                        s.undo(1)
                s.assert_invariants()
                self.assertEqual(s.mark_count(), marks)
            # 逐刀撤完 → 无缺口；逐道退完 → 平铺；印记全保留
            while s.cuts:
                s.undo_cut()
                s.assert_invariants()
            self.assertEqual(s.payload()["cut_cells"], 0)
            s.undo_all()
            s.assert_invariants()
            self.assertEqual((len(s.board), len(s.board[0])), (rows, cols))
            self.assertEqual(s.mark_count(), marks)
            for r in range(rows):
                for c in range(cols):
                    st = s.board[r][c]
                    self.assertEqual(len(st), 1)
                    self.assertEqual((st[0].oc, st[0].orow, st[0].face), (c, r, "F"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
