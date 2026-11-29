"""API مکان‌های دانشگاه — کد منبع حقیقت است، JSON فقط لایهٔ موقت ادمین."""
from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from loguru import logger
from pydantic import BaseModel, Field

from src.data import campus_places
from src.storage.repositories.user_repo import UserRepository
from src.web.security import SESSION_COOKIE_NAME

router = APIRouter()

CATEGORIES = campus_places.categories()
_CAT_IDS = {c["id"] for c in CATEGORIES}


def _require_user(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(401, "ابتدا وارد شوید")
    user = UserRepository(request.app.state.db).get_user_by_token(token)
    if not user:
        raise HTTPException(401, "نشست منقضی شده است")
    return user


def _require_admin(request: Request) -> dict:
    user = _require_user(request)
    if (user.get("role") or "") != "admin":
        raise HTTPException(403, "دسترسی ادمین لازم است")
    return user


class PlaceBody(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    cat: str
    lat: float
    lng: float
    desc: str = ""
    hours: str = ""
    tags: list[str] = []
    lines: list[str] = []
    aliases: list[str] = []
    stop_code: str = ""
    headway: int = 0
    service_start: str = ""
    service_end: str = ""
    origin_offset: int = 0


class PlacePatch(BaseModel):
    name: str | None = None
    cat: str | None = None
    lat: float | None = None
    lng: float | None = None
    desc: str | None = None
    hours: str | None = None
    tags: list[str] | None = None
    lines: list[str] | None = None
    aliases: list[str] | None = None
    stop_code: str | None = None
    headway: int | None = None
    service_start: str | None = None
    service_end: str | None = None
    origin_offset: int | None = None


def _data_dir() -> Path:
    from config.settings import settings
    return Path(settings.db_path).parent


def _overlay_file() -> Path:
    return _data_dir() / "places_overlay.json"


def _overlay_load() -> dict:
    f = _overlay_file()
    if f.exists():
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                return {"upsert": raw.get("upsert") or {}, "delete": raw.get("delete") or []}
        except Exception as e:
            logger.warning("places_overlay.json خوانده نشد: {}", e)
    return {"upsert": {}, "delete": []}


def _overlay_save(ov: dict) -> None:
    f = _overlay_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(ov, ensure_ascii=False, indent=2), encoding="utf-8")


def _catalog() -> list[dict]:
    base = {r["id"]: dict(r) for r in campus_places.records()}
    ov = _overlay_load()
    for pid in ov["delete"]:
        base.pop(pid, None)
    for pid, row in ov["upsert"].items():
        base[pid] = dict(row)
    return list(base.values())


def _row_from_body(pid: str, b: PlaceBody) -> dict:
    return {
        "id": pid, "cat": b.cat, "name": b.name.strip(),
        "lat": round(float(b.lat), 6), "lng": round(float(b.lng), 6),
        "desc": b.desc or "", "hours": b.hours or "",
        "tags": list(b.tags or []), "lines": list(b.lines or []),
        "aliases": list(b.aliases or []),
        "stop_code": (b.stop_code or "").strip(), "headway": int(b.headway or 0),
        "service_start": (b.service_start or "").strip(),
        "service_end": (b.service_end or "").strip(),
        "origin_offset": int(b.origin_offset or 0),
    }


@router.get("/map/places")
async def map_places(request: Request) -> dict:
    _require_user(request)
    rows = _catalog()
    ov = _overlay_load()
    return {
        "ok": True,
        "categories": CATEGORIES,
        "places": rows,
        "center": list(campus_places.CAMPUS_CENTER),
        "bbox": list(campus_places.CAMPUS_BBOX),
        "source": "code",
        "code_count": len(campus_places.PLACES),
        "count": len(rows),
        "groups": campus_places.groups_meta(),
        "overlay_count": len(ov["upsert"]) + len(ov["delete"]),
    }


@router.get("/map/places/diagnostics")
async def map_places_diagnostics(request: Request) -> dict:
    _require_admin(request)
    legacy = _data_dir() / "places.json"
    return {
        "ok": True,
        "module_file": campus_places.__file__,
        "code_count": len(campus_places.PLACES),
        "category_count": len(CATEGORIES),
        "served_count": len(_catalog()),
        "overlay_file": str(_overlay_file()),
        "overlay_exists": _overlay_file().exists(),
        "legacy_json_present": legacy.exists(),
        "bus_with_stop_code": sum(1 for p in campus_places.PLACES if p.cat == "bus" and p.stop_code),
    }


@router.post("/map/places")
async def map_place_add(request: Request, body: PlaceBody) -> dict:
    _require_admin(request)
    if not body.name.strip():
        raise HTTPException(400, "نام مکان الزامی است")
    if body.cat not in _CAT_IDS:
        raise HTTPException(400, "دستهٔ نامعتبر")
    if not (-90 <= body.lat <= 90 and -180 <= body.lng <= 180):
        raise HTTPException(400, "مختصات نامعتبر")
    pid = f"p_{uuid4().hex[:10]}"
    ov = _overlay_load()
    ov["upsert"][pid] = _row_from_body(pid, body)
    ov["delete"] = [x for x in ov["delete"] if x != pid]
    _overlay_save(ov)
    return {"ok": True, "id": pid, "note": "در لایهٔ موقت ذخیره شد؛ با خروجی کد دائمی‌اش کن"}


@router.patch("/map/places/{place_id}")
async def map_place_patch(request: Request, place_id: str, body: PlacePatch) -> dict:
    _require_admin(request)
    rows = {r["id"]: r for r in _catalog()}
    if place_id not in rows:
        raise HTTPException(404, "مکان یافت نشد")
    merged = dict(rows[place_id])
    for key in ("name", "cat", "desc", "hours", "tags", "lines", "aliases",
                "stop_code", "headway", "service_start", "service_end", "origin_offset"):
        val = getattr(body, key, None)
        if val is None:
            continue
        if key == "name":
            if not str(val).strip():
                raise HTTPException(400, "نام نمی‌تواند خالی باشد")
            merged[key] = str(val).strip()
        elif key == "cat":
            if val not in _CAT_IDS:
                raise HTTPException(400, "دستهٔ نامعتبر")
            merged[key] = val
        else:
            merged[key] = val
    if body.lat is not None:
        if not -90 <= body.lat <= 90:
            raise HTTPException(400, "عرض جغرافیایی نامعتبر")
        merged["lat"] = round(float(body.lat), 6)
    if body.lng is not None:
        if not -180 <= body.lng <= 180:
            raise HTTPException(400, "طول جغرافیایی نامعتبر")
        merged["lng"] = round(float(body.lng), 6)
    ov = _overlay_load()
    ov["upsert"][place_id] = merged
    ov["delete"] = [x for x in ov["delete"] if x != place_id]
    _overlay_save(ov)
    return {"ok": True, "id": place_id}


@router.delete("/map/places/{place_id}")
async def map_place_delete(request: Request, place_id: str) -> dict:
    _require_admin(request)
    if not any(r["id"] == place_id for r in _catalog()):
        raise HTTPException(404, "مکان یافت نشد")
    ov = _overlay_load()
    ov["upsert"].pop(place_id, None)
    if place_id not in ov["delete"]:
        ov["delete"].append(place_id)
    _overlay_save(ov)
    return {"ok": True, "id": place_id}


@router.get("/map/places/export")
async def map_places_export(request: Request):
    _require_admin(request)
    return PlainTextResponse(
        campus_places.to_python(_catalog()),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="campus_places_snippet.py"'},
    )


@router.post("/map/places/reset-overlay")
async def map_places_reset(request: Request) -> dict:
    _require_admin(request)
    _overlay_save({"upsert": {}, "delete": []})
    return {"ok": True, "count": len(campus_places.PLACES)}