"""样本检测转交场景 HTTP 端到端验收脚本（stdlib only）。

覆盖需求中的完整动线与硬性守卫：
- 开场种子：甲已签收箱、S23 交件待甲台确认、S24 缺封签；
- 乙冲突领取 → 结果阻断 → 甲原交件可核实 → 甲交还 → 乙沿原转交领取 →
  乙提交检测 → 样本台个体确认 + 合格核验 → 医生确认放归 → 放归回执检测归属=乙；
- S24 补证闭环且绝不提前验收；
- 个体追溯、下一箱重复索取核对；
- 甲确认收件分支：唯一归属甲，乙所有动作被拒，放归回执归属甲。
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

BASE = os.environ.get("BASE", "http://127.0.0.1:8013")
FAILURES: list[str] = []
CHECKS = 0


def call(method: str, path: str, body: dict | None = None, *, expect_status: int = 200):
    url = f"{BASE}{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            status = resp.status
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        status = e.code
        raw = e.read().decode("utf-8")
    if status != expect_status:
        FAILURES.append(f"HTTP {method} {path} 期望 {expect_status} 实际 {status}: {raw[:200]}")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        FAILURES.append(f"{method} {path} 返回非 JSON: {raw[:200]}")
        return {}


def check(name: str, cond: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    flag = "PASS" if cond else "FAIL"
    print(f"[{flag}] {name}" + (f" — {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(f"{name} {detail}")


def wait_health() -> None:
    for _ in range(60):
        try:
            with urllib.request.urlopen(f"{BASE}/api/health", timeout=2) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.5)
    raise SystemExit("后端未就绪")


def action(path: str, body: dict | None = None) -> dict:
    return call("POST", path, body or {})


def golden_branch() -> None:
    print("\n=== 分支一：甲未收件交还 → 乙沿原转交领取 → 核验放归（归属乙）===")
    call("POST", "/api/sample-transfer/reset")

    st = call("GET", "/api/sample-transfer/state")
    boxes = {b["code"]: b for b in st["boxes"]}
    check("种子：1号箱由甲签收", boxes["LX-20261202-01"]["signed_by_group"] == "A",
          str(boxes["LX-20261202-01"].get("signed_by_group")))
    check("种子：箱签收人是周岭且来自运输员马建国",
          boxes["LX-20261202-01"]["signed_by_person"] == "周岭"
          and "马建国" in boxes["LX-20261202-01"]["received_from"])
    s23 = next(s for s in st["samples"] if s["code"] == "S23")
    s24 = next(s for s in st["samples"] if s["code"] == "S24")
    check("种子：S23 归属丹顶鹤#ZL023 且处于交件待确认",
          s23["individual"] == "丹顶鹤#ZL023" and s23["state"] == "交件待确认"
          and s23["active_handover_id"] == "HO-20261202-001")
    check("种子：S24 缺封签且封签待核", s24["seal_status"] == "缺失" and s24["state"] == "封签待核")
    check("种子：乙的可领取名单只有 S25/S26",
          st["eligibility"]["B"]["claimable"] == ["S25", "S26"], str(st["eligibility"]["B"]["claimable"]))
    check("种子：甲有待确认交件 S23", st["eligibility"]["A"]["pending_confirm"] == ["S23"])

    # 放归初始闸门：医生点确认放归必须被拦截
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("初始：确认放归被拦截", rel.get("ok") is False and "放归拦截" in rel.get("message", ""),
          rel.get("message", ""))

    # 乙从交接页发起领取 S23 → 冲突登记
    r = action("/api/sample-transfer/samples/S23/claims", {"group": "B", "person": "沈砚"})
    check("乙首次领取 S23 登记冲突", r.get("ok") is True and r.get("code") == "CONFLICT_REGISTERED",
          r.get("message", ""))
    cf = r.get("payload", {}).get("conflict", {})
    check("冲突单指向甲的未闭合交件", cf.get("active_handover_id") == "HO-20261202-001"
          and cf.get("active_handover_to_group") == "A")

    # 乙在冲突未解决时提交检测 → 阻断
    r = action("/api/sample-transfer/samples/S23/results",
               {"group": "B", "conclusion": "合格", "summary": "尝试提前出结果"})
    check("冲突未闭合：乙不能用 S23 产生结果", r.get("ok") is False
          and r.get("code") == "RESULT_BLOCKED_NOT_RECEIVED", r.get("message", ""))

    # S24 缺封签：任何领取都被拒
    r = action("/api/sample-transfer/samples/S24/claims", {"group": "B"})
    check("S24 缺封签不能领取", r.get("ok") is False and r.get("code") == "SEAL_NOT_READY", r.get("message", ""))

    # 无权组替甲台确认交件 → 拒绝
    r = action("/api/sample-transfer/handovers/HO-20261202-001/confirm", {"group": "B", "person": "沈砚"})
    check("乙无权替甲检测台确认收件", r.get("ok") is False and r.get("code") == "FORBIDDEN_GROUP",
          r.get("message", ""))

    # 甲的原交件仍能从样本台/样本详情核实
    d = call("GET", "/api/sample-transfer/samples/S23")
    ho001 = next(h for h in d["handovers"] if h["id"] == "HO-20261202-001")
    check("甲原交件 HO-001 完整保留且签了样本号",
          ho001["signed_sample_no"] == "S23" and ho001["to_group"] == "A"
          and ho001["status"] == "待收件确认" and ho001["signed_at"])
    check("S23 链路含交件签号事件", any(e["type"] == "交件签号" for e in d["chain"]))

    # 甲检测台实际交还 S23
    r = action("/api/sample-transfer/handovers/HO-20261202-001/return",
               {"group": "A", "person": "周岭", "reason": "台内核对后确认未收件，S23 改由乙组承担本次核验，实物当面交还交件处"})
    check("甲台交还 S23 成功", r.get("ok") is True and r.get("code") == "RETURNED", r.get("message", ""))

    # 箱签收历史不变：仍是甲从运输员签收，没有被改写成乙
    box1 = call("GET", "/api/sample-transfer/boxes/BOX-LX261202-01")
    b = box1["box"]
    check("箱1签收方仍为甲（未被改写成乙）", b["signed_by_group"] == "A"
          and b["chain"][1]["type"] == "箱签收" and b["chain"][1]["to_group"] == "A"
          and "马建国" in b["chain"][1]["from_actor"],
          json.dumps(b["chain"], ensure_ascii=False)[:300])

    # 冲突单裁决状态
    d = call("GET", "/api/sample-transfer/samples/S23")
    cf_now = next(c for c in d["conflicts"] if c["id"] == "CF-S23-001")
    claim1 = next(c for c in d["claims"] if c["id"] == "CL-S23-B-001")
    check("冲突裁决为甲未收件交还", "交还" in cf_now["status"] and cf_now["resolved_at"])
    check("乙首次领取单放行", claim1["status"] == "已放行-可沿原转交领取", claim1["status"])
    check("S23 状态变为已交还待转交", d["state"] == "已交还待转交" and d["owner_group"] is None)

    # 乙沿原转交领取 → 归属回执
    r = action("/api/sample-transfer/samples/S23/claims", {"group": "B", "person": "沈砚"})
    check("乙沿原转交领取 S23 成功", r.get("ok") is True and r.get("code") == "RECEIVED", r.get("message", ""))
    rcpt_b = r["payload"]["receipt"]
    check("归属回执编号 DG-RC-S23-B-001", rcpt_b["no"] == "DG-RC-S23-B-001", rcpt_b.get("no"))
    check("回执沿原链路且保留甲箱签收事实",
          "LX-20261202-01" in rcpt_b["route_note"] and "实验组甲" in rcpt_b["route_note"],
          rcpt_b.get("route_note", ""))
    d = call("GET", "/api/sample-transfer/samples/S23")
    check("S23 唯一归属乙", d["owner_group"] == "B" and d["state"] == "已接收")

    # 此时医生放归仍应被拦（还没检测结果/合格核验）
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("乙接收后、核验前放归仍拦截", rel.get("ok") is False
          and ("身份" in rel["message"] or "核验" in rel["message"]), rel.get("message", ""))

    # 乙提交检测结果
    r = action("/api/sample-transfer/samples/S23/results",
               {"group": "B", "operator": "沈砚",
                "method": "mtDNA COI + 12 微卫星位点",
                "conclusion": "合格：与丹顶鹤#ZL023 遗传档案匹配",
                "summary": "比对一致，支持放归前身份核验"})
    check("乙提交 S23 检测结果", r.get("ok") is True and r["payload"]["result"]["no"] == "TR-S23-001",
          r.get("message", ""))

    # 样本台身份确认：错误个体必须被拒
    r = action("/api/sample-transfer/samples/S23/identity-confirm",
               {"individual": "丹顶鹤#ZL999", "operator": "许验"})
    check("身份确认个体不一致被拒", r.get("ok") is False and r.get("code") == "INDIVIDUAL_MISMATCH",
          r.get("message", ""))
    r = action("/api/sample-transfer/samples/S23/identity-confirm",
               {"individual": "丹顶鹤#ZL023", "operator": "许验"})
    check("样本台确认 S23 属于 ZL023", r.get("ok") is True and r.get("code") == "IDENTITY_CONFIRMED",
          r.get("message", ""))

    # 未交回合格核验前再点放归 → 拦
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("身份确认后、合格核验前仍拦截", rel.get("ok") is False and "核验结论" in rel["message"],
          rel.get("message", ""))

    # 样本台交回合格核验
    r = action("/api/sample-transfer/samples/S23/verdicts",
               {"conclusion": "合格", "rescue_id": 7, "operator": "许验",
                "summary": "S23 管号/封签/个体一致，乙组检测匹配，交回合格核验"})
    check("交回合格核验 VF-S23-001", r.get("ok") is True
          and r["payload"]["verification"]["no"] == "VF-S23-001"
          and r["payload"]["verification"]["group"] == "B", r.get("message", ""))

    # 医生确认放归 → 成功 + 放归回执
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("医生确认放归成功", rel.get("ok") is True, rel.get("message", ""))
    entry = rel.get("entry", {})
    rr = entry.get("放归回执") or {}
    check("救护记录状态=已放归", entry.get("status") == "已放归", str(entry.get("status")))
    check("放归回执实际检测归属=实验组乙", rr.get("实际检测归属组") == "实验组乙", str(rr.get("实际检测归属组")))
    check("放归回执含乙归属回执号", rr.get("检测归属回执号") == "DG-RC-S23-B-001", str(rr.get("检测归属回执号")))
    check("放归回执含核验单与结果号", rr.get("核验单编号") == "VF-S23-001" and rr.get("检测结果编号") == "TR-S23-001")
    check("放归回执保留甲箱签收留存", "实验组甲" in rr.get("箱签收留存", "") and "马建国" in rr.get("箱签收留存", ""),
          rr.get("箱签收留存", ""))

    # 重新进入救护工作台：按个体追溯最终接收方
    tr = call("GET", "/api/sample-transfer/trace?individual=" + urllib.parse.quote("丹顶鹤#ZL023"))
    fr = tr.get("final_receiver") or {}
    check("个体追溯：最终由乙接收", fr.get("owner_name") == "实验组乙"
          and fr.get("receipt", {}).get("no") == "DG-RC-S23-B-001", json.dumps(fr, ensure_ascii=False)[:200])
    check("个体追溯：链路含甲原交件与交还",
          any(h["id"] == "HO-20261202-001" and h["status"] == "检测台未收件已交还" for s in tr["samples"] for h in s["handovers"]))

    # 放归看板
    board = call("GET", "/api/sample-transfer/release-board")
    row7 = next(x for x in board["items"] if x["rescue_id"] == 7)
    check("放归看板 ZL023 可放行且带回执", row7["can_release"] is True and bool(row7.get("release_receipt")))

    # 乙接下一箱（2号箱）核对：S25/S26 可领，无重复索取甲已收支（本分支甲未收 S23）
    dc = call("GET", "/api/sample-transfer/duplicate-check?group=B&box_id=BOX-LX261202-02")
    codes = {i["code"]: i for i in dc["items"]}
    check("2号箱核对含 S25/S26", set(codes) == {"S25", "S26"})
    check("S25/S26 对乙可领取", codes["S25"]["claimable"] is True and codes["S26"]["claimable"] is True)
    dc_all = call("GET", "/api/sample-transfer/duplicate-check?group=B")
    s23dc = next(i for i in dc_all["items"] if i["code"] == "S23")
    check("全局核对：S23 已在乙名下不可重复领", s23dc["claimable"] is False)
    # 乙再次领取 S23 被唯一归属规则拒绝
    r = action("/api/sample-transfer/samples/S23/claims", {"group": "B"})
    check("乙重复领取 S23 被拒", r.get("ok") is False and r.get("code") == "ALREADY_OWNED", r.get("message", ""))
    r = action("/api/sample-transfer/samples/S23/claims", {"group": "A"})
    check("甲领取乙已收 S23 被拒", r.get("ok") is False and r.get("code") == "OWNED_BY_OTHER", r.get("message", ""))

    # S24 补证闭环：补证期间不可领 → 复核通过 → 可领
    r = action("/api/sample-transfer/samples/S24/seal-supplements",
               {"new_seal_no": "FS-S24-NEW-09", "evidence": "重新施加防伪封签并拍照，交接双方签字", "operator": "许验"})
    check("S24 补证登记", r.get("ok") is True and r["payload"]["supplement"]["new_seal_no"] == "FS-S24-NEW-09")
    r = action("/api/sample-transfer/samples/S24/claims", {"group": "A"})
    check("S24 补证待复核期间仍不可领取", r.get("ok") is False and r.get("code") == "SEAL_NOT_READY")
    r = action("/api/sample-transfer/samples/S24/seal-recheck", {"passed": True, "note": "新封签完好"})
    check("S24 封签复核通过", r.get("ok") is True)
    r = action("/api/sample-transfer/samples/S24/claims", {"group": "A", "person": "周岭"})
    check("S24 复核后可由甲领取", r.get("ok") is True and r.get("code") == "RECEIVED", r.get("message", ""))

    # S24（ZL024）的核验不能代替 ZL023 的放归：给 S24 走合格核验并伪造 rescue_id=7
    action("/api/sample-transfer/samples/S24/identity-confirm", {"individual": "丹顶鹤#ZL024"})
    r = action("/api/sample-transfer/samples/S24/verdicts",
               {"conclusion": "合格", "rescue_id": 7, "summary": "试图用 S24 代 ZL023"})
    check("S24 核验可出具但挂在 S24 上", r.get("ok") is True)
    gate_after = call("GET", "/api/sample-transfer/release-board")
    row7b = next(x for x in gate_after["items"] if x["rescue_id"] == 7)
    s23view = next(t for t in row7b["targets"] if t["sample_code"] == "S23")
    check("S24 核验不影响 S23(ZL023) 放归判定（仍以 S23 乙核验为准）",
          s23view["satisfied"] is True and s23view["owner_group"] == "B")


def branch_a() -> None:
    print("\n=== 分支二：甲检测台确认收件 → 唯一归属甲 → 乙全程被拒 → 放归归属甲 ===")
    call("POST", "/api/sample-transfer/reset")
    r = action("/api/sample-transfer/handovers/HO-20261202-001/confirm", {"group": "A", "person": "周岭"})
    check("甲台确认接收 S23", r.get("ok") is True and r["payload"]["receipt"]["no"] == "DG-RC-S23-A-001",
          r.get("message", ""))
    r = action("/api/sample-transfer/samples/S23/claims", {"group": "B"})
    check("甲已收：乙领取被拒 OWNED_BY_OTHER", r.get("ok") is False and r.get("code") == "OWNED_BY_OTHER")
    r = action("/api/sample-transfer/samples/S23/results", {"group": "B", "conclusion": "合格"})
    check("甲已收：乙提交结果被拒 NOT_OWNER", r.get("ok") is False and r.get("code") == "NOT_OWNER")
    dc = call("GET", "/api/sample-transfer/duplicate-check?group=B")
    dup = next(d for d in dc["duplicates"] if d["code"] == "S23")
    check("乙的重复核对列出 S23 已归甲", dup["owner_group"] == "A")
    # 放归闸门在甲完成核验前拦截
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("甲收件但无合格核验：放归拦截", rel.get("ok") is False and "放归拦截" in rel.get("message", ""))
    action("/api/sample-transfer/samples/S23/identity-confirm", {"individual": "丹顶鹤#ZL023"})
    action("/api/sample-transfer/samples/S23/results", {"group": "A", "conclusion": "合格"})
    action("/api/sample-transfer/samples/S23/verdicts", {"conclusion": "合格", "rescue_id": 7})
    rel = action("/api/rescue_record/7/actions", {"action": "确认放归"})
    check("甲完成核验后放归成功", rel.get("ok") is True, rel.get("message", ""))
    rr = rel["entry"]["放归回执"]
    check("放归回执检测归属=实验组甲", rr["实际检测归属组"] == "实验组甲"
          and rr["检测归属回执号"] == "DG-RC-S23-A-001", str(rr))
    # 箱记录依然是甲签收（本分支一致），且没有任何乙从运输员接箱的记录
    st = call("GET", "/api/sample-transfer/state")
    box1 = next(b for b in st["boxes"] if b["code"] == "LX-20261202-01")
    check("箱1链中不存在乙从运输员接箱事件",
          all(not (e.get("to_group") == "B" and e["type"] == "箱签收") for e in box1["chain"]))


def main() -> int:
    wait_health()
    call("GET", "/api/health")
    golden_branch()
    branch_a()
    print(f"\n===== 共 {CHECKS} 项检查，失败 {len(FAILURES)} 项 =====")
    if FAILURES:
        for f in FAILURES:
            print(" -", f)
        return 1
    print("全部通过 ✅")
    return 0


if __name__ == "__main__":
    import urllib.parse  # noqa: E402
    raise SystemExit(main())
