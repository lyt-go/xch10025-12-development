"""样本检测转交领域服务。

把「已签收冷藏箱」与「箱内待验样本支」拆成两条交接链：
- 箱级：冷藏箱由检测组从运输员处签收，箱签收事件只追加、不改写；
- 样本级：每支样本经交件处交件 → 检测台收件确认（唯一检测归属）→
  检测结果 → 样本台个体同一性确认与合格核验 → 救护个体放归闸门。

硬性不变量：
1. 每支样本只允许一个检测组确认接收（owner_group 唯一，归属回执唯一有效）；
2. 他组未闭合交件/未实际交还前，其他组不能领取、不能用该样本产生检测结果；
3. 缺封签样本保留待核、可补证，封签补核通过前不得领取或声称实验室已验收；
4. 放归放行只认该救护个体指定核验样本的「真实接收组 + 本次合格核验」，
   S24 式未验收样本或无权组确认都不能解除拦截。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from app.store import store
from app.transfer_seed import DESK, GROUPS, SAMPLE_BENCH, build_initial_transfer

DOMAIN = "sample_transfer"
CN_TZ = timezone(timedelta(hours=8))

# 样本转交状态
STATE_IN_BOX = "箱内待验"
STATE_SEAL_PENDING = "封签待核"
STATE_SEAL_SUPPLEMENTED = "补证待复核"
STATE_HANDAOVER_PENDING = "交件待确认"
STATE_CONFLICT = "领取冲突"
STATE_RECEIVED = "已接收"
STATE_RETURNED = "已交还待转交"

OPEN_HANDOVER_STATUSES = {"待收件确认"}
CLOSED_RETURN_STATUSES = {"检测台未收件已交还"}


def now_cn() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def group_label(code: str | None) -> str:
    if not code:
        return "无"
    return GROUPS.get(code, {}).get("name", code)


def bench_label(code: str | None) -> str:
    if not code:
        return "—"
    return GROUPS.get(code, {}).get("bench", code)


class SampleTransferService:
    # ───────────────────────── 持久化与种子 ─────────────────────────
    def load(self) -> dict[str, Any]:
        data = store.load_domain(DOMAIN)
        if data is None or not data.get("samples"):
            data = build_initial_transfer()
            store.save_domain(DOMAIN, data)
        return data

    def reset(self) -> dict[str, Any]:
        data = build_initial_transfer()
        store.save_domain(DOMAIN, data)
        return data

    def _mutate(self, fn: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        with store.edit_domain(DOMAIN) as data:
            if not data.get("samples"):
                data.update(build_initial_transfer())
            return fn(data)

    # ───────────────────────── 读取/派生 ─────────────────────────
    @staticmethod
    def _sample(data: dict, code: str) -> dict[str, Any] | None:
        return next((s for s in data["samples"] if s["code"] == code), None)

    @staticmethod
    def _box(data: dict, box_ref: str) -> dict[str, Any] | None:
        return next(
            (b for b in data["boxes"] if b["id"] == box_ref or b["code"] == box_ref),
            None,
        )

    @staticmethod
    def _handover(data: dict, ho_id: str) -> dict[str, Any] | None:
        return next((h for h in data["handovers"] if h["id"] == ho_id), None)

    @staticmethod
    def _receipt(data: dict, receipt_id: str | None) -> dict[str, Any] | None:
        if not receipt_id:
            return None
        return next((r for r in data["receipts"] if r["id"] == receipt_id), None)

    def _next_seq(self, data: dict, key: str) -> int:
        data["seq"][key] = int(data["seq"].get(key, 0)) + 1
        return data["seq"][key]

    def _append(self, chain: list[dict], at: str, type_: str, actor: str, text: str, **extra: Any) -> dict:
        event = {"at": at, "type": type_, "actor": actor, "text": text}
        event.update(extra)
        chain.append(event)
        return event

    def eligibility(self, data: dict) -> dict[str, Any]:
        """两个检测组各自仍有资格处理的样本名单。"""
        result: dict[str, Any] = {}
        for g in ("A", "B"):
            pending_confirm, received, claimable, conflicts = [], [], [], []
            for s in data["samples"]:
                ho = next((h for h in data["handovers"] if h["id"] == s.get("active_handover_id")), None)
                if s.get("owner_group") == g:
                    received.append(s["code"])
                elif ho and ho.get("to_group") == g and ho.get("status") in OPEN_HANDOVER_STATUSES:
                    pending_confirm.append(s["code"])
                elif (
                    not s.get("owner_group")
                    and s.get("seal_status") == "完整"
                    and s.get("state") in (STATE_IN_BOX, STATE_RETURNED)
                    and not (ho and ho.get("status") in OPEN_HANDOVER_STATUSES)
                ):
                    claimable.append(s["code"])
            for c in data["claims"]:
                if c.get("group") == g and c.get("status") == "冲突待处理":
                    conflicts.append({"claim_id": c["id"], "sample_code": c["sample_code"],
                                      "conflict_id": c.get("conflict_id")})
            result[g] = {
                "group": g,
                "name": GROUPS[g]["name"],
                "bench": GROUPS[g]["bench"],
                "pending_confirm": pending_confirm,
                "received": received,
                "claimable": claimable,
                "conflict_claims": conflicts,
            }
        return result

    def state(self) -> dict[str, Any]:
        data = self.load()
        return {**data, "eligibility": self.eligibility(data)}

    def list_samples(
        self,
        *,
        group: str | None = None,
        individual: str | None = None,
        box_id: str | None = None,
        state: str | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        data = self.load()
        rows = data["samples"]
        if group:
            rows = [
                s for s in rows
                if s.get("owner_group") == group
                or any(h.get("to_group") == group and h.get("sample_code") == s["code"]
                       and h.get("status") in OPEN_HANDOVER_STATUSES for h in data["handovers"])
                or any(c.get("group") == group and c.get("sample_code") == s["code"]
                       and c.get("status") == "冲突待处理" for c in data["claims"])
            ]
        if individual:
            kw = individual.strip()
            rows = [s for s in rows if kw in str(s.get("individual", ""))]
        if box_id:
            rows = [s for s in rows if s.get("box_id") == box_id or s.get("box_code") == box_id]
        if state:
            rows = [s for s in rows if s.get("state") == state]
        if keyword:
            kw = keyword.strip().casefold()
            rows = [
                s for s in rows
                if kw in str(s.get("code", "")).casefold()
                or kw in str(s.get("individual", "")).casefold()
            ]
        return [self.sample_detail(s["code"], _data=data) for s in rows]

    def sample_detail(self, code: str, *, _data: dict | None = None) -> dict[str, Any] | None:
        data = _data or self.load()
        sample = self._sample(data, code)
        if sample is None:
            return None
        handovers = [h for h in data["handovers"] if h["sample_code"] == code]
        claims = [c for c in data["claims"] if c["sample_code"] == code]
        conflicts = [c for c in data["conflicts"] if c["sample_code"] == code]
        receipts = [r for r in data["receipts"] if r["sample_code"] == code]
        results = [r for r in data["results"] if r["sample_code"] == code]
        verifications = [v for v in data["verifications"] if v["sample_code"] == code]
        supplements = [s for s in data["supplements"] if s["sample_code"] == code]
        box = self._box(data, sample["box_id"])
        return {
            **sample,
            "box": box,
            "handovers": handovers,
            "claims": claims,
            "conflicts": conflicts,
            "receipts": receipts,
            "results": results,
            "verifications": verifications,
            "supplements": supplements,
        }

    def individual_trace(self, individual: str) -> dict[str, Any]:
        data = self.load()
        kw = individual.strip()
        samples = [s for s in data["samples"] if kw in str(s.get("individual", ""))]
        details = [self.sample_detail(s["code"], _data=data) for s in samples]
        final = None
        for d in details:
            if d.get("owner_group"):
                final = {
                    "sample_code": d["code"],
                    "individual": d["individual"],
                    "owner_group": d["owner_group"],
                    "owner_name": group_label(d["owner_group"]),
                    "owner_bench": bench_label(d["owner_group"]),
                    "receipt": self._receipt(data, d.get("owner_receipt_id")),
                    "verification": next((v for v in data["verifications"] if v["id"] == d.get("verification_id")), None),
                    "result": next((r for r in data["results"] if r["id"] == d.get("result_id")), None),
                }
                break
        return {"individual": kw, "samples": details, "final_receiver": final}

    def duplicate_check(self, group: str, box_id: str | None = None) -> dict[str, Any]:
        data = self.load()
        if group not in GROUPS:
            return {"ok": False, "message": f"未知检测组：{group}", "code": "UNKNOWN_GROUP"}
        samples = data["samples"]
        if box_id:
            box = self._box(data, box_id)
            if box is None:
                return {"ok": False, "message": f"冷藏箱不存在：{box_id}", "code": "NOT_FOUND"}
            samples = [s for s in samples if s["box_id"] == box["id"]]
        items, duplicates = [], []
        for s in samples:
            ho = next((h for h in data["handovers"] if h["id"] == s.get("active_handover_id")), None)
            reasons = []
            claimable = True
            if s.get("owner_group"):
                if s["owner_group"] != group:
                    claimable = False
                    rc = self._receipt(data, s.get("owner_receipt_id"))
                    reasons.append(f"{s['code']} 已由{group_label(s['owner_group'])}确认接收（{rc['no'] if rc else '归属回执'}），每支样本仅允许一个检测组接收")
                    duplicates.append({"code": s["code"], "owner_group": s["owner_group"],
                                       "owner_name": group_label(s["owner_group"]), "box_id": s["box_id"]})
                else:
                    claimable = False
                    own_rc = self._receipt(data, s.get("owner_receipt_id"))
                    reasons.append(
                        f"{s['code']} 已由贵组确认接收（{own_rc['no'] if own_rc else '归属回执'}），不可重复索取"
                    )
            elif s.get("seal_status") != "完整":
                claimable = False
                reasons.append(f"{s['code']} 封签状态为「{s.get('seal_status')}」，补核通过前不可领取")
            elif ho and ho.get("status") in OPEN_HANDOVER_STATUSES and ho.get("to_group") != group:
                claimable = False
                reasons.append(f"{s['code']} 存在{group_label(ho['to_group'])}未闭合交件 {ho['id']}，需先确认收件或交还")
            elif ho and ho.get("status") in OPEN_HANDOVER_STATUSES and ho.get("to_group") == group:
                claimable = False
                reasons.append(f"{s['code']} 已交至贵组检测台待收件确认，请在检测台执行收件确认")
            items.append({
                "code": s["code"], "box_id": s["box_id"], "box_code": s.get("box_code"),
                "individual": s["individual"], "state": s["state"],
                "owner_group": s.get("owner_group"),
                "seal_status": s.get("seal_status"),
                "claimable_by_group": group, "claimable": claimable,
                "reasons": reasons,
            })
        return {"ok": True, "group": group, "group_name": GROUPS[group]["name"],
                "box_id": box_id, "items": items, "duplicates": duplicates,
                "checked_at": now_cn()}

    # ───────────────────────── 释放闸门（供救护服务只读调用） ─────────────────────────
    def release_gate_for_rescue(self, rescue_entry: dict[str, Any]) -> dict[str, Any]:
        individual = str(rescue_entry.get("救护对象", "")).strip()
        data = store.load_domain(DOMAIN)
        if not data:
            return {"has_transfer": False, "can_release": None, "reasons": [], "targets": []}
        samples = [s for s in data["samples"] if s.get("individual") == individual]
        if not samples:
            return {"has_transfer": False, "can_release": None, "reasons": [], "targets": []}

        targets = [s for s in samples if s.get("release_check") or "放归" in str(s.get("purpose", ""))] or samples
        reasons: list[str] = []
        views: list[dict[str, Any]] = []
        rescue_id = rescue_entry.get("id")
        for s in targets:
            receipt = self._receipt(data, s.get("owner_receipt_id"))
            verification = next((v for v in data["verifications"] if v["id"] == s.get("verification_id")), None)
            result = next((r for r in data["results"] if r["id"] == s.get("result_id")), None)
            owner = s.get("owner_group")
            view = {
                "sample_code": s["code"], "individual": s["individual"],
                "purpose": s.get("purpose"), "release_check": bool(s.get("release_check")),
                "state": s["state"], "seal_status": s.get("seal_status"),
                "owner_group": owner, "owner_name": group_label(owner) if owner else None,
                "owner_bench": bench_label(owner) if owner else None,
                "receipt": receipt, "result": result, "verification": verification,
                "identity_confirmed": bool(s.get("identity_confirmed")),
                "satisfied": False,
            }
            if not owner or not receipt:
                reasons.append(f"核验样本 {s['code']} 尚无检测组确认接收（检测归属未成立）")
            if s.get("seal_status") != "完整":
                reasons.append(f"核验样本 {s['code']} 封签状态为「{s.get('seal_status')}」，不能作为已验收样本解除拦截")
            if not s.get("identity_confirmed"):
                reasons.append(f"样本台尚未确认 {s['code']} 属于当前救护个体 {individual}")
            if not verification:
                reasons.append(f"样本台尚未就 {s['code']} 交回本次放归核验结论")
            elif verification.get("conclusion") != "合格":
                reasons.append(f"{s['code']} 本次核验结论为「{verification.get('conclusion')}」，不是合格核验")
            elif verification.get("rescue_id") != rescue_id:
                reasons.append(f"{s['code']} 的合格核验不属于救护记录 #{rescue_id}（{individual}）本次放归，不能代用")
            if owner and receipt and s.get("identity_confirmed") and verification \
                    and verification.get("conclusion") == "合格" and verification.get("rescue_id") == rescue_id \
                    and s.get("seal_status") == "完整":
                view["satisfied"] = True
            views.append(view)
        can_release = all(v["satisfied"] for v in views)
        return {"has_transfer": True, "can_release": can_release, "reasons": reasons,
                "individual": individual, "rescue_id": rescue_id, "targets": views}

    def build_release_receipt(self, rescue_entry: dict[str, Any], gate: dict[str, Any]) -> dict[str, Any]:
        target = next((v for v in gate.get("targets", []) if v.get("satisfied")), gate["targets"][0])
        data = self.load()
        box = next((b for b in data["boxes"] if any(s["code"] == target["sample_code"] for s in data["samples"] if s["box_id"] == b["id"])), None)
        stamp = now_cn()
        return {
            "回执编号": f"FR-RESCUE-{rescue_entry.get('id')}-{datetime.now(CN_TZ).strftime('%Y%m%d%H%M%S')}",
            "回执类型": "放归回执（含本次检测归属）",
            "救护记录ID": rescue_entry.get("id"),
            "救护对象": target.get("individual") or rescue_entry.get("救护对象"),
            "值班医生": rescue_entry.get("救护人", ""),
            "放归时间": stamp,
            "放归地点": rescue_entry.get("发现地点", ""),
            "本次核验样本": target["sample_code"],
            "样本归属救护个体": target.get("individual"),
            "实际检测归属组": target.get("owner_name"),
            "实际检测台": target.get("owner_bench"),
            "检测归属回执号": (target.get("receipt") or {}).get("no"),
            "接收时间": (target.get("receipt") or {}).get("received_at"),
            "检测结果编号": (target.get("result") or {}).get("no"),
            "检测结论": (target.get("result") or {}).get("conclusion"),
            "核验单编号": (target.get("verification") or {}).get("no"),
            "核验结论": (target.get("verification") or {}).get("conclusion"),
            "核验说明": (target.get("verification") or {}).get("summary"),
            "箱签收留存": (
                f"冷藏箱 {box['code'] if box else '—'} 由{group_label(box.get('signed_by_group')) if box else '—'} "
                f"于 {box.get('signed_at') if box else '—'} 从运输员 {box.get('received_from', '—')} 签收"
                if box else "—"
            ),
            "链路说明": "箱级签收与样本级交接分别留痕；本次放归实际采用的检测归属以检测归属回执为准，不以箱签收组代替。",
        }

    def release_board(self) -> list[dict[str, Any]]:
        data = self.load()
        rescue_rows = store.rows("rescue_record")
        board = []
        for r in rescue_rows:
            gate = self.release_gate_for_rescue(r)
            if not gate["has_transfer"]:
                continue
            board.append({
                "rescue_id": r["id"],
                "救护对象": r.get("救护对象"),
                "status": r.get("status"),
                "康复状态": r.get("康复状态"),
                "救护人": r.get("救护人"),
                "rehab_ready": r.get("康复状态") == "完全康复",
                "can_release": gate["can_release"],
                "reasons": gate["reasons"],
                "targets": gate["targets"],
                "release_receipt": r.get("放归回执"),
            })
        return board

    # ───────────────────────── 动作：领取/冲突 ─────────────────────────
    def claim_sample(self, code: str, group: str, person: str = "", note: str = "") -> dict[str, Any]:
        if group not in GROUPS:
            return self._fail(f"未知检测组「{group}」，仅支持实验组甲(A)/实验组乙(B)", "UNKNOWN_GROUP")

        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            gname = GROUPS[group]["name"]
            if sample.get("owner_group"):
                if sample["owner_group"] == group:
                    rc = self._receipt(data, sample.get("owner_receipt_id"))
                    return self._fail(
                        f"{code} 已由{gname}确认接收（回执 {rc['no'] if rc else sample.get('owner_receipt_id')}），不能重复领取",
                        "ALREADY_OWNED",
                    )
                rc = self._receipt(data, sample.get("owner_receipt_id"))
                return self._fail(
                    f"{code} 已由{group_label(sample['owner_group'])}确认接收（回执 {rc['no'] if rc else ''}）；"
                    "每支样本只允许一个检测组确认接收，乙组不能重复索取",
                    "OWNED_BY_OTHER",
                    payload={"owner_group": sample["owner_group"], "receipt": rc},
                )
            if sample.get("seal_status") != "完整":
                return self._fail(
                    f"{code} 封签状态为「{sample.get('seal_status')}」：已保留待核并登记补证，"
                    "封签补核通过前不能领取，也不能向实验室声称已验收到",
                    "SEAL_NOT_READY",
                )
            ho = next((h for h in data["handovers"] if h["id"] == sample.get("active_handover_id")), None)
            if ho and ho.get("status") in OPEN_HANDOVER_STATUSES:
                if ho.get("to_group") == group:
                    return self._fail(
                        f"{code} 已由交件处签给{GROUPS[group]['bench']}（交件单 {ho['id']}），"
                        "请在检测台执行「收件确认」，无需从交接页重复领取",
                        "USE_BENCH_CONFIRM",
                        payload={"handover": ho},
                    )
                # 冲突：实物已当面交给他组检测台、交件处已签号，但收件确认未传回；
                # 同时本组又从交接页发起领取 → 登记冲突，不直接转移归属。
                existing = next(
                    (c for c in data["claims"]
                     if c["sample_code"] == code and c["group"] == group and c["status"] == "冲突待处理"),
                    None,
                )
                if existing:
                    return self._ok(
                        f"{gname}对 {code} 的领取申请已在冲突处理中（领取单 {existing['id']}），"
                        f"等待{group_label(ho['to_group'])}检测台确认收件或实际交还",
                        "CONFLICT_EXISTS", payload={"claim": existing},
                    )
                seq = self._next_seq(data, "claim")
                claim_id = f"CL-{code}-{group}-{seq:03d}"
                conflict_seq = self._next_seq(data, "conflict")
                conflict_id = f"CF-{code}-{conflict_seq:03d}"
                claim = {
                    "id": claim_id, "sample_code": code, "group": group,
                    "person": person or GROUPS[group]["leader"],
                    "via": "交接页发起领取", "at": now_cn(),
                    "status": "冲突待处理", "conflict_id": conflict_id,
                    "note": note,
                }
                conflict = {
                    "id": conflict_id, "sample_code": code, "raised_at": now_cn(),
                    "type": "签收实物与仍可交接名单冲突",
                    "description": (
                        f"交件处已签署 {code} 样本号并当面交{group_label(ho['to_group'])}检测台"
                        f"（交件单 {ho['id']}，收件确认未传回）；同时{gname}从交接页发起领取。"
                        "在他组检测台确认收件或实际交还前，归属不能转移。"
                    ),
                    "active_handover_id": ho["id"],
                    "active_handover_to_group": ho["to_group"],
                    "claim_id": claim_id, "claim_group": group,
                    "status": "待裁决", "resolution": None, "resolved_at": None,
                }
                data["claims"].append(claim)
                data["conflicts"].append(conflict)
                sample["state"] = STATE_CONFLICT
                sample["state_note"] = f"与{group_label(ho['to_group'])}未闭合交件冲突，{gname}领取申请待裁决"
                self._append(sample["chain"], now_cn(), "领取冲突登记", f"{gname} {claim['person']}",
                             f"{gname}从交接页发起领取 {code}（{claim_id}），与未闭合交件单 {ho['id']} 冲突（{conflict_id}）。",
                             claim_id=claim_id, conflict_id=conflict_id)
                self._append(ho.get("chain", ho.setdefault("chain", [])), now_cn(), "冲突关联", "系统",
                             f"交件单 {ho['id']} 被{ gname}领取申请 {claim_id} 关联，等待检测台裁决。",
                             conflict_id=conflict_id)
                return self._ok(
                    f"已登记{gname}对 {code} 的领取（{claim_id}），并生成冲突单 {conflict_id}："
                    f"{group_label(ho['to_group'])}的原交件尚未闭合。请由甲台确认收件，或实际交还后乙组沿原转交领取。",
                    "CONFLICT_REGISTERED", payload={"claim": claim, "conflict": conflict, "sample": self.sample_detail(code, _data=data)},
                )
            # 无未闭合交件：沿原转交链路领取并即时形成检测归属回执
            return self._assign_receipt(data, sample, group, person, note, via="交接页领取",
                                        route_note=self._route_note(data, sample))

        return self._run(fn)

    def _route_note(self, data: dict, sample: dict) -> str:
        box = self._box(data, sample["box_id"])
        prev = [h for h in data["handovers"] if h["sample_code"] == sample["code"]]
        parts = [f"冷藏箱 {box['code'] if box else sample.get('box_code')}"]
        if box:
            parts.append(f"{group_label(box.get('signed_by_group'))} {box.get('signed_at','')[:16]} 从运输员签收")
        if prev:
            last = prev[-1]
            parts.append(f"原交件单 {last['id']}→{group_label(last['to_group'])}（{last['status']}）")
        parts.append("交件处交接页沿原链路发放")
        return " → ".join(parts)

    def _assign_receipt(self, data: dict, sample: dict, group: str, person: str, note: str,
                         *, via: str, route_note: str) -> dict[str, Any]:
        """唯一归属落账：生成交件单+检测归属回执，更新样本 owner。"""
        seq = self._next_seq(data, "receipt")
        stamp = now_cn()
        ho_id = f"HO-{datetime.now(CN_TZ).strftime('%Y%m%d')}-{len(data['handovers']) + 1:03d}"
        receipt_no = f"DG-RC-{sample['code']}-{group}-{seq:03d}"
        receiver = person or GROUPS[group]["leader"]
        ho = {
            "id": ho_id, "sample_code": sample["code"], "box_id": sample["box_id"],
            "box_code": sample.get("box_code"), "individual": sample["individual"],
            "from_point": "样本交件处（交接页）", "from_clerk": DESK["clerk"],
            "handover_mode": "交接页领取", "signed_sample_no": sample["code"],
            "signed_at": stamp, "to_group": group, "to_bench": GROUPS[group]["bench"],
            "status": "检测台已收件", "status_note": f"{via}，检测组确认接收",
            "receipt_no": receipt_no, "receipt_at": stamp, "receipt_person": receiver,
            "returned_at": None, "return_person": None, "return_reason": None, "closed_at": stamp,
            "route_note": route_note, "chain": [],
        }
        receipt = {
            "id": f"RC-{sample['code']}-{group}-{seq:03d}", "no": receipt_no,
            "kind": "检测归属回执", "sample_code": sample["code"],
            "individual": sample["individual"], "rescue_id": sample.get("rescue_id"),
            "box_id": sample["box_id"], "box_code": sample.get("box_code"),
            "group": group, "group_name": GROUPS[group]["name"], "bench": GROUPS[group]["bench"],
            "handover_id": ho_id, "received_at": stamp, "receiver": receiver,
            "via": via, "route_note": route_note, "note": note,
        }
        data["handovers"].append(ho)
        data["receipts"].append(receipt)
        sample["owner_group"] = group
        sample["owner_receipt_id"] = receipt["id"]
        sample["owner_confirmed_at"] = stamp
        sample["active_handover_id"] = ho_id
        sample["state"] = STATE_RECEIVED
        sample["state_note"] = f"已由{GROUPS[group]['name']}（{GROUPS[group]['bench']}）确认接收，归属回执 {receipt_no}"
        self._append(sample["chain"], stamp, "检测归属回执", f"{GROUPS[group]['name']} {receiver}",
                     f"{via} {sample['code']}：{GROUPS[group]['bench']} 确认接收，回执 {receipt_no}。{route_note}",
                     receipt_id=receipt["id"], receipt_no=receipt_no, handover_id=ho_id, group=group)
        self._append(ho["chain"], stamp, "收件确认", f"{GROUPS[group]['bench']} {receiver}",
                     f"检测台确认收到样本 {sample['code']}，出具检测归属回执 {receipt_no}。",
                     receipt_no=receipt_no)
        # 闭合该样本残留冲突/申请
        for c in data["conflicts"]:
            if c["sample_code"] == sample["code"] and c["status"] == "待裁决":
                c["status"] = f"已裁决-归属{GROUPS[group]['name']}"
                c["resolution"] = f"{via}后由{GROUPS[group]['name']}确认接收"
                c["resolved_at"] = stamp
        for c in data["claims"]:
            if c["sample_code"] == sample["code"] and c["status"] == "冲突待处理":
                c["status"] = "已受理-沿原转交领取" if c["group"] == group else "已拒绝-样本已由他组接收"
        return self._ok(
            f"{GROUPS[group]['name']}已接收 {sample['code']}，检测归属回执 {receipt_no}；"
            f"该样本此后仅可由{GROUPS[group]['name']}提交检测结果。",
            "RECEIVED", payload={"receipt": receipt, "handover": ho, "sample": self.sample_detail(sample["code"], _data=data)},
        )

    # ───────────────────────── 动作：检测台收件确认 / 交还 ─────────────────────────
    def confirm_handover(self, ho_id: str, group: str = "", person: str = "") -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            ho = self._handover(data, ho_id)
            if ho is None:
                return self._fail(f"交件单 {ho_id} 不存在", "NOT_FOUND")
            if ho.get("status") != "待收件确认":
                return self._fail(f"交件单 {ho_id} 当前状态为「{ho.get('status')}」，不能再执行收件确认", "INVALID_STATE",
                                  payload={"handover": ho})
            target = ho["to_group"]
            if group and group != target:
                return self._fail(
                    f"交件单 {ho_id} 的目标检测台是{GROUPS[target]['bench']}，"
                    f"{group_label(group)}无权替该台确认收件", "FORBIDDEN_GROUP",
                )
            sample = self._sample(data, ho["sample_code"])
            if sample is None:
                return self._fail(f"交件单关联样本 {ho['sample_code']} 不存在", "NOT_FOUND")
            if sample.get("seal_status") != "完整":
                return self._fail(f"{sample['code']} 封签状态异常（{sample.get('seal_status')}），不得确认收件验收", "SEAL_NOT_READY")
            stamp = now_cn()
            seq = self._next_seq(data, "receipt")
            receipt_no = f"DG-RC-{sample['code']}-{target}-{seq:03d}"
            receiver = person or GROUPS[target]["leader"]
            ho["status"] = "检测台已收件"
            ho["receipt_no"] = receipt_no
            ho["receipt_at"] = stamp
            ho["receipt_person"] = receiver
            ho["closed_at"] = stamp
            receipt = {
                "id": f"RC-{sample['code']}-{target}-{seq:03d}", "no": receipt_no,
                "kind": "检测归属回执", "sample_code": sample["code"],
                "individual": sample["individual"], "rescue_id": sample.get("rescue_id"),
                "box_id": sample["box_id"], "box_code": sample.get("box_code"),
                "group": target, "group_name": GROUPS[target]["name"], "bench": GROUPS[target]["bench"],
                "handover_id": ho["id"], "received_at": stamp, "receiver": receiver,
                "via": "检测台收件确认", "route_note": ho.get("route_note", ""), "note": "",
            }
            data["receipts"].append(receipt)
            sample["owner_group"] = target
            sample["owner_receipt_id"] = receipt["id"]
            sample["owner_confirmed_at"] = stamp
            sample["state"] = STATE_RECEIVED
            sample["state_note"] = f"甲组检测台收件确认已传回，归属回执 {receipt_no}" if target == "A" else f"检测台收件确认，归属回执 {receipt_no}"
            self._append(sample["chain"], stamp, "检测台收件确认", f"{GROUPS[target]['bench']} {receiver}",
                         f"检测台收件确认传回：{sample['code']} 已由{GROUPS[target]['name']}实际接收，出具检测归属回执 {receipt_no}。",
                         receipt_id=receipt["id"], receipt_no=receipt_no, handover_id=ho["id"], group=target)
            self._append(ho["chain"], stamp, "收件确认", f"{GROUPS[target]['bench']} {receiver}",
                         f"收件确认已传回，回执 {receipt_no}。", receipt_no=receipt_no)
            # 裁决冲突：他组待处理领取一律拒绝
            for c in data["conflicts"]:
                if c["sample_code"] == sample["code"] and c["status"] == "待裁决":
                    c["status"] = f"已裁决-确认收件归属{GROUPS[target]['name']}"
                    c["resolution"] = f"{GROUPS[target]['bench']}确认收件，样本唯一归属{GROUPS[target]['name']}"
                    c["resolved_at"] = stamp
            for c in data["claims"]:
                if c["sample_code"] == sample["code"] and c["status"] == "冲突待处理":
                    c["status"] = "已拒绝-他组已确认接收" if c["group"] != target else "已受理-本台确认收件"
            return self._ok(
                f"{GROUPS[target]['bench']}已确认接收 {sample['code']}，检测归属回执 {receipt_no}；"
                f"其他检测组不能再领取或用该样本产生结果。",
                "RECEIVED", payload={"receipt": receipt, "handover": ho, "sample": self.sample_detail(sample["code"], _data=data)},
            )

        return self._run(fn)

    def return_handover(self, ho_id: str, reason: str = "", person: str = "", group: str = "") -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            ho = self._handover(data, ho_id)
            if ho is None:
                return self._fail(f"交件单 {ho_id} 不存在", "NOT_FOUND")
            if ho.get("status") != "待收件确认":
                return self._fail(f"交件单 {ho_id} 当前状态为「{ho.get('status')}」，无需交还", "INVALID_STATE",
                                  payload={"handover": ho})
            target = ho["to_group"]
            if group and group != target:
                return self._fail(f"只有交件目标 {GROUPS[target]['bench']} 可以执行交还", "FORBIDDEN_GROUP")
            sample = self._sample(data, ho["sample_code"])
            if sample is None:
                return self._fail(f"交件单关联样本 {ho['sample_code']} 不存在", "NOT_FOUND")
            stamp = now_cn()
            reason_text = reason.strip() or "检测台核对后确认未收件，实物当面交还样本交件处，改由负责人安排其他检测组承接"
            who = person or GROUPS[target]["leader"]
            ho["status"] = "检测台未收件已交还"
            ho["returned_at"] = stamp
            ho["return_person"] = who
            ho["return_reason"] = reason_text
            ho["closed_at"] = stamp
            sample["active_handover_id"] = None
            sample["state"] = STATE_RETURNED
            sample["state_note"] = f"{GROUPS[target]['bench']}确认未收件并已实际交还；可沿原转交链路改派领取"
            self._append(sample["chain"], stamp, "检测台交还", f"{GROUPS[target]['bench']} {who}",
                         f"{GROUPS[target]['bench']}未确认收件并将 {sample['code']} 实际交还交件处。原因：{reason_text}；原交件单 {ho['id']} 保留可核实。",
                         handover_id=ho["id"], returned=True)
            self._append(ho["chain"], stamp, "未收件交还", f"{GROUPS[target]['bench']} {who}",
                         f"检测台确认未收件，样本已实际交还。原因：{reason_text}")
            for c in data["conflicts"]:
                if c["sample_code"] == sample["code"] and c["status"] == "待裁决":
                    c["status"] = f"已裁决-{GROUPS[target]['name']}确认未收件并交还"
                    c["resolution"] = reason_text
                    c["resolved_at"] = stamp
            for c in data["claims"]:
                if c["sample_code"] == sample["code"] and c["status"] == "冲突待处理":
                    c["status"] = "已放行-可沿原转交领取"
                    c["released_at"] = stamp
            return self._ok(
                f"{GROUPS[target]['bench']}已把 {sample['code']} 实际交还（{ho_id} 留痕）；"
                "原交件记录仍可在样本台核实，乙组现在可以沿原转交链路领取。",
                "RETURNED", payload={"handover": ho, "sample": self.sample_detail(sample["code"], _data=data)},
            )

        return self._run(fn)

    # ───────────────────────── 动作：检测结果 ─────────────────────────
    def submit_result(self, code: str, group: str, payload: dict[str, Any]) -> dict[str, Any]:
        if group not in GROUPS:
            return self._fail(f"未知检测组「{group}」", "UNKNOWN_GROUP")

        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            owner = sample.get("owner_group")
            if owner != group:
                if owner:
                    owner_rc = self._receipt(data, sample.get("owner_receipt_id"))
                    rc_no = owner_rc["no"] if owner_rc else sample.get("owner_receipt_id")
                    return self._fail(
                        f"{code} 的检测归属是{group_label(owner)}（回执 {rc_no}），"
                        f"{GROUPS[group]['name']}无权用该样本产生检测结果",
                        "NOT_OWNER",
                    )
            ho = next((h for h in data["handovers"] if h["id"] == sample.get("active_handover_id")), None)
            if not owner:
                hint = ""
                if ho and ho.get("status") in OPEN_HANDOVER_STATUSES:
                    hint = f"原交件单 {ho['id']}（→{group_label(ho['to_group'])}）尚未闭合，检测台未实际交还前，"
                return self._fail(
                    f"{hint}{GROUPS[group]['name']}尚未确认接收 {code}，不能用这支样本产生检测结果；"
                    "请先完成领取/收件确认，或等待原检测台交还后沿原转交领取",
                    "RESULT_BLOCKED_NOT_RECEIVED",
                )
            seq = self._next_seq(data, "result")
            stamp = now_cn()
            conclusion = str(payload.get("conclusion") or "合格").strip()
            verdict = str(payload.get("verdict") or ("合格" if conclusion in ("合格", "匹配") else "不合格")).strip()
            result = {
                "id": f"TR-{code}-{seq:03d}", "no": f"TR-{code}-{seq:03d}",
                "sample_code": code, "group": group, "group_name": GROUPS[group]["name"],
                "bench": GROUPS[group]["bench"],
                "method": str(payload.get("method") or "遗传身份核验：mtDNA COI 测序 + 12 个微卫星位点比对").strip(),
                "conclusion": conclusion, "verdict": verdict,
                "summary": str(payload.get("summary") or f"检测结果：{code} 与来源个体 {sample['individual']} 遗传档案匹配，{conclusion}").strip(),
                "operator": str(payload.get("operator") or GROUPS[group]["leader"]).strip(),
                "submitted_at": stamp,
                "purpose": str(payload.get("purpose") or sample.get("purpose") or "遗传检测").strip(),
                "rescue_id": sample.get("rescue_id"),
                "verification_id": sample.get("verification_id"),
            }
            data["results"].append(result)
            sample["result_id"] = result["id"]
            self._append(sample["chain"], stamp, "提交检测结果", f"{GROUPS[group]['bench']} {result['operator']}",
                         f"提交检测结果 {result['no']}：{result['method']}；结论「{conclusion}」。用途：{result['purpose']}。",
                         result_id=result["id"], result_no=result["no"], group=group)
            return self._ok(f"{GROUPS[group]['name']}已提交 {code} 的检测结果 {result['no']}（{conclusion}），已挂接本次核验用途。",
                            "RESULT_SUBMITTED", payload={"result": result, "sample": self.sample_detail(code, _data=data)})

        return self._run(fn)

    # ───────────────────────── 动作：封签补证 ─────────────────────────
    def supplement_seal(self, code: str, new_seal_no: str, evidence: str, operator: str = "") -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            if sample.get("seal_status") == "完整":
                return self._fail(f"{code} 封签完整，无需补证；如封签损坏请先登记异常", "INVALID_STATE")
            seq = self._next_seq(data, "supplement")
            stamp = now_cn()
            seal_no = new_seal_no.strip() or f"FS-{code}-补{seq:02d}"
            rec = {
                "id": f"BS-{code}-{seq:03d}", "no": f"BS-{code}-{seq:03d}",
                "sample_code": code, "old_seal_no": sample.get("seal_no") or "（缺失）",
                "new_seal_no": seal_no, "evidence": evidence.strip() or "现场重新施加防伪封签并拍照留档，交接双方签字",
                "operator": operator or SAMPLE_BENCH["staff"], "at": stamp,
                "status": "待样本台封签复核",
            }
            data["supplements"].append(rec)
            sample["seal_no"] = seal_no
            sample["seal_status"] = STATE_SEAL_SUPPLEMENTED
            sample["state"] = STATE_SEAL_SUPPLEMENTED
            sample["state_note"] = f"已登记补证 {rec['no']}（新封签 {seal_no}），待样本台封签复核通过"
            sample["seal_evidence"] = f"{sample.get('seal_evidence','')}；补证：{rec['evidence']}".strip("；")
            self._append(sample["chain"], stamp, "封签补证", f"样本台 {rec['operator']}",
                         f"S24 缺封签保留待核期间登记补证 {rec['no']}：补施封签 {seal_no}，证据：{rec['evidence']}。补核通过前仍不得验收。",
                         supplement_id=rec["id"], seal_no=seal_no)
            return self._ok(f"{code} 的封签补证已登记（{rec['no']}，新封签 {seal_no}），样本继续保留待核，等待样本台复核。",
                            "SUPPLEMENTED", payload={"supplement": rec, "sample": self.sample_detail(code, _data=data)})

        return self._run(fn)

    def recheck_seal(self, code: str, passed: bool, note: str = "", operator: str = "") -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            if sample.get("seal_status") == "完整" and not data["supplements"]:
                return self._fail(f"{code} 封签本就完整", "INVALID_STATE")
            stamp = now_cn()
            who = operator or SAMPLE_BENCH["staff"]
            if passed:
                sample["seal_status"] = "完整"
                sample["state"] = STATE_IN_BOX if not sample.get("owner_group") else STATE_RECEIVED
                sample["state_note"] = "封签补核通过，封签与编号核对一致，可正常交接"
                self._append(sample["chain"], stamp, "封签复核通过", f"样本台 {who}",
                             f"封签补核通过（{note or '新封签与记录一致、外观完好'}），{code} 恢复可交接状态。")
                return self._ok(f"{code} 封签补核通过，已恢复可交接；此前缺封签期间未产生任何实验室验收记录。",
                                "SEAL_RECHECK_PASSED", payload={"sample": self.sample_detail(code, _data=data)})
            sample["seal_status"] = STATE_SEAL_PENDING
            sample["state"] = STATE_SEAL_PENDING
            sample["state_note"] = "封签补核未通过，继续保留待核并补证"
            self._append(sample["chain"], stamp, "封签复核异常", f"样本台 {who}",
                         f"封签补核未通过：{note or '封签仍无法核对'}；继续保留待核、补充证据。")
            return self._ok(f"{code} 封签复核未通过，继续保留待核并补证。", "SEAL_RECHECK_FAILED",
                            payload={"sample": self.sample_detail(code, _data=data)})

        return self._run(fn)

    # ───────────────────────── 动作：样本台身份确认 + 合格核验 ─────────────────────────
    def confirm_identity(self, code: str, individual: str = "", operator: str = "", match: bool = True) -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            if not sample.get("owner_group"):
                return self._fail(
                    f"{code} 还没有检测组确认接收，样本台不能做归属确认；未验收样本不得进入个体核验",
                    "NOT_RECEIVED",
                )
            if not match:
                return self._fail(f"样本台比对发现 {code} 与登记个体 {sample['individual']} 不一致，已冻结核验", "IDENTITY_MISMATCH")
            if individual and individual.strip() != sample["individual"]:
                return self._fail(
                    f"交接随样携带的归属个体是「{sample['individual']}」，与工作台当前个体「{individual}」不一致，不能确认",
                    "INDIVIDUAL_MISMATCH",
                )
            stamp = now_cn()
            who = operator or SAMPLE_BENCH["staff"]
            sample["identity_confirmed"] = True
            sample["identity_confirmed_at"] = stamp
            self._append(sample["chain"], stamp, "样本归属确认", f"样本台 {who}",
                         f"样本台逐支核对 {code} 管号、样本号与封签，确认该样本实际归属救护个体 {sample['individual']}（随试样交接信息一致）。",
                         individual=sample["individual"])
            return self._ok(f"样本台已确认 {code} 属于当前救护个体 {sample['individual']}，可交回核验结论。",
                            "IDENTITY_CONFIRMED", payload={"sample": self.sample_detail(code, _data=data)})

        return self._run(fn)

    def issue_verdict(self, code: str, payload: dict[str, Any]) -> dict[str, Any]:
        def fn(data: dict[str, Any]) -> dict[str, Any]:
            sample = self._sample(data, code)
            if sample is None:
                return self._fail(f"样本 {code} 不存在", "NOT_FOUND")
            if not sample.get("owner_group"):
                return self._fail(f"{code} 尚无检测组真实接收，不能出具核验结论", "NOT_RECEIVED")
            if not sample.get("identity_confirmed"):
                return self._fail(f"请先在样本台确认 {code} 属于当前救护个体，再交回合格核验", "IDENTITY_NOT_CONFIRMED")
            conclusion = str(payload.get("conclusion") or "合格").strip()
            if conclusion not in ("合格", "不合格"):
                return self._fail("核验结论只能是「合格」或「不合格」", "BAD_CONCLUSION")
            rescue_id = payload.get("rescue_id", sample.get("rescue_id"))
            try:
                rescue_id = int(rescue_id) if rescue_id is not None else None
            except (TypeError, ValueError):
                rescue_id = None
            seq = self._next_seq(data, "verification")
            stamp = now_cn()
            ver = {
                "id": f"VF-{code}-{seq:03d}", "no": f"VF-{code}-{seq:03d}",
                "sample_code": code, "individual": sample["individual"],
                "rescue_id": rescue_id,
                "group": sample["owner_group"], "group_name": GROUPS[sample["owner_group"]]["name"],
                "bench": GROUPS[sample["owner_group"]]["bench"],
                "receipt_id": sample.get("owner_receipt_id"),
                "result_id": sample.get("result_id"),
                "conclusion": conclusion,
                "summary": str(payload.get("summary") or (
                    f"样本台核对样本-个体同一性，并依据{GROUPS[sample['owner_group']]['name']}检测结果，"
                    f"确认 {code} 对 {sample['individual']} 放归前本次核验结论为{conclusion}"
                )).strip(),
                "operator": str(payload.get("operator") or SAMPLE_BENCH["staff"]).strip(),
                "issued_at": stamp,
                "purpose": str(payload.get("purpose") or sample.get("purpose") or "放归前本次核验").strip(),
            }
            data["verifications"].append(ver)
            sample["verification_id"] = ver["id"]
            self._append(sample["chain"], stamp, "交回核验结论", f"样本台 {ver['operator']}",
                         f"样本台交回{conclusion}核验 {ver['no']}：{ver['summary']}；实际检测归属：{ver['group_name']}。",
                         verification_id=ver["id"], conclusion=conclusion)
            if conclusion == "合格" and rescue_id:
                data["release_receipts"].append({
                    "id": f"RR-{rescue_id}-{seq:03d}", "rescue_id": rescue_id,
                    "sample_code": code, "verification_id": ver["id"], "group": ver["group"],
                    "issued_at": stamp, "note": "合格核验已就绪，可放行救护工作台确认放归",
                })
            return self._ok(
                f"样本台已交回 {code} 的{conclusion}核验（{ver['no']}），检测归属 {ver['group_name']}；"
                + ("值班医生现在可在救护工作台继续确认放归。" if conclusion == "合格" else "核验不合格，放归拦截保持。"),
                "VERDICT_ISSUED", payload={"verification": ver, "sample": self.sample_detail(code, _data=data)},
            )

        return self._run(fn)

    # ───────────────────────── 箱签收（补录/第二箱等通用入口） ─────────────────────────
    def sign_box(self, box_id: str, group: str, person: str, transporter: str = "") -> dict[str, Any]:
        if group not in GROUPS:
            return self._fail(f"未知检测组「{group}」", "UNKNOWN_GROUP")

        def fn(data: dict[str, Any]) -> dict[str, Any]:
            box = self._box(data, box_id)
            if box is None:
                return self._fail(f"冷藏箱 {box_id} 不存在", "NOT_FOUND")
            if box.get("signed"):
                return self._fail(
                    f"冷藏箱 {box['code']} 已由{group_label(box.get('signed_by_group'))}于 {box.get('signed_at')} 签收，"
                    "箱签收记录不可改写；样本转交请走样本级交接",
                    "BOX_ALREADY_SIGNED", payload={"box": box},
                )
            stamp = now_cn()
            who = person or GROUPS[group]["leader"]
            carrier_person = transporter or box.get("transporter") or TRANSPORTER_DEFAULT
            box.update({
                "signed": True, "signed_by_group": group, "signed_by_person": who,
                "signed_at": stamp, "received_from": carrier_person, "custodian_group": group,
                "status": f"{GROUPS[group]['name']}已签收·箱内样本待逐支核验",
            })
            self._append(box["chain"], stamp, "箱签收", f"{GROUPS[group]['name']} {who}",
                         f"{GROUPS[group]['name']}当面从运输员 {carrier_person} 手中签收冷藏箱 {box['code']}。",
                         from_actor=carrier_person, to_group=group,
                         receipt_no=f"BOX-RC-{box['code']}-{group}")
            return self._ok(f"冷藏箱 {box['code']} 已由{GROUPS[group]['name']}从运输员处签收，箱级回执已留痕。",
                            "BOX_SIGNED", payload={"box": box})

        return self._run(fn)

    # ───────────────────────── 事务执行与结果封装 ─────────────────────────
    def _run(self, fn: Callable[[dict[str, Any]], dict[str, Any]]) -> dict[str, Any]:
        return self._mutate(fn)

    @staticmethod
    def _ok(message: str, code: str = "OK", payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"ok": True, "message": message, "code": code, "payload": payload}

    @staticmethod
    def _fail(message: str, code: str = "RULE_REJECTED", payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return {"ok": False, "message": message, "code": code, "payload": payload}


TRANSPORTER_DEFAULT = "马建国（保护区生物样本冷链运输员）"

transfer_service = SampleTransferService()
