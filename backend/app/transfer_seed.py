"""样本检测转交场景种子数据。

固定开场（与验收脚本/演示动线一致）：
- 冷藏箱 LX-20261202-01 已由实验组甲当面从运输员手中签收（箱签收记录永久保留）；
- 箱内 S23、S24 等待逐支核验；S23 已由交件处签样本号当面交给甲组检测台，
  但甲组检测台的收件确认尚未传回；S24 管封签缺失，保留待核、可补证；
- 第二只冷藏箱 LX-20261202-02 由实验组乙签收，箱内 S25/S26，供乙核对重复索取。
"""
from __future__ import annotations

from typing import Any


GROUPS: dict[str, dict[str, str]] = {
    "A": {
        "code": "A",
        "name": "实验组甲",
        "bench": "甲组检测台",
        "leader": "周岭",
        "desk_contact": "甲组检测台收件人",
    },
    "B": {
        "code": "B",
        "name": "实验组乙",
        "bench": "乙组检测台",
        "leader": "沈砚",
        "desk_contact": "乙组检测台收件人",
    },
}

DESK = {"code": "DESK", "name": "样本交件处", "clerk": "林禾"}
SAMPLE_BENCH = {"code": "SB", "name": "样本台", "staff": "许验"}
TRANSPORTER = "马建国（保护区生物样本冷链运输员）"


def _event(at: str, type_: str, actor: str, text: str, **extra: Any) -> dict[str, Any]:
    event = {"at": at, "type": type_, "actor": actor, "text": text}
    event.update(extra)
    return event


def build_initial_transfer() -> dict[str, Any]:
    return {
        "schema": "sample_transfer/v1",
        "scenario_date": "2026-12-02",
        "groups": list(GROUPS.values()),
        "desks": [DESK, SAMPLE_BENCH],
        # ── 冷藏箱：箱级签收与样本级交接分开留痕 ──
        "boxes": [
            {
                "id": "BOX-LX261202-01",
                "code": "LX-20261202-01",
                "name": "扎龙救护样本冷链 1 号冷藏箱",
                "temperature": "2-8°C 冷链",
                "box_seal_no": "BOX-SEAL-1107",
                "transporter": TRANSPORTER,
                "carrier": "保护区生物样本冷链专线",
                "arrived_at": "2026-12-02 08:40:00",
                "signed": True,
                "signed_by_group": "A",
                "signed_by_person": "周岭",
                "signed_at": "2026-12-02 09:05:00",
                "received_from": TRANSPORTER,
                "custodian_group": "A",
                "status": "实验组甲已签收·箱内样本逐支核验中",
                "note": "箱子由甲组当面从运输员手中签收；后续箱内样本改交乙组只产生样本级转交记录，不得改写本箱签收链路。",
                "sample_codes": ["S23", "S24"],
                "chain": [
                    _event(
                        "2026-12-02 08:40:00", "箱送达", TRANSPORTER,
                        "冷藏箱 LX-20261202-01 运抵救护样本交接区，箱封签 BOX-SEAL-1107 完整，箱温记录 4.2°C。",
                    ),
                    _event(
                        "2026-12-02 09:05:00", "箱签收", "实验组甲 周岭",
                        "实验组甲当面从运输员马建国手中签收冷藏箱 LX-20261202-01，核对箱封签完整、温度达标后签署箱单。",
                        from_actor=TRANSPORTER, to_group="A",
                        receipt_no="BOX-RC-LX261202-01-A",
                    ),
                ],
            },
            {
                "id": "BOX-LX261202-02",
                "code": "LX-20261202-02",
                "name": "扎龙救护样本冷链 2 号冷藏箱",
                "temperature": "2-8°C 冷链",
                "box_seal_no": "BOX-SEAL-1108",
                "transporter": TRANSPORTER,
                "carrier": "保护区生物样本冷链专线",
                "arrived_at": "2026-12-02 10:15:00",
                "signed": True,
                "signed_by_group": "B",
                "signed_by_person": "沈砚",
                "signed_at": "2026-12-02 10:20:00",
                "received_from": TRANSPORTER,
                "custodian_group": "B",
                "status": "实验组乙已签收·待核对箱内支数",
                "note": "乙组接下的第二箱；领取前需跨箱核对，不得重复索取其他组已确认接收的样本支。",
                "sample_codes": ["S25", "S26"],
                "chain": [
                    _event(
                        "2026-12-02 10:15:00", "箱送达", TRANSPORTER,
                        "冷藏箱 LX-20261202-02 运抵交接区，箱封签 BOX-SEAL-1108 完整。",
                    ),
                    _event(
                        "2026-12-02 10:20:00", "箱签收", "实验组乙 沈砚",
                        "实验组乙当面从运输员马建国手中签收冷藏箱 LX-20261202-02。",
                        from_actor=TRANSPORTER, to_group="B",
                        receipt_no="BOX-RC-LX261202-02-B",
                    ),
                ],
            },
        ],
        # ── 样本支：归属救护个体随试样交接 ──
        "samples": [
            {
                "id": 1,
                "code": "S23",
                "genetic_sample_id": 8,
                "box_id": "BOX-LX261202-01",
                "box_code": "LX-20261202-01",
                "individual": "丹顶鹤#ZL023",
                "rescue_id": 7,
                "individual_species": "丹顶鹤",
                "sample_type": "血液",
                "tube_no": "T-S23-01",
                "seal_no": "FS-S23-07",
                "seal_status": "完整",
                "seal_evidence": "管身封签 FS-S23-07 完好，封签编号与交接单一致",
                "collected_at": "2026-11-18 16:20:00",
                "collector": "王国栋",
                "purpose": "放归前本次遗传身份核验",
                "release_check": True,
                "state": "交件待确认",
                "state_note": "交件处已签样本号并当面交甲组检测台，检测台收件确认尚未传回",
                "owner_group": None,
                "owner_receipt_id": None,
                "owner_confirmed_at": None,
                "active_handover_id": "HO-20261202-001",
                "identity_confirmed": False,
                "identity_confirmed_at": None,
                "verification_id": None,
                "result_id": None,
                "chain": [
                    _event(
                        "2026-11-18 16:20:00", "采样登记", "王国栋",
                        "丹顶鹤#ZL023 救护时采集血液样本 S23（翼下静脉采血 2ml），登记归属个体丹顶鹤#ZL023。",
                    ),
                    _event(
                        "2026-12-02 08:40:00", "随箱到达", TRANSPORTER,
                        "S23 随冷藏箱 LX-20261202-01 冷链到达交接区，逐支核验前在箱待验。",
                        box_id="BOX-LX261202-01",
                    ),
                    _event(
                        "2026-12-02 09:18:00", "逐支核验", "交件处 林禾",
                        "逐支核验 S23：样本号、来源个体、管封签 FS-S23-07 核对一致，可进入检测转交。",
                    ),
                    _event(
                        "2026-12-02 09:32:00", "交件签号", "样本交件处 林禾",
                        "交件处已签署样本号 S23，将 S23 当面交给实验组甲的甲组检测台；交件单 HO-20261202-001 已签，检测台收件确认待传回。",
                        handover_id="HO-20261202-001", to_group="A",
                    ),
                ],
            },
            {
                "id": 2,
                "code": "S24",
                "genetic_sample_id": 9,
                "box_id": "BOX-LX261202-01",
                "box_code": "LX-20261202-01",
                "individual": "丹顶鹤#ZL024",
                "rescue_id": 8,
                "individual_species": "丹顶鹤",
                "sample_type": "血液+羽毛",
                "tube_no": "T-S24-02",
                "seal_no": "",
                "seal_status": "缺失",
                "seal_evidence": "逐支核验发现管帽封签脱落、封签编号无法核对",
                "collected_at": "2026-11-25 11:05:00",
                "collector": "王国栋",
                "purpose": "救护个体遗传档案",
                "release_check": False,
                "state": "封签待核",
                "state_note": "缺封签：先保留待核并继续补证；封签补核通过前不得向实验室声称已验收到",
                "owner_group": None,
                "owner_receipt_id": None,
                "owner_confirmed_at": None,
                "active_handover_id": None,
                "identity_confirmed": False,
                "identity_confirmed_at": None,
                "verification_id": None,
                "result_id": None,
                "chain": [
                    _event(
                        "2026-11-25 11:05:00", "采样登记", "王国栋",
                        "丹顶鹤#ZL024 救护时采集血液与脱落羽毛，样本编号 S24。",
                    ),
                    _event(
                        "2026-12-02 08:40:00", "随箱到达", TRANSPORTER,
                        "S24 随冷藏箱 LX-20261202-01 到达交接区。",
                        box_id="BOX-LX261202-01",
                    ),
                    _event(
                        "2026-12-02 09:20:00", "封签异常待核", "交件处 林禾",
                        "逐支核验发现 S24 缺管封签，按规程保留该支待核，登记补证事项；不办理检测组收件，不向实验室报已验收。",
                        abnormal=True,
                    ),
                ],
            },
            {
                "id": 3,
                "code": "S25",
                "genetic_sample_id": None,
                "box_id": "BOX-LX261202-02",
                "box_code": "LX-20261202-02",
                "individual": "朱鹮#ZH-011",
                "rescue_id": None,
                "individual_species": "朱鹮",
                "sample_type": "羽毛",
                "tube_no": "T-S25-01",
                "seal_no": "FS-S25-03",
                "seal_status": "完整",
                "seal_evidence": "封签完好",
                "collected_at": "2026-11-28 10:00:00",
                "collector": "陈小东",
                "purpose": "种群遗传档案",
                "release_check": False,
                "state": "箱内待验",
                "state_note": "随乙组签收的第二箱到达，等待逐支核验与领取",
                "owner_group": None,
                "owner_receipt_id": None,
                "owner_confirmed_at": None,
                "active_handover_id": None,
                "identity_confirmed": False,
                "identity_confirmed_at": None,
                "verification_id": None,
                "result_id": None,
                "chain": [
                    _event(
                        "2026-11-28 10:00:00", "采样登记", "陈小东",
                        "朱鹮#ZH-011 掉落羽毛样本 S25。",
                    ),
                    _event(
                        "2026-12-02 10:15:00", "随箱到达", TRANSPORTER,
                        "S25 随冷藏箱 LX-20261202-02 到达。",
                        box_id="BOX-LX261202-02",
                    ),
                ],
            },
            {
                "id": 4,
                "code": "S26",
                "genetic_sample_id": None,
                "box_id": "BOX-LX261202-02",
                "box_code": "LX-20261202-02",
                "individual": "朱鹮#ZH-012",
                "rescue_id": None,
                "individual_species": "朱鹮",
                "sample_type": "血液",
                "tube_no": "T-S26-02",
                "seal_no": "FS-S26-04",
                "seal_status": "完整",
                "seal_evidence": "封签完好",
                "collected_at": "2026-11-29 09:30:00",
                "collector": "陈小东",
                "purpose": "种群遗传档案",
                "release_check": False,
                "state": "箱内待验",
                "state_note": "随乙组签收的第二箱到达，等待逐支核验与领取",
                "owner_group": None,
                "owner_receipt_id": None,
                "owner_confirmed_at": None,
                "active_handover_id": None,
                "identity_confirmed": False,
                "identity_confirmed_at": None,
                "verification_id": None,
                "result_id": None,
                "chain": [
                    _event(
                        "2026-11-29 09:30:00", "采样登记", "陈小东",
                        "朱鹮#ZH-012 救护采血样本 S26。",
                    ),
                    _event(
                        "2026-12-02 10:15:00", "随箱到达", TRANSPORTER,
                        "S26 随冷藏箱 LX-20261202-02 到达。",
                        box_id="BOX-LX261202-02",
                    ),
                ],
            },
        ],
        # ── 交件单：箱级签收与样本级交件分离 ──
        "handovers": [
            {
                "id": "HO-20261202-001",
                "sample_code": "S23",
                "box_id": "BOX-LX261202-01",
                "box_code": "LX-20261202-01",
                "individual": "丹顶鹤#ZL023",
                "from_point": "样本交件处",
                "from_clerk": DESK["clerk"],
                "handover_mode": "当面交接",
                "signed_sample_no": "S23",
                "signed_at": "2026-12-02 09:32:00",
                "to_group": "A",
                "to_bench": GROUPS["A"]["bench"],
                "status": "待收件确认",
                "status_note": "交件处已签样本号；甲组检测台收件确认尚未传回",
                "receipt_no": None,
                "receipt_at": None,
                "receipt_person": None,
                "returned_at": None,
                "return_person": None,
                "return_reason": None,
                "closed_at": None,
                "route_note": "原转交链路：冷藏箱 LX-20261202-01（实验组甲 09:05 从运输员签收）→ 交件处 09:32 签 S23 号 → 甲组检测台",
                "chain": [
                    _event(
                        "2026-12-02 09:32:00", "交件单开立", "样本交件处 林禾",
                        "开立交件单 HO-20261202-001，交件处签署样本号 S23，目标：甲组检测台。",
                    ),
                ],
            },
        ],
        "claims": [],
        "conflicts": [],
        # 检测归属回执：仅在某检测组确认接收后生成，每支样本至多一张有效归属回执
        "receipts": [],
        "results": [],
        "verifications": [],
        "supplements": [],
        "release_receipts": [],
        "seq": {
            "claim": 0,
            "conflict": 0,
            "receipt": 0,
            "result": 0,
            "verification": 0,
            "supplement": 0,
            "release": 0,
        },
    }
