"""样本检测转交专用接口：冷藏箱签收、样本交件/领取/收件/交还、检测结果、
封签补证、样本台身份核验与放归闸门追溯。

路由前缀 /api/sample-transfer（连字符），与通用资源路由 /api/{module} 不冲突。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Query
from pydantic import BaseModel

from app.services.sample_transfer import transfer_service

router = APIRouter(prefix="/api/sample-transfer", tags=["样本检测转交"])


class TransferResult(BaseModel):
    ok: bool
    message: str
    code: str | None = None
    payload: dict[str, Any] | None = None


def _result(outcome: dict[str, Any], not_found_code: str = "NOT_FOUND") -> TransferResult:
    if outcome.get("code") == not_found_code and not outcome.get("ok"):
        raise HTTPException(status_code=404, detail=outcome["message"])
    return TransferResult(**outcome)


@router.get("/state")
def get_state() -> dict[str, Any]:
    """转交页一次拉取整份场景状态（箱、样本、交件单、冲突、回执、结果、核验）。"""
    return transfer_service.state()


@router.post("/reset")
def reset_scenario() -> dict[str, Any]:
    """恢复开场种子场景（供演示/验收脚本重复跑同一动线）。"""
    data = transfer_service.reset()
    return {"ok": True, "message": "样本检测转交场景已重置为开场状态", "data": data}


@router.get("/boxes")
def list_boxes() -> dict[str, Any]:
    data = transfer_service.load()
    return {"items": data["boxes"], "total": len(data["boxes"])}


@router.get("/boxes/{box_id}")
def get_box(box_id: str) -> dict[str, Any]:
    data = transfer_service.load()
    box = transfer_service._box(data, box_id)  # noqa: SLF001 - 同域服务
    if box is None:
        raise HTTPException(status_code=404, detail=f"冷藏箱 {box_id} 不存在")
    samples = [transfer_service.sample_detail(s["code"], _data=data)
               for s in data["samples"] if s.get("box_id") == box["id"]]
    return {"box": box, "samples": samples}


@router.post("/boxes/{box_id}/sign", response_model=TransferResult)
def sign_box(box_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.sign_box(
        box_id,
        group=str(body.get("group", "")).strip(),
        person=str(body.get("person", "")).strip(),
        transporter=str(body.get("transporter", "")).strip(),
    )
    return _result(outcome)


@router.get("/samples")
def list_samples(
    group: str | None = Query(default=None),
    individual: str | None = Query(default=None),
    box_id: str | None = Query(default=None),
    state: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = transfer_service.list_samples(
        group=group, individual=individual, box_id=box_id, state=state, keyword=keyword,
    )
    return {"items": items, "total": len(items)}


@router.get("/samples/{code}")
def get_sample(code: str) -> dict[str, Any]:
    detail = transfer_service.sample_detail(code)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"样本 {code} 不存在")
    return detail


@router.post("/samples/{code}/claims", response_model=TransferResult)
def claim_sample(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.claim_sample(
        code,
        group=str(body.get("group", "")).strip(),
        person=str(body.get("person", "")).strip(),
        note=str(body.get("note", "")).strip(),
    )
    return _result(outcome)


@router.post("/handovers/{ho_id}/confirm", response_model=TransferResult)
def confirm_handover(ho_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.confirm_handover(
        ho_id,
        group=str(body.get("group", "")).strip(),
        person=str(body.get("person", "")).strip(),
    )
    return _result(outcome)


@router.post("/handovers/{ho_id}/return", response_model=TransferResult)
def return_handover(ho_id: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.return_handover(
        ho_id,
        reason=str(body.get("reason", "")).strip(),
        person=str(body.get("person", "")).strip(),
        group=str(body.get("group", "")).strip(),
    )
    return _result(outcome)


@router.post("/samples/{code}/results", response_model=TransferResult)
def submit_result(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.submit_result(code, group=str(body.get("group", "")).strip(), payload=body)
    return _result(outcome)


@router.post("/samples/{code}/seal-supplements", response_model=TransferResult)
def supplement_seal(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.supplement_seal(
        code,
        new_seal_no=str(body.get("new_seal_no", "")).strip(),
        evidence=str(body.get("evidence", "")).strip(),
        operator=str(body.get("operator", "")).strip(),
    )
    return _result(outcome)


@router.post("/samples/{code}/seal-recheck", response_model=TransferResult)
def recheck_seal(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.recheck_seal(
        code,
        passed=bool(body.get("passed", True)),
        note=str(body.get("note", "")).strip(),
        operator=str(body.get("operator", "")).strip(),
    )
    return _result(outcome)


@router.post("/samples/{code}/identity-confirm", response_model=TransferResult)
def confirm_identity(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.confirm_identity(
        code,
        individual=str(body.get("individual", "")).strip(),
        operator=str(body.get("operator", "")).strip(),
        match=bool(body.get("match", True)),
    )
    return _result(outcome)


@router.post("/samples/{code}/verdicts", response_model=TransferResult)
def issue_verdict(code: str, body: dict[str, Any] = Body(default_factory=dict)) -> TransferResult:
    outcome = transfer_service.issue_verdict(code, payload=body)
    return _result(outcome)


@router.get("/trace")
def trace_individual(individual: str = Query(..., description="救护个体编号，如 丹顶鹤#ZL023")) -> dict[str, Any]:
    return transfer_service.individual_trace(individual)


@router.get("/release-board")
def release_board() -> dict[str, Any]:
    items = transfer_service.release_board()
    return {"items": items, "total": len(items)}


@router.get("/duplicate-check")
def duplicate_check(group: str = Query(..., pattern="^[AB]$"), box_id: str | None = Query(default=None)) -> dict[str, Any]:
    return transfer_service.duplicate_check(group, box_id)
