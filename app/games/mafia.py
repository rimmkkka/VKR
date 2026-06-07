# app/games/mafia.py
from __future__ import annotations

import random
from typing import Dict, List, Optional, Tuple


class MafiaGame:

    def __init__(self, players: List[str]):
        self.players = [p.strip() for p in players if p and p.strip()]
        self.roles: Dict[str, str] = {}  # nick -> role
        self.alive: Dict[str, bool] = {}

        self.phase: str = "stopped"

        # Night state
        # mafia_votes: mafia_nick -> target_nick | "__SKIP__"
        self.mafia_votes: Dict[str, str] = {}
        self.doctor_choice: Optional[str] = None
        self.doctor_done: Dict[int, bool] = {}
        self.sheriff_done: Dict[int, bool] = {}

        # Day state
        # day_votes: voter_nick -> target_nick | "__SKIP__"
        self.day_votes: Dict[str, str] = {}

        self.night_index: int = 0
        self.day_index: int = 0

        # private results cache (optional)
        self.last_sheriff_checks: Dict[int, Dict[str, bool]] = {}  # night_index -> target->is_mafia

    SKIP = "__SKIP__"

    def is_alive(self, nick: str) -> bool:
        return bool(self.alive.get(nick, False))

    def living_players(self) -> List[str]:
        return [p for p in self.players if self.is_alive(p)]

    def _alive_mafia(self) -> List[str]:
        return [p for p in self.living_players() if self.roles.get(p) == "mafia"]

    def _alive_civilians(self) -> List[str]:
        return [p for p in self.living_players() if self.roles.get(p) != "mafia"]

    def _validate_target(self, target: str) -> bool:
        return bool(target) and target in self.alive and self.is_alive(target)

    def _check_game_over(self) -> Optional[dict]:
        mafia = len(self._alive_mafia())
        civ = len(self._alive_civilians())
        if mafia == 0:
            self.phase = "ended"
            return {"type": "game_over", "winner": "civilians", "text": "🎉 Мирные победили! Вся мафия устранена."}
        if mafia >= civ:
            self.phase = "ended"
            return {"type": "game_over", "winner": "mafia", "text": "😈 Мафия победила! Мафии стало не меньше, чем мирных."}
        return None

    def _night_required_done(self) -> bool:

        alive_mafia = self._alive_mafia()
        mafia_done = all(m in self.mafia_votes for m in alive_mafia)

        # доктор/шериф могут отсутствовать (если так вышло с раздачей у малого состава),
        # но у нас они всегда есть после start().
        doctor_nick = self._find_role("doctor")
        sheriff_nick = self._find_role("sheriff")

        doc_ok = True
        if doctor_nick and self.is_alive(doctor_nick):
            doc_ok = self.doctor_done.get(self.night_index, False)

        sh_ok = True
        if sheriff_nick and self.is_alive(sheriff_nick):
            sh_ok = self.sheriff_done.get(self.night_index, False)

        return mafia_done and doc_ok and sh_ok

    def _find_role(self, role: str) -> Optional[str]:
        for n, r in self.roles.items():
            if r == role:
                return n
        return None


    def start(self) -> dict:
        if len(self.players) < 4:
            return {"error": "Для Мафии нужно минимум 4 игрока"}

        players = self.players[:]
        random.shuffle(players)

        mafia_count = max(1, len(players) // 3)
        mafia = players[:mafia_count]
        rest = players[mafia_count:]

        sheriff = rest[0]
        doctor = rest[1] if len(rest) > 1 else rest[0]

        self.roles = {p: "civilian" for p in players}
        for m in mafia:
            self.roles[m] = "mafia"
        self.roles[sheriff] = "sheriff"
        self.roles[doctor] = "doctor"

        self.alive = {p: True for p in players}

        self.phase = "night"
        self.night_index = 1
        self.day_index = 0

        self.mafia_votes.clear()
        self.day_votes.clear()
        self.doctor_choice = None
        self.doctor_done = {}
        self.sheriff_done = {}
        self.last_sheriff_checks = {}

        return {"roles": dict(self.roles), "phase": self.phase}

    # ----------------- Night actions -----------------

    def submit_kill_vote(self, voter: str, target: str) -> Optional[dict]:
        if self.phase == "ended":
            return {"type": "system", "text": "Игра завершена"}
        if self.phase != "night":
            return {"type": "system", "text": f"Убийство возможно только ночью. Фаза: {self.phase}"}

        voter = (voter or "").strip()
        target = (target or "").strip()

        if not voter or voter not in self.roles:
            return {"type": "system", "text": "Неизвестный игрок"}
        if not self.is_alive(voter):
            return {"type": "system", "text": "Мёртвые не действуют"}
        if self.roles.get(voter) != "mafia":
            return {"type": "system", "text": "Убивать может только мафия"}

        if not self._validate_target(target):
            return {"type": "system", "text": "Неверная цель (цель должна быть живой)"}
        if target == voter:
            return {"type": "system", "text": "Нельзя выбрать самого себя"}

        # ✅ фиксируем голос мафии, но ночь не завершаем!
        self.mafia_votes[voter] = target

        alive_mafia = self._alive_mafia()
        done = sum(1 for m in alive_mafia if m in self.mafia_votes)
        needed = len(alive_mafia)

        return {"type": "mafia_kill_selected", "target": target, "votes": done, "needed": needed}

    def sheriff_check(self, sheriff: str, target: str) -> Tuple[bool, str]:
        if self.phase == "ended":
            return False, "Игра завершена"
        if self.phase != "night":
            return False, "Проверка возможна только ночью"

        sheriff = (sheriff or "").strip()
        target = (target or "").strip()

        if not sheriff or sheriff not in self.roles:
            return False, "Неизвестный игрок"
        if not self.is_alive(sheriff):
            return False, "Вы мертвы"
        if self.roles.get(sheriff) != "sheriff":
            return False, "Проверять может только шериф"

        # 1 раз за ночь (или пропуск)
        if self.sheriff_done.get(self.night_index, False):
            return False, "Этой ночью вы уже действовали"

        if not self._validate_target(target):
            return False, "Неверная цель (цель должна быть живой)"

        is_mafia = self.roles.get(target) == "mafia"
        self.sheriff_done[self.night_index] = True
        self.last_sheriff_checks.setdefault(self.night_index, {})[target] = is_mafia
        return True, ("Это МАФИЯ 😈" if is_mafia else "Не мафия ✅")

    def submit_heal(self, doctor: str, target: str) -> Optional[dict]:
        if self.phase == "ended":
            return {"type": "system", "text": "Игра завершена"}
        if self.phase != "night":
            return {"type": "system", "text": f"Лечить можно только ночью. Фаза: {self.phase}"}

        doctor = (doctor or "").strip()
        target = (target or "").strip()

        if not doctor or doctor not in self.roles:
            return {"type": "system", "text": "Неизвестный игрок"}
        if not self.is_alive(doctor):
            return {"type": "system", "text": "Вы мертвы"}
        if self.roles.get(doctor) != "doctor":
            return {"type": "system", "text": "Лечить может только доктор"}

        if self.doctor_done.get(self.night_index, False):
            return {"type": "system", "text": "Этой ночью вы уже действовали"}

        if not self._validate_target(target):
            return {"type": "system", "text": "Неверная цель (цель должна быть живой)"}

        self.doctor_choice = target
        self.doctor_done[self.night_index] = True
        return {"type": "doctor_healed", "target": target}

    def role_skip(self, nick: str) -> dict:
        """
        Кнопка "Пропустить".
        Ночь:
          - мафия: фиксируем голос SKIP
          - доктор: отмечаем done без выбора
          - шериф: отмечаем done без проверки
        День:
          - любой живой: голос SKIP (воздержался)
        """
        if self.phase == "ended":
            return {"type": "system", "text": "Игра завершена"}

        nick = (nick or "").strip()
        if not nick or nick not in self.roles:
            return {"type": "system", "text": "Неизвестный игрок"}
        if not self.is_alive(nick):
            return {"type": "system", "text": "Вы мертвы"}

        role = self.roles.get(nick)

        if self.phase == "night":
            if role == "mafia":
                self.mafia_votes[nick] = self.SKIP
                alive_mafia = self._alive_mafia()
                done = sum(1 for m in alive_mafia if m in self.mafia_votes)
                needed = len(alive_mafia)
                return {"type": "mafia_skip", "nickname": nick, "votes": done, "needed": needed}

            if role == "doctor":
                if self.doctor_done.get(self.night_index, False):
                    return {"type": "system", "text": "Этой ночью вы уже действовали"}
                self.doctor_choice = None
                self.doctor_done[self.night_index] = True
                return {"type": "doctor_skip", "nickname": nick}

            if role == "sheriff":
                if self.sheriff_done.get(self.night_index, False):
                    return {"type": "system", "text": "Этой ночью вы уже действовали"}
                self.sheriff_done[self.night_index] = True
                return {"type": "sheriff_skip", "nickname": nick}

            # мирным ночью пропуск не нужен, но позволим "ok"
            return {"type": "civilian_skip", "nickname": nick}

        if self.phase == "day":
            # дневной "воздержался" (чтобы считалось что он проголосовал)
            self.day_votes[nick] = self.SKIP
            alive = self.living_players()
            return {"type": "vote_skip", "voter": nick, "votes": len(self.day_votes), "needed": len(alive)}

        return {"type": "system", "text": "Сейчас пропуск недоступен"}

    def night_progress(self) -> dict:
        """
        Для UI — прогресс ночи (кто уже сделал действия).
        """
        alive_mafia = self._alive_mafia()
        mafia_done = sum(1 for m in alive_mafia if m in self.mafia_votes)
        mafia_needed = len(alive_mafia)

        doctor_nick = self._find_role("doctor")
        sheriff_nick = self._find_role("sheriff")

        doctor_needed = 1 if (doctor_nick and self.is_alive(doctor_nick)) else 0
        sheriff_needed = 1 if (sheriff_nick and self.is_alive(sheriff_nick)) else 0

        doctor_done = 1 if self.doctor_done.get(self.night_index, False) else 0
        sheriff_done = 1 if self.sheriff_done.get(self.night_index, False) else 0

        return {
            "type": "night_progress",
            "mafia_done": mafia_done,
            "mafia_needed": mafia_needed,
            "doctor_done": doctor_done,
            "doctor_needed": doctor_needed,
            "sheriff_done": sheriff_done,
            "sheriff_needed": sheriff_needed,
        }

    def force_end_night(self) -> dict:
        """
        Вызывается таймером.
        Перед развязкой — автопропуск тем, кто не успел.
        """
        if self.phase != "night":
            return {"type": "system", "text": "Ночь уже не активна"}

        # autocommit skips
        for m in self._alive_mafia():
            if m not in self.mafia_votes:
                self.mafia_votes[m] = self.SKIP

        doctor_nick = self._find_role("doctor")
        if doctor_nick and self.is_alive(doctor_nick) and not self.doctor_done.get(self.night_index, False):
            self.doctor_choice = None
            self.doctor_done[self.night_index] = True

        sheriff_nick = self._find_role("sheriff")
        if sheriff_nick and self.is_alive(sheriff_nick) and not self.sheriff_done.get(self.night_index, False):
            self.sheriff_done[self.night_index] = True

        # now resolve
        return self._resolve_night()

    def _resolve_night(self) -> dict:
        # Выбираем жертву по большинству среди НЕ-SKIP голосов
        counts: Dict[str, int] = {}
        for _, tgt in self.mafia_votes.items():
            if tgt and tgt != self.SKIP:
                counts[tgt] = counts.get(tgt, 0) + 1

        killed: Optional[str] = None
        if counts:
            max_votes = max(counts.values())
            leaders = [t for t, c in counts.items() if c == max_votes]
            victim = random.choice(leaders)

            # доктор спасает?
            if self.doctor_choice and self.doctor_choice == victim:
                killed = None
            else:
                self.alive[victim] = False
                killed = victim

        # cleanup night
        self.mafia_votes.clear()
        self.doctor_choice = None

        game_over = self._check_game_over()

        if self.phase != "ended":
            self.phase = "day"
            self.day_index += 1
            self.day_votes.clear()

        return {"type": "night_result", "killed": killed, "phase": self.phase, "game_over": game_over}

    # ----------------- Day actions -----------------

    def submit_day_vote(self, voter: str, target: str) -> Optional[dict]:
        if self.phase == "ended":
            return {"type": "system", "text": "Игра завершена"}
        if self.phase != "day":
            return {"type": "system", "text": f"Голосование возможно только днём. Фаза: {self.phase}"}

        voter = (voter or "").strip()
        target = (target or "").strip()

        if not voter or voter not in self.roles:
            return {"type": "system", "text": "Неизвестный голосующий"}
        if not self.is_alive(voter):
            return {"type": "system", "text": "Мёртвые не голосуют"}
        if not self._validate_target(target):
            return {"type": "system", "text": "Неверная цель (цель должна быть живой)"}

        self.day_votes[voter] = target

        alive = self.living_players()
        if len(self.day_votes) < len(alive):
            return {"type": "vote_cast", "voter": voter, "target": target, "votes": len(self.day_votes), "needed": len(alive)}

        # если все проголосовали — можно завершить день раньше таймера (оставим так)
        return self._resolve_day()

    def force_end_day(self) -> dict:
        if self.phase != "day":
            return {"type": "system", "text": "День уже не активен"}
        # автопропуск тем, кто не проголосовал
        for p in self.living_players():
            if p not in self.day_votes:
                self.day_votes[p] = self.SKIP
        return self._resolve_day()

    def _resolve_day(self) -> dict:
        counts: Dict[str, int] = {}
        for _, tgt in self.day_votes.items():
            if tgt and tgt != self.SKIP:
                counts[tgt] = counts.get(tgt, 0) + 1

        executed: Optional[str] = None
        if counts:
            max_votes = max(counts.values())
            leaders = [t for t, c in counts.items() if c == max_votes]
            executed = random.choice(leaders)
            self.alive[executed] = False

        self.day_votes.clear()

        game_over = self._check_game_over()

        if self.phase != "ended":
            self.phase = "night"
            self.night_index += 1

        return {"type": "day_result", "executed": executed, "phase": self.phase, "game_over": game_over}