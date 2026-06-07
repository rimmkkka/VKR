#crocodile.py
from __future__ import annotations

import random
import re
from typing import Dict, List, Optional


DEFAULT_PHRASES = [
    "красная машина",
    "солнечные очки",
    "горячий кофе",
    "космический корабль",
    "летучая мышь",
    "морской котик",
    "снежная буря",
    "воздушный шар",
    "зеленое яблоко",
    "школьный рюкзак",
    "пожарная машина",
    "горный велосипед",
    "настольная лампа",
    "музыкальная группа",
    "волшебная палочка",
    "компьютерная мышь",
    "зубная щетка",
    "шоколадный торт",
    "пляжный зонтик",
    "деревянный стол",
]


def normalize_phrase(text: str) -> str:
    text = (text or "").strip().lower()
    text = text.replace("ё", "е")
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[^\w\sа-яА-Я-]", "", text, flags=re.UNICODE)
    return text.strip()


class CrocodileGame:
    def __init__(self, players: Dict[str, str], options: Optional[dict] = None):
        self.players = players or {}  # client_id -> nickname
        self.options = options or {}

        self.drawer_id: Optional[str] = None
        self.drawer_nickname: Optional[str] = None
        self.secret_phrase: Optional[str] = None

        self.finished: bool = False
        self.winner_id: Optional[str] = None
        self.winner_nickname: Optional[str] = None

        self.background: str = self.options.get("background", "#ffffff")
        self.strokes: List[dict] = []

    def start(self) -> dict:
        if len(self.players) < 2:
            return {"error": "Для игры «Крокодил» нужно минимум 2 участника"}

        self.drawer_id = random.choice(list(self.players.keys()))
        self.drawer_nickname = self.players.get(self.drawer_id, "Игрок")

        phrases = list(self.options.get("phrases") or DEFAULT_PHRASES)
        self.secret_phrase = random.choice(phrases)

        self.finished = False
        self.winner_id = None
        self.winner_nickname = None
        self.background = "#ffffff"
        self.strokes = []

        return self.public_state()

    def public_state(self) -> dict:
        return {
            "type": "crocodile_state",
            "finished": self.finished,
            "drawer_id": self.drawer_id,
            "drawer_nickname": self.drawer_nickname,
            "background": self.background,
            "strokes": list(self.strokes),
            "players_count": len(self.players),
        }

    def private_view_for(self, client_id: str) -> dict:
        is_drawer = client_id == self.drawer_id
        return {
            "type": "crocodile_private",
            "finished": self.finished,
            "is_drawer": is_drawer,
            "secret_phrase": self.secret_phrase if is_drawer else None,
            "drawer_nickname": self.drawer_nickname,
            "background": self.background,
        }

    def can_draw(self, client_id: str) -> bool:
        return not self.finished and client_id == self.drawer_id

    def add_stroke(self, client_id: str, payload: dict) -> dict:
        if self.finished:
            return {"error": "Игра уже завершена"}

        if not self.can_draw(client_id):
            return {"error": "Рисовать может только выбранный игрок"}

        stroke = {
            "tool": (payload.get("tool") or "pen").strip(),  # pen | eraser
            "color": (payload.get("color") or "#000000").strip(),
            "size": int(payload.get("size") or 4),
            "points": payload.get("points") or [],
        }

        if stroke["tool"] not in {"pen", "eraser"}:
            return {"error": "Некорректный инструмент"}

        if not isinstance(stroke["points"], list) or len(stroke["points"]) < 2:
            return {"error": "Нужно минимум 2 точки для линии"}

        self.strokes.append(stroke)
        return {"ok": True, "stroke": stroke}

    def clear_canvas(self, client_id: str) -> dict:
        if self.finished:
            return {"error": "Игра уже завершена"}
        if not self.can_draw(client_id):
            return {"error": "Очищать холст может только рисующий"}

        self.strokes = []
        return {"ok": True}

    def set_background(self, client_id: str, color: str) -> dict:
        if self.finished:
            return {"error": "Игра уже завершена"}
        if not self.can_draw(client_id):
            return {"error": "Менять фон может только рисующий"}

        color = (color or "").strip() or "#ffffff"
        self.background = color
        return {"ok": True, "background": self.background}

    def check_guess(self, client_id: str, text: str) -> Optional[dict]:
        if self.finished:
            return None

        if client_id == self.drawer_id:
            return None

        normalized_guess = normalize_phrase(text)
        normalized_secret = normalize_phrase(self.secret_phrase or "")

        if not normalized_guess or not normalized_secret:
            return None

        if normalized_guess == normalized_secret:
            self.finished = True
            self.winner_id = client_id
            self.winner_nickname = self.players.get(client_id, "Игрок")
            return {
                "type": "crocodile_finished",
                "finished": True,
                "winner_id": self.winner_id,
                "winner_nickname": self.winner_nickname,
                "drawer_id": self.drawer_id,
                "drawer_nickname": self.drawer_nickname,
                "secret_phrase": self.secret_phrase,
            }

        return None

    def timeout_result(self) -> dict:
        self.finished = True
        return {
            "type": "crocodile_finished",
            "finished": True,
            "winner_id": None,
            "winner_nickname": None,
            "drawer_id": self.drawer_id,
            "drawer_nickname": self.drawer_nickname,
            "secret_phrase": self.secret_phrase,
            "timeout": True,
        }