
#quiz.py
from __future__ import annotations

import random
from typing import Dict, List, Optional


class QuizGame:
    def __init__(self, players: Dict[str, str], options=None):
        self.players = players or {}
        self.options = options or {}

        raw_questions = list(self.options.get("questions") or [])
        random.shuffle(raw_questions)

        self.questions: List[dict] = raw_questions
        self.current_index: int = 0
        self.finished: bool = False
        self.revealed: bool = False

        self.scores: Dict[str, int] = {player_nick: 0 for player_nick in self.players.keys()}
        self.answers: Dict[str, str] = {}

    def start(self) -> dict:
        if not self.questions:
            return {"error": "Для квиза не найдено вопросов"}
        if not self.players:
            return {"error": "Нет игроков для запуска квиза"}

        self.current_index = 0
        self.finished = False
        self.revealed = False
        self.answers.clear()
        self.scores = {player_nick: 0 for player_nick in self.players.keys()}
        return self.public_state()

    def current_question(self) -> Optional[dict]:
        if self.current_index >= len(self.questions):
            return None
        return self.questions[self.current_index]

    def submit_answer(self, player_nick: str, option: str) -> dict:
        if self.finished:
            return {"error": "Квиз уже завершён"}
        if self.revealed:
            return {"error": "Ответы на этот вопрос уже раскрыты"}

        question = self.current_question()
        if not question:
            return {"error": "Вопрос не найден"}

        if player_nick not in self.scores:
            return {"error": "Неизвестный игрок"}

        option = (option or "").strip().upper()
        if option not in {"A", "B", "C", "D"}:
            return {"error": "Ответ должен быть A, B, C или D"}

        if player_nick in self.answers:
            return {"error": "Вы уже ответили на этот вопрос"}

        self.answers[player_nick] = option

        return {
            "ok": True,
            "player": player_nick,
            "option": option,
            "answered": len(self.answers),
            "total_players": len(self.players),
        }

    def all_answered(self) -> bool:
        return len(self.answers) >= len(self.players)

    def reveal_current(self) -> dict:
        if self.revealed:
            return {
                "type": "quiz_reveal",
                "question_index": self.current_index + 1,
                "total_questions": len(self.questions),
                "correct_option": self.current_question()["correct_option"],
                "correct_players": [nick for nick, option in self.answers.items() if option == self.current_question()["correct_option"]],
                "scores": dict(self.scores),
            }

        question = self.current_question()
        if not question:
            return {"error": "Вопрос не найден"}

        correct_option = question["correct_option"]
        correct_players: List[str] = []

        for nick, option in self.answers.items():
            if option == correct_option:
                self.scores[nick] += 1
                correct_players.append(nick)

        self.revealed = True

        return {
            "type": "quiz_reveal",
            "question_index": self.current_index + 1,
            "total_questions": len(self.questions),
            "correct_option": correct_option,
            "correct_players": correct_players,
            "scores": dict(self.scores),
        }

    def next_question(self) -> dict:
        self.current_index += 1
        self.answers.clear()
        self.revealed = False

        if self.current_index >= len(self.questions):
            self.finished = True
            return self.final_state()

        return self.public_state()

    def ranking(self) -> List[dict]:
        ranked = sorted(self.scores.items(), key=lambda x: (-x[1], x[0].lower()))
        return [{"nickname": nick, "score": score} for nick, score in ranked]

    def final_state(self) -> dict:
        return {
            "type": "quiz_finished",
            "finished": True,
            "ranking": self.ranking(),
            "scores": dict(self.scores),
            "total_questions": len(self.questions),
        }

    def public_state(self) -> dict:
        question = self.current_question()
        if not question:
            return self.final_state()

        return {
            "type": "quiz_question",
            "finished": False,
            "question_index": self.current_index + 1,
            "total_questions": len(self.questions),
            "question_text": question["question_text"],
            "options": {
                "A": question["option_a"],
                "B": question["option_b"],
                "C": question["option_c"],
                "D": question["option_d"],
            },
            "scores": dict(self.scores),
            "answered_count": len(self.answers),
            "total_players": len(self.players),
        }