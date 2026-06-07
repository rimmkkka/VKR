#websocket_manager.py

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import WebSocket
from sqlmodel import Session, select

from .db_models import ChatMessage, QuizQuestion, QuizResult, QuizTopic
from .games.mafia import MafiaGame
from .games.quiz import QuizGame
from .games.storytelling import StoryTellingGame
from .models import engine
from .games.crocodile import CrocodileGame

MAFIA_NIGHT_SECONDS = 45
MAFIA_DAY_SECONDS = 60
CHAT_DB_LIMIT = 80

QUIZ_QUESTION_SECONDS = 20
QUIZ_REVEAL_SECONDS = 5
QUIZ_QUESTIONS_PER_GAME = 10

CROCODILE_ROUND_SECONDS = 120


@dataclass
class RoomState:
    id: str
    name: str
    game: str = "mafia"
    status: str = "stopped"

    connections: Dict[str, WebSocket] = field(default_factory=dict)
    participants: Dict[str, str] = field(default_factory=dict)
    participant_emails: Dict[str, Optional[str]] = field(default_factory=dict)

    game_instance: Optional[Any] = None
    chat_history: List[dict] = field(default_factory=list)

    phase_task: Optional[asyncio.Task] = None
    phase_ends_at: Optional[str] = None

    quiz_topic_id: Optional[int] = None
    quiz_topic_title: Optional[str] = None
    quiz_reveal_payload: Optional[dict] = None

    custom_quiz: Optional[dict] = None

    crocodile_last_state: Optional[dict] = None

class ConnectionManager:
    def __init__(self):
        self.rooms: Dict[str, RoomState] = {}

    def get_room(self, room_id: str) -> Optional[dict]:
        r = self.rooms.get(room_id)
        if not r:
            return None
        return {
            "id": r.id,
            "name": r.name,
            "game": r.game,
            "status": r.status,
            "players": list(r.participants.values()),
        }

    def _ensure_room(self, room_id: str) -> RoomState:
        if room_id not in self.rooms:
            self.rooms[room_id] = RoomState(id=room_id, name=f"Комната {room_id[:6]}")
        return self.rooms[room_id]

    async def connect(self, room_id: str, client_id: str, websocket: WebSocket):
        room = self._ensure_room(room_id)
        await websocket.accept()
        room.connections[client_id] = websocket

    async def disconnect(self, room_id: str, client_id: str):
        room = self._ensure_room(room_id)

        room.connections.pop(client_id, None)
        nick = room.participants.pop(client_id, None)
        room.participant_emails.pop(client_id, None)

        await self.send_participants(room_id)

        if nick:
            await self.system(room_id, f"🚪 {nick} вышел(ла) из комнаты")

    async def send_to(self, room_id: str, client_id: str, payload: dict):
        room = self._ensure_room(room_id)
        ws = room.connections.get(client_id)
        if not ws:
            return
        try:
            await ws.send_json(payload)
        except Exception:
            room.connections.pop(client_id, None)
            room.participants.pop(client_id, None)
            room.participant_emails.pop(client_id, None)

    async def broadcast(self, room_id: str, payload: dict):
        room = self._ensure_room(room_id)
        dead = []

        for cid, ws in list(room.connections.items()):
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(cid)

        for cid in dead:
            room.connections.pop(cid, None)
            room.participants.pop(cid, None)
            room.participant_emails.pop(cid, None)

    async def send_participants(self, room_id: str):
        room = self._ensure_room(room_id)
        await self.broadcast(room_id, {"type": "participants", "list": dict(room.participants)})

    async def system(self, room_id: str, text: str):
        room = self._ensure_room(room_id)
        msg = {"type": "system", "text": text, "ts": datetime.utcnow().isoformat()}
        room.chat_history.append(msg)
        if len(room.chat_history) > 200:
            room.chat_history = room.chat_history[-200:]
        await self.broadcast(room_id, msg)

    def _save_chat_to_db(self, room_id: str, user_email: Optional[str], nickname: str, text: str) -> None:
        try:
            with Session(engine) as session:
                session.add(ChatMessage(room_id=room_id, user_email=user_email, nickname=nickname, text=text))
                session.commit()
        except Exception:
            import traceback
            traceback.print_exc()

    def _load_chat_from_db(self, room_id: str, limit: int = CHAT_DB_LIMIT) -> List[dict]:
        try:
            with Session(engine) as session:
                stmt = (
                    select(ChatMessage)
                    .where(ChatMessage.room_id == room_id)
                    .order_by(ChatMessage.created_at.desc())
                    .limit(limit)
                )
                rows = list(reversed(session.exec(stmt).all()))
                return [
                    {
                        "type": "chat",
                        "nickname": r.nickname,
                        "text": r.text,
                        "ts": (r.created_at.isoformat() if r.created_at else None),
                    }
                    for r in rows
                ]
        except Exception:
            import traceback
            traceback.print_exc()
            return []

    def _cancel_phase_timer(self, room: RoomState):
        if room.phase_task and not room.phase_task.done():
            room.phase_task.cancel()
        room.phase_task = None
        room.phase_ends_at = None

    async def _start_phase_timer(self, room_id: str, phase: str, seconds: int):
        room = self._ensure_room(room_id)
        self._cancel_phase_timer(room)

        ends_at = datetime.utcnow() + timedelta(seconds=seconds)
        room.phase_ends_at = ends_at.isoformat()

        await self.broadcast(
            room_id,
            {
                "type": "timer_start",
                "phase": phase,
                "seconds": seconds,
                "ends_at": room.phase_ends_at,
            },
        )

        async def runner():
            try:
                await asyncio.sleep(seconds)

                if room.status != "running" or not room.game_instance:
                    return
                elif room.game == "crocodile":
                    current_state = room.game_instance.public_state()
                    await self.send_to(room_id, client_id, {"type": "game_status", "status": "running"})
                    await self.send_to(room_id, client_id, {"type": "phase", "phase": "crocodile"})
                    await self.send_to(room_id, client_id, current_state)
                    await self.send_to(room_id, client_id, room.game_instance.private_view_for(client_id))

                if room.game == "mafia":
                    game: MafiaGame = room.game_instance
                    if getattr(game, "phase", None) != phase:
                        return

                    if phase == "night":
                        res = game.force_end_night()
                        await self._post_mafia_resolution(room_id, res)
                    elif phase == "day":
                        res = game.force_end_day()
                        await self._post_mafia_resolution(room_id, res)

                elif room.game == "quiz":
                    if phase == "quiz_question":
                        await self._quiz_reveal_current(room_id)
                    elif phase == "quiz_reveal":
                        await self._quiz_next_step(room_id)

                elif room.game == "storytelling":
                    await self._storytelling_advance(room_id)
                elif room.game == "crocodile":
                    game: CrocodileGame = room.game_instance
                    if phase == "crocodile_round" and game:
                        result = game.timeout_result()
                        await self._crocodile_finish(room_id, result)

            except asyncio.CancelledError:
                return

        room.phase_task = asyncio.create_task(runner())

    def _alive_ids_from_game(self, room: RoomState, game: MafiaGame) -> List[str]:
        try:
            alive_nicks = set(game.living_players())
        except Exception:
            alive_nicks = set(room.participants.values())
        return [cid for cid, nick in room.participants.items() if nick in alive_nicks]

    def _target_nick(self, room: RoomState, target: str) -> str:
        target = (target or "").strip()
        if not target:
            return ""
        return room.participants.get(target) or target

    async def _post_mafia_resolution(self, room_id: str, res: dict):
        room = self._ensure_room(room_id)
        game: MafiaGame = room.game_instance
        if not res:
            return

        await self.broadcast(room_id, res)
        await self.broadcast(room_id, {"type": "phase", "phase": res.get("phase")})

        alive_ids = self._alive_ids_from_game(room, game)
        await self.broadcast(room_id, {"type": "alive", "list": alive_ids})

        if res.get("type") == "night_result":
            if res.get("killed"):
                await self.system(room_id, f"🌙 Ночь закончилась. Убит: {res['killed']}")
            else:
                await self.system(room_id, "🌙 Ночь закончилась. Никто не умер.")

            if res.get("phase") == "day" and room.status == "running":
                await self._start_phase_timer(room_id, "day", MAFIA_DAY_SECONDS)

        if res.get("type") == "day_result":
            executed = res.get("executed")
            await self.system(room_id, f"☀️ Днём казнён: {executed}")

            if res.get("phase") == "night" and room.status == "running":
                await self._start_phase_timer(room_id, "night", MAFIA_NIGHT_SECONDS)

        if res.get("game_over"):
            go = res["game_over"]
            await self.broadcast(room_id, go)
            await self.system(room_id, f"🏁 Игра окончена! Победа: {go.get('winner', '—')}. {go.get('text', '')}".strip())
            await self._mafia_stop(room_id)

    async def _mafia_start(self, room_id: str):
        room = self._ensure_room(room_id)

        players = list(room.participants.values())
        if len(players) < 4:
            await self.system(room_id, "Для Мафии нужно минимум 4 игрока.")
            return

        game = MafiaGame(players)
        result = game.start()
        if isinstance(result, dict) and result.get("error"):
            await self.system(room_id, result["error"])
            return

        room.game_instance = game
        room.status = "running"
        room.game = "mafia"

        roles = (result or {}).get("roles") if isinstance(result, dict) else None
        mafia_team: List[str] = []
        if isinstance(roles, dict):
            for nick, role in roles.items():
                if role == "mafia":
                    mafia_team.append(nick)

            for cid, nick in room.participants.items():
                role = roles.get(nick)
                await self.send_to(room_id, cid, {"type": "your_role", "role": role})
                if role == "mafia":
                    await self.send_to(room_id, cid, {"type": "mafia_team", "list": mafia_team})

        await self.broadcast(room_id, {"type": "game_status", "status": "running"})
        await self.broadcast(room_id, {"type": "phase", "phase": "night"})
        await self.system(room_id, "🎭 Игра началась. Наступила НОЧЬ.")

        alive_ids = self._alive_ids_from_game(room, game)
        await self.broadcast(room_id, {"type": "alive", "list": alive_ids})

        await self.broadcast(room_id, game.night_progress())
        await self._start_phase_timer(room_id, "night", MAFIA_NIGHT_SECONDS)

    async def _mafia_stop(self, room_id: str):
        room = self._ensure_room(room_id)
        self._cancel_phase_timer(room)

        room.status = "stopped"
        room.game_instance = None

        await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
        await self.broadcast(room_id, {"type": "phase", "phase": "lobby"})
        await self.broadcast(room_id, {"type": "alive", "list": list(room.participants.keys())})

    async def _broadcast_mafia(self, room_id: str, payload: dict):
        room = self._ensure_room(room_id)
        game: MafiaGame = room.game_instance
        if not game:
            return

        mafia_nicks = {n for n, r in game.roles.items() if r == "mafia" and game.is_alive(n)}
        mafia_cids = [cid for cid, nick in room.participants.items() if nick in mafia_nicks]

        for cid in mafia_cids:
            await self.send_to(room_id, cid, payload)

    def _load_quiz_topic(self, topic_id: int) -> Optional[QuizTopic]:
        with Session(engine) as session:
            return session.get(QuizTopic, topic_id)

    def _load_quiz_questions(self, topic_id: int, limit: int = QUIZ_QUESTIONS_PER_GAME) -> List[dict]:
        with Session(engine) as session:
            questions = session.exec(
                select(QuizQuestion)
                .where(QuizQuestion.topic_id == topic_id)
                .order_by(QuizQuestion.order_index, QuizQuestion.id)
            ).all()

        result = [
            {
                "question_text": q.question_text,
                "option_a": q.option_a,
                "option_b": q.option_b,
                "option_c": q.option_c,
                "option_d": q.option_d,
                "correct_option": q.correct_option,
            }
            for q in questions
        ]

        if len(result) > limit:
            result = random.sample(result, limit)

        return result

    async def _quiz_start(self, room_id: str):
        room = self._ensure_room(room_id)

        if room.custom_quiz:
            questions = list(room.custom_quiz.get("questions") or [])
            topic_title = room.custom_quiz.get("title") or "Пользовательский квиз"
            topic_id = None
        else:
            if not room.quiz_topic_id:
                await self.system(room_id, "Сначала выберите тему квиза.")
                return

            topic = self._load_quiz_topic(room.quiz_topic_id)
            if not topic:
                await self.system(room_id, "Тема квиза не найдена.")
                return

            questions = self._load_quiz_questions(topic.id, QUIZ_QUESTIONS_PER_GAME)
            topic_title = topic.title
            topic_id = topic.id

        if not questions:
            await self.system(room_id, "У выбранной темы нет вопросов.")
            return

        players = {nick: nick for nick in room.participants.values()}
        if not players:
            await self.system(room_id, "Нет игроков для запуска квиза.")
            return

        game = QuizGame(players, options={"questions": questions})
        first_state = game.start()

        if first_state.get("error"):
            await self.system(room_id, first_state["error"])
            return

        room.game_instance = game
        room.status = "running"
        room.game = "quiz"
        room.quiz_topic_title = topic_title
        room.quiz_topic_id = topic_id
        room.quiz_reveal_payload = None

        await self.broadcast(room_id, {"type": "game_status", "status": "running"})
        await self.broadcast(room_id, {"type": "phase", "phase": "quiz_question"})
        await self.broadcast(
            room_id,
            {
                "type": "quiz_topic_selected",
                "topic_id": topic_id,
                "title": topic_title,
            },
        )
        await self.broadcast(room_id, {"type": "quiz_state", "payload": first_state})
        await self.broadcast(room_id, first_state)

        await self.system(room_id, f"🧠 Квиз начался. Тема: {topic_title}")
        await self._start_phase_timer(room_id, "quiz_question", QUIZ_QUESTION_SECONDS)

    async def _quiz_stop(self, room_id: str):
        room = self._ensure_room(room_id)
        self._cancel_phase_timer(room)

        room.status = "stopped"
        room.game_instance = None
        room.quiz_reveal_payload = None

        await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
        await self.broadcast(room_id, {"type": "phase", "phase": "lobby"})

    async def _quiz_reveal_current(self, room_id: str):
        room = self._ensure_room(room_id)
        game: QuizGame = room.game_instance
        if not game:
            return

        reveal = game.reveal_current()
        room.quiz_reveal_payload = reveal

        await self.broadcast(room_id, reveal)

        correct_players = reveal.get("correct_players") or []
        if correct_players:
            await self.system(room_id, "✅ Верно ответили: " + ", ".join(correct_players))
        else:
            await self.system(room_id, "❌ На этот вопрос никто не ответил правильно.")

        await self._start_phase_timer(room_id, "quiz_reveal", QUIZ_REVEAL_SECONDS)

    async def _quiz_next_step(self, room_id: str):
        room = self._ensure_room(room_id)
        game: QuizGame = room.game_instance
        if not game:
            return

        next_state = game.next_question()
        room.quiz_reveal_payload = None

        if next_state.get("type") == "quiz_finished":
            await self.broadcast(room_id, {"type": "quiz_state", "payload": next_state})
            await self.broadcast(room_id, next_state)

            ranking = next_state.get("ranking") or []
            if ranking:
                lines = [
                    f"{idx + 1}. {item['nickname']} — {item['score']}/{next_state.get('total_questions', 0)}"
                    for idx, item in enumerate(ranking)
                ]
                await self.system(room_id, "🏆 Финальный рейтинг:\n" + "\n".join(lines))

            await self._save_quiz_results(room_id, next_state)
            await self._quiz_stop(room_id)
            return

        await self.broadcast(room_id, {"type": "quiz_state", "payload": next_state})
        await self.broadcast(room_id, next_state)
        await self.broadcast(room_id, {"type": "phase", "phase": "quiz_question"})
        await self._start_phase_timer(room_id, "quiz_question", QUIZ_QUESTION_SECONDS)

    async def _save_quiz_results(self, room_id: str, final_payload: dict):
        room = self._ensure_room(room_id)

        if room.custom_quiz:
            return

        if not room.quiz_topic_id:
            return

        scores = final_payload.get("scores") or {}
        total_questions = int(final_payload.get("total_questions") or 0)

        try:
            with Session(engine) as session:
                for cid, nick in room.participants.items():
                    session.add(
                        QuizResult(
                            room_id=room_id,
                            topic_id=room.quiz_topic_id,
                            player_nickname=nick,
                            player_email=room.participant_emails.get(cid),
                            score=int(scores.get(nick, 0)),
                            total_questions=total_questions,
                        )
                    )
                session.commit()
        except Exception:
            import traceback
            traceback.print_exc()

    async def _storytelling_start(self, room_id: str):
        room = self._ensure_room(room_id)

        if len(room.participants) < 2:
            await self.system(room_id, "Для игры «Продолжи историю» нужно минимум 2 участника.")
            return

        game = StoryTellingGame(
            players=dict(room.participants),
            options={
                "turn_seconds": 30,
                "rounds_count": 4,
            },
        )

        started = game.start()
        if started.get("error"):
            await self.system(room_id, started["error"])
            return

        room.game_instance = game
        room.status = "running"
        room.game = "storytelling"

        await self.broadcast(room_id, {"type": "game_status", "status": "running"})
        await self.broadcast(room_id, {"type": "phase", "phase": "storytelling"})
        await self.broadcast(room_id, started)

        await self._storytelling_push_private_views(room_id)
        await self.system(room_id, "✍️ Игра «Продолжи историю» началась. На каждый раунд даётся 30 секунд.")
        await self._start_phase_timer(room_id, "storytelling_turn", 30)

    async def _storytelling_stop(self, room_id: str):
        room = self._ensure_room(room_id)
        self._cancel_phase_timer(room)
        room.status = "stopped"
        room.game_instance = None

        await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
        await self.broadcast(room_id, {"type": "phase", "phase": "lobby"})

    async def _storytelling_push_private_views(self, room_id: str):
        room = self._ensure_room(room_id)
        if not room.game_instance:
            return

        game: StoryTellingGame = room.game_instance

        for cid in list(room.participants.keys()):
            payload = game.private_view_for(cid)
            await self.send_to(room_id, cid, payload)

    async def _storytelling_advance(self, room_id: str):
        room = self._ensure_room(room_id)
        if not room.game_instance:
            return

        game: StoryTellingGame = room.game_instance
        self._cancel_phase_timer(room)

        result = game.advance_round()

        if result.get("type") == "storytelling_finished":
            room.status = "stopped"
            await self.broadcast(room_id, result)
            await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
            await self.broadcast(room_id, {"type": "phase", "phase": "finished"})
            await self.system(room_id, "📖 Все истории завершены.")
            return

        await self.broadcast(room_id, result)
        await self._storytelling_push_private_views(room_id)
        await self._start_phase_timer(room_id, "storytelling_turn", 30)



    async def handle_message(self, room_id: str, client_id: str, data: dict):
        room = self._ensure_room(room_id)
        t = data.get("type")

        # HELLO
        if t == "hello":
            nick = (data.get("nickname") or "Гость").strip()
            email = (data.get("email") or None)
            if isinstance(email, str):
                email = email.strip().lower() or None

            room.participants[client_id] = nick
            room.participant_emails[client_id] = email

            await self.send_to(room_id, client_id, {"type": "you", "id": client_id, "nickname": nick})
            await self.send_participants(room_id)

            db_history = self._load_chat_from_db(room.id, CHAT_DB_LIMIT)
            if db_history:
                await self.send_to(room_id, client_id, {"type": "chat_history", "list": db_history})

            await self.send_to(
                room_id,
                client_id,
                {
                    "type": "room_info",
                    "id": room.id,
                    "name": room.name,
                    "game": room.game,
                    "status": room.status,
                    "quiz_topic_id": room.quiz_topic_id,
                    "quiz_topic_title": room.quiz_topic_title,
                },
            )

            await self.system(room_id, f"✅ {nick} вошёл(ла) в комнату")

            if room.status == "running" and room.game_instance:
                if room.game == "mafia":
                    game: MafiaGame = room.game_instance
                    await self.send_to(room_id, client_id, {"type": "game_status", "status": "running"})
                    await self.send_to(room_id, client_id, {"type": "phase", "phase": getattr(game, "phase", "night")})

                    alive_ids = self._alive_ids_from_game(room, game)
                    await self.send_to(room_id, client_id, {"type": "alive", "list": alive_ids})

                    if getattr(game, "phase", None) == "night":
                        await self.send_to(room_id, client_id, game.night_progress())

                elif room.game == "quiz":
                    current_state = room.game_instance.public_state()

                    await self.send_to(room_id, client_id, {"type": "game_status", "status": "running"})
                    await self.send_to(room_id, client_id, {"type": "phase", "phase": "quiz_question"})
                    await self.send_to(room_id, client_id, {"type": "quiz_state", "payload": current_state})
                    await self.send_to(room_id, client_id, current_state)

                    if room.quiz_reveal_payload:
                        await self.send_to(room_id, client_id, room.quiz_reveal_payload)

                elif room.game == "storytelling":
                    current_state = room.game_instance.public_state()
                    await self.send_to(room_id, client_id, {"type": "game_status", "status": "running"})
                    await self.send_to(room_id, client_id, {"type": "phase", "phase": "storytelling"})
                    await self.send_to(room_id, client_id, current_state)
                    await self.send_to(room_id, client_id, room.game_instance.private_view_for(client_id))

                if room.phase_ends_at:
                    await self.send_to(
                        room_id,
                        client_id,
                        {
                            "type": "timer_start",
                            "phase": "resume",
                            "seconds": 0,
                            "ends_at": room.phase_ends_at,
                        },
                    )
            return

        my_nick = room.participants.get(client_id)
        if not my_nick:
            await self.send_to(room_id, client_id, {"type": "system", "text": "Сначала отправьте hello."})
            return

        if t == "chat":
            nick = (data.get("nickname") or my_nick or "Участник").strip()
            text = (data.get("text") or "").strip()
            if not text:
                return

            msg = {"type": "chat", "nickname": nick, "text": text, "ts": datetime.utcnow().isoformat()}
            user_email = room.participant_emails.get(client_id)
            self._save_chat_to_db(room.id, user_email, nick, text)
            await self.broadcast(room_id, msg)
            if room.game == "crocodile" and room.status == "running" and room.game_instance:
                game: CrocodileGame = room.game_instance
                result = game.check_guess(client_id, text)
                if result:
                    self._cancel_phase_timer(room)
                    await self._crocodile_finish(room_id, result)
            return

        if t == "control":
            action = data.get("action")

            if action == "start":
                if room.game == "mafia":
                    await self._mafia_start(room_id)
                elif room.game == "quiz":
                    await self._quiz_start(room_id)
                elif room.game == "storytelling":
                    await self._storytelling_start(room_id)
                elif room.game == "crocodile":
                    await self._crocodile_start(room_id)
                else:
                    await self.system(room_id, "Для этой игры логика пока не реализована.")
                return

            if action == "stop":
                await self.system(room_id, "⏹ Игра остановлена.")
                if room.game == "mafia":
                    await self._mafia_stop(room_id)
                elif room.game == "quiz":
                    await self._quiz_stop(room_id)
                elif room.game == "storytelling":
                    await self._storytelling_stop(room_id)
                elif room.game == "crocodile":
                    await self._crocodile_stop(room_id)
                return

            if action == "restart":
                await self.system(room_id, "🔄 Перезапуск игры…")
                if room.game == "mafia":
                    await self._mafia_stop(room_id)
                    await self._mafia_start(room_id)
                elif room.game == "quiz":
                    await self._quiz_stop(room_id)
                    await self._quiz_start(room_id)
                elif room.game == "storytelling":
                    await self._storytelling_stop(room_id)
                    await self._storytelling_start(room_id)
                elif room.game == "crocodile":
                    await self._crocodile_stop(room_id)
                    await self._crocodile_start(room_id)
                return

            return

        if t == "change_game":
            game_key = (data.get("game") or "mafia").strip()

            self._cancel_phase_timer(room)
            room.game = game_key
            room.status = "stopped"
            room.game_instance = None
            room.quiz_reveal_payload = None

            if game_key != "quiz":
                room.quiz_topic_id = None
                room.quiz_topic_title = None
                room.custom_quiz = None

            await self.broadcast(room_id, {"type": "game_changed", "game": game_key})
            await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
            await self.broadcast(room_id, {"type": "phase", "phase": "lobby"})
            await self.broadcast(room_id, {"type": "alive", "list": list(room.participants.keys())})
            await self.broadcast(
                room_id,
                {
                    "type": "room_info",
                    "id": room.id,
                    "name": room.name,
                    "game": room.game,
                    "status": room.status,
                    "quiz_topic_id": room.quiz_topic_id,
                    "quiz_topic_title": room.quiz_topic_title,
                },
            )
            await self.system(room_id, f"🎮 Игра изменена: {game_key}")
            return

        if t == "quiz_set_topic":
            if room.game != "quiz":
                await self.send_to(room_id, client_id, {"type": "system", "text": "Сначала выберите игру «Квиз»."})
                return

            topic_id = int(data.get("topic_id") or 0)
            if topic_id <= 0:
                await self.send_to(room_id, client_id, {"type": "system", "text": "Некорректная тема квиза."})
                return

            topic = self._load_quiz_topic(topic_id)
            if not topic:
                await self.send_to(room_id, client_id, {"type": "system", "text": "Тема квиза не найдена."})
                return

            room.quiz_topic_id = topic.id
            room.quiz_topic_title = topic.title
            room.custom_quiz = None

            await self.broadcast(
                room_id,
                {
                    "type": "quiz_topic_selected",
                    "topic_id": topic.id,
                    "title": topic.title,
                },
            )
            await self.broadcast(
                room_id,
                {
                    "type": "room_info",
                    "id": room.id,
                    "name": room.name,
                    "game": room.game,
                    "status": room.status,
                    "quiz_topic_id": room.quiz_topic_id,
                    "quiz_topic_title": room.quiz_topic_title,
                },
            )
            await self.system(room_id, f"🧩 Выбрана тема квиза: {topic.title}")
            return

        if t == "storytelling_submit":
            if room.game != "storytelling":
                await self.send_to(
                    room_id,
                    client_id,
                    {"type": "system", "text": "Сейчас выбрана не игра «Продолжи историю»."},
                )
                return

            if room.status != "running" or not room.game_instance:
                await self.send_to(
                    room_id,
                    client_id,
                    {"type": "system", "text": "Игра ещё не запущена."},
                )
                return

            game: StoryTellingGame = room.game_instance
            res = game.submit(client_id, (data.get("text") or "").strip())

            if res.get("error"):
                await self.send_to(room_id, client_id, {"type": "system", "text": res["error"]})
                return

            await self.broadcast(
                room_id,
                {
                    "type": "storytelling_progress",
                    "submitted": res["submitted"],
                    "total_players": res["total_players"],
                    "story_id": res["story_id"],
                },
            )

            await self._storytelling_push_private_views(room_id)

            if game.all_submitted():
                await self._storytelling_advance(room_id)

            return
        if t == "crocodile_draw":
            if room.game != "crocodile" or room.status != "running" or not room.game_instance:
                return

            game: CrocodileGame = room.game_instance
            res = game.add_stroke(client_id, data)
            if res.get("error"):
                await self.send_to(room_id, client_id, {"type": "system", "text": res["error"]})
                return

            await self.broadcast(
                room_id,
                {
                    "type": "crocodile_draw",
                    "stroke": res["stroke"],
                },
            )
            return

        if t == "crocodile_clear":
            if room.game != "crocodile" or room.status != "running" or not room.game_instance:
                return

            game: CrocodileGame = room.game_instance
            res = game.clear_canvas(client_id)
            if res.get("error"):
                await self.send_to(room_id, client_id, {"type": "system", "text": res["error"]})
                return

            await self.broadcast(room_id, {"type": "crocodile_clear"})
            return

        if t == "crocodile_set_background":
            if room.game != "crocodile" or room.status != "running" or not room.game_instance:
                return

            game: CrocodileGame = room.game_instance
            res = game.set_background(client_id, data.get("background"))
            if res.get("error"):
                await self.send_to(room_id, client_id, {"type": "system", "text": res["error"]})
                return

            await self.broadcast(
                room_id,
                {
                    "type": "crocodile_set_background",
                    "background": res["background"],
                },
            )
            return
        # Далее — мафия / квиз
        game = room.game_instance

        if t == "quiz_answer" and room.game == "quiz" and game:
            option = (data.get("option") or "").strip().upper()
            res = game.submit_answer(my_nick, option)
            if res.get("error"):
                await self.send_to(room_id, client_id, {"type": "system", "text": res["error"]})
                return

            await self.broadcast(room_id, {"type": "quiz_answered", "nickname": my_nick, "answered": res["answered"], "total": res["total_players"]})

            if game.all_answered():
                self._cancel_phase_timer(room)
                await self._quiz_reveal_current(room_id)
            return

        if room.game != "mafia" or not game:
            return

        target_raw = (data.get("target") or "").strip()
        target_nick = self._target_nick(room, target_raw)

        if t == "mafia_chat":
            text = (data.get("text") or "").strip()
            if not text:
                return

            await self._broadcast_mafia(
                room_id,
                {
                    "type": "mafia_chat",
                    "nickname": my_nick,
                    "text": text,
                },
            )
            return

        if t == "mafia_kill":
            await self.system(room_id, "🔪 Мафия выбрала цель.")
            res = game.submit_kill_vote(my_nick, target_nick)
            if res:
                await self.broadcast(room_id, res)
                await self.broadcast(room_id, game.night_progress())
            return

        if t == "mafia_check":
            await self.system(room_id, "🕵️ Шериф сделал проверку.")
            ok, msg = game.sheriff_check(my_nick, target_nick)
            await self.send_to(
                room_id,
                client_id,
                {
                    "type": "sheriff_result",
                    "ok": ok,
                    "text": msg,
                    "target": target_raw,
                    "target_nick": target_nick,
                },
            )
            if ok:
                await self.broadcast(room_id, game.night_progress())
            return

        if t == "mafia_heal":
            await self.system(room_id, "🩺 Доктор сделал свой ход.")
            res = game.submit_heal(my_nick, target_nick)
            if res:
                if isinstance(res, dict) and res.get("type") == "doctor_healed":
                    await self.send_to(room_id, client_id, {"type": "doctor_healed", "target_nick": target_nick})
                    await self.broadcast(room_id, game.night_progress())
                else:
                    await self.send_to(room_id, client_id, res)
            return

        if t == "mafia_vote":
            res = game.submit_day_vote(my_nick, target_nick)
            if not res:
                return

            await self.system(room_id, f"🗳 {my_nick} проголосовал(а) за {target_nick}.")

            if isinstance(res, dict) and res.get("type") == "day_result":
                self._cancel_phase_timer(room)
                await self._post_mafia_resolution(room_id, res)
                return

            await self.broadcast(room_id, res)
            return


    async def _crocodile_start(self, room_id: str):
        room = self._ensure_room(room_id)

        if len(room.participants) < 2:
            await self.system(room_id, "Для игры «Крокодил» нужно минимум 2 участника.")
            return

        game = CrocodileGame(players=dict(room.participants))
        started = game.start()

        if started.get("error"):
            await self.system(room_id, started["error"])
            return

        room.game_instance = game
        room.status = "running"
        room.game = "crocodile"
        room.crocodile_last_state = started

        await self.broadcast(room_id, {"type": "game_status", "status": "running"})
        await self.broadcast(room_id, {"type": "phase", "phase": "crocodile"})
        await self.broadcast(room_id, started)

        for cid in room.participants.keys():
            await self.send_to(room_id, cid, game.private_view_for(cid))

        await self.system(
            room_id,
            f"🐊 Игра «Крокодил» началась. Рисует игрок: {game.drawer_nickname}. У вас 2 минуты."
        )

        await self._start_phase_timer(room_id, "crocodile_round", CROCODILE_ROUND_SECONDS)

    async def _crocodile_stop(self, room_id: str):
        room = self._ensure_room(room_id)
        self._cancel_phase_timer(room)
        room.status = "stopped"
        room.game_instance = None
        room.crocodile_last_state = None

        await self.broadcast(room_id, {"type": "game_status", "status": "stopped"})
        await self.broadcast(room_id, {"type": "phase", "phase": "lobby"})

    async def _crocodile_finish(self, room_id: str, payload: dict):
        room = self._ensure_room(room_id)

        await self.broadcast(room_id, payload)

        if payload.get("timeout"):
            await self.system(
                room_id,
                f"⌛ Время вышло. Никто не угадал. Загаданная фраза: {payload.get('secret_phrase', '—')}"
            )
        else:
            await self.system(
                room_id,
                f"🏆 Игра окончена! Победил(а): {payload.get('winner_nickname', '—')}. "
                f"Фраза была: {payload.get('secret_phrase', '—')}"
            )

        await self._crocodile_stop(room_id)