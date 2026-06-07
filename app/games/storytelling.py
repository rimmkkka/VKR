#storytelling.py

from __future__ import annotations
from typing import Dict, List, Optional


def _last_words(text: str, count: int = 2) -> str:
    words = [w for w in (text or "").strip().split() if w]
    if not words:
        return ""
    return " ".join(words[-count:])


class StoryTellingGame:

    def __init__(self, players: Dict[str, str], options: Optional[dict] = None):
        self.players = players or {}  # client_id -> nickname
        self.options = options or {}

        self.order: List[str] = list(self.players.keys())
        self.nicknames: Dict[str, str] = dict(self.players)

        self.player_count: int = len(self.order)
        self.stories_count: int = self.player_count
        self.turn_seconds: int = int(self.options.get("turn_seconds", 30))
        self.total_rounds: int = int(self.options.get("rounds_count", 4))

        self.round_index: int = 0
        self.finished: bool = False

        # Одна история на каждого игрока
        self.stories: List[dict] = [
            {
                "story_id": i,
                "owner_id": pid,
                "owner_nickname": self.nicknames.get(pid, "Игрок"),
                "parts": [],
            }
            for i, pid in enumerate(self.order)
        ]

        # submissions[story_id] = {"player_id": ..., "text": ...}
        self.submissions: Dict[int, dict] = {}

    def start(self) -> dict:
        if self.player_count < 2:
            return {"error": "Для игры нужно минимум 2 участника"}

        self.round_index = 0
        self.finished = False
        self.submissions = {}

        for story in self.stories:
            story["parts"] = []

        return self.public_state()

    def _story_index_for_player(self, player_id: str, round_index: Optional[int] = None) -> int:
        """
        Раунд 0:
            игрок 0 -> история 0
            игрок 1 -> история 1

        Раунд 1:
            игрок 0 -> история 1
            игрок 1 -> история 0

        Раунд 2:
            игрок 0 -> история 0
            игрок 1 -> история 1
        ...
        """
        r = self.round_index if round_index is None else round_index
        player_pos = self.order.index(player_id)
        return (player_pos + r) % self.stories_count

    def _story_for_player(self, player_id: str) -> dict:
        story_id = self._story_index_for_player(player_id)
        return self.stories[story_id]

    def _story_full_text(self, story: dict) -> str:
        return " ".join(part["text"] for part in story["parts"]).strip()

    def _story_hint(self, story: dict) -> str:
        return _last_words(self._story_full_text(story), 2)

    def submit(self, player_id: str, text: str) -> dict:
        if self.finished:
            return {"error": "Игра уже завершена"}

        if player_id not in self.players:
            return {"error": "Неизвестный игрок"}

        story_id = self._story_index_for_player(player_id)

        if story_id in self.submissions:
            return {"error": "Вы уже отправили фрагмент в этом раунде"}

        text = (text or "").strip()
        if not text:
            return {"error": "Текст не должен быть пустым"}

        self.submissions[story_id] = {
            "player_id": player_id,
            "text": text,
        }

        return {
            "ok": True,
            "story_id": story_id,
            "player_id": player_id,
            "nickname": self.nicknames.get(player_id, "Игрок"),
            "submitted": len(self.submissions),
            "total_players": self.player_count,
        }

    def all_submitted(self) -> bool:
        return len(self.submissions) >= self.player_count

    def advance_round(self) -> dict:
        if self.finished:
            return self.final_state()

        # Добавляем только те фрагменты, которые реально прислали
        for story_id in range(self.stories_count):
            sub = self.submissions.get(story_id)
            if not sub:
                continue

            story = self.stories[story_id]
            pid = sub["player_id"]
            story["parts"].append({
                "player_id": pid,
                "nickname": self.nicknames.get(pid, "Игрок"),
                "text": sub["text"],
            })

        self.submissions = {}
        self.round_index += 1

        if self.round_index >= self.total_rounds:
            self.finished = True
            return self.final_state()

        return self.public_state()

    def public_state(self) -> dict:
        return {
            "type": "storytelling_state",
            "finished": False,
            "round_index": self.round_index + 1,
            "total_rounds": self.total_rounds,
            "stories_count": self.stories_count,
            "submitted": len(self.submissions),
            "total_players": self.player_count,
        }

    def private_view_for(self, player_id: str) -> dict:
        if self.finished:
            return {"type": "storytelling_private", "finished": True}

        if player_id not in self.players:
            return {"error": "Неизвестный игрок"}

        story = self._story_for_player(player_id)
        story_id = story["story_id"]
        hint = self._story_hint(story)

        return {
            "type": "storytelling_private",
            "finished": False,
            "round_index": self.round_index + 1,
            "total_rounds": self.total_rounds,
            "story_id": story_id,
            "owner_nickname": story["owner_nickname"],
            "hint_last_words": hint,
            "can_submit": story_id not in self.submissions,
            "submitted": len(self.submissions),
            "total_players": self.player_count,
            "turn_seconds": self.turn_seconds,
        }

    def final_state(self) -> dict:
        return {
            "type": "storytelling_finished",
            "finished": True,
            "stories_count": self.stories_count,
            "stories": [
                {
                    "story_id": s["story_id"],
                    "owner_nickname": s["owner_nickname"],
                    "full_text": self._story_full_text(s),
                    "parts": list(s["parts"]),
                }
                for s in self.stories
            ],
        }