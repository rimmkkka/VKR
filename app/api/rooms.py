#rooms.py

from __future__ import annotations

from typing import Any, Dict
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..websocket_manager import ConnectionManager, RoomState

router = APIRouter(prefix="/api/rooms", tags=["rooms"])

_manager = ConnectionManager()


def get_manager() -> ConnectionManager:
    return _manager


class RoomQuizPayload(BaseModel):
    title: str
    description: str | None = None
    questions: list[dict]


def _serialize_room(room: RoomState) -> Dict[str, Any]:
    return {
        "id": room.id,
        "name": room.name,
        "game": room.game,
        "status": room.status,
        "players": list(room.participants.values()),
        "players_count": len(room.participants),
        "participants": dict(room.participants),
        "quiz_topic_title": room.quiz_topic_title,
        "has_custom_quiz": bool(room.custom_quiz),
        "custom_quiz_title": room.custom_quiz["title"] if room.custom_quiz else None,
    }


@router.get("")
def list_rooms(manager: ConnectionManager = Depends(get_manager)):
    return [_serialize_room(r) for r in manager.rooms.values()]


@router.get("/{room_id}")
def get_room(room_id: str, manager: ConnectionManager = Depends(get_manager)):
    room = manager.rooms.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Room not found")
    return _serialize_room(room)


@router.post("")
def create_room(
    payload: Dict[str, Any],
    manager: ConnectionManager = Depends(get_manager),
):
    name = (payload.get("name") or "Новая комната").strip()
    game = (payload.get("game") or "mafia").strip()

    room_id = str(uuid4())

    room = RoomState(
        id=room_id,
        name=name,
        game=game,
        status="stopped",
    )

    manager.rooms[room_id] = room
    return _serialize_room(room)


@router.post("/{room_id}/custom-quiz")
async def save_room_custom_quiz(
    room_id: str,
    payload: RoomQuizPayload,
    manager: ConnectionManager = Depends(get_manager),
):
    room = manager.rooms.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")

    title = payload.title.strip()
    description = (payload.description or "").strip()
    questions = payload.questions or []

    if len(title) < 3:
        raise HTTPException(status_code=422, detail="Название квиза должно быть минимум 3 символа")

    if len(questions) < 5:
        raise HTTPException(status_code=422, detail="Нужно минимум 5 вопросов")

    if len(questions) > 50:
        raise HTTPException(status_code=422, detail="Максимум 50 вопросов")

    normalized_questions = []
    for idx, q in enumerate(questions, start=1):
        question_text = (q.get("question_text") or "").strip()
        option_a = (q.get("option_a") or "").strip()
        option_b = (q.get("option_b") or "").strip()
        option_c = (q.get("option_c") or "").strip()
        option_d = (q.get("option_d") or "").strip()
        correct_option = (q.get("correct_option") or "").strip().upper()

        if not question_text:
            raise HTTPException(status_code=422, detail=f"Вопрос {idx}: пустой текст")
        if not all([option_a, option_b, option_c, option_d]):
            raise HTTPException(status_code=422, detail=f"Вопрос {idx}: заполните все варианты")
        if correct_option not in {"A", "B", "C", "D"}:
            raise HTTPException(status_code=422, detail=f"Вопрос {idx}: correct_option должен быть A/B/C/D")

        normalized_questions.append({
            "question_text": question_text,
            "option_a": option_a,
            "option_b": option_b,
            "option_c": option_c,
            "option_d": option_d,
            "correct_option": correct_option,
            "order_index": idx,
        })

    room.custom_quiz = {
        "title": title,
        "description": description,
        "questions": normalized_questions,
    }
    room.quiz_topic_id = None
    room.quiz_topic_title = title
    room.game = "quiz"

    await manager.broadcast(
        room_id,
        {
            "type": "quiz_topic_selected",
            "topic_id": None,
            "title": title,
        },
    )
    await manager.broadcast(
        room_id,
        {
            "type": "room_info",
            "id": room.id,
            "name": room.name,
            "game": room.game,
            "status": room.status,
            "quiz_topic_id": None,
            "quiz_topic_title": title,
        },
    )
    await manager.system(room_id, f"🧩 Для комнаты сохранён пользовательский квиз: {title}")

    return {
        "ok": True,
        "room_id": room.id,
        "quiz_title": title,
    }


@router.delete("/{room_id}")
async def delete_room(room_id: str, manager: ConnectionManager = Depends(get_manager)):
    room = manager.rooms.get(room_id)
    if not room:
        raise HTTPException(status_code=404, detail="Комната не найдена")


    manager._cancel_phase_timer(room)

    del manager.rooms[room_id]

    return {"ok": True}