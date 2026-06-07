#games.py

from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session, select

from ..db import get_session
from ..db_models import QuizQuestion, QuizTopic, User
from ..deps import get_current_user

router = APIRouter(prefix="/api/games", tags=["games"])


DEFAULT_QUIZ_TOPICS: List[Dict[str, Any]] = [
    {
        "title": "Python и IT",
        "description": "Python, веб, алгоритмы, базы данных и backend.",
        "questions": [
            {"question_text": "Какой оператор в Python проверяет равенство?", "option_a": "=", "option_b": "==", "option_c": "!=", "option_d": ":=", "correct_option": "B"},
            {"question_text": "Какой тип данных изменяемый?", "option_a": "tuple", "option_b": "str", "option_c": "list", "option_d": "frozenset", "correct_option": "C"},
            {"question_text": "Какой фреймворк используется в SyncPlay?", "option_a": "Django", "option_b": "Flask", "option_c": "FastAPI", "option_d": "Laravel", "correct_option": "C"},
            {"question_text": "Какой метод HTTP обычно создаёт сущность?", "option_a": "GET", "option_b": "POST", "option_c": "DELETE", "option_d": "HEAD", "correct_option": "B"},
            {"question_text": "Что из этого является словарём?", "option_a": "[1,2,3]", "option_b": "(1,2,3)", "option_c": "{'a': 1}", "option_d": "{1,2,3}", "correct_option": "C"},
            {"question_text": "Какой тег создаёт ссылку в HTML?", "option_a": "<p>", "option_b": "<a>", "option_c": "<div>", "option_d": "<linkto>", "correct_option": "B"},
            {"question_text": "CSS-свойство для цвета текста?", "option_a": "font-color", "option_b": "text-color", "option_c": "color", "option_d": "foreground", "correct_option": "C"},
            {"question_text": "Как называется двустороннее соединение в реальном времени?", "option_a": "REST", "option_b": "WebSocket", "option_c": "SOAP", "option_d": "FTP", "correct_option": "B"},
            {"question_text": "Какой метод списка добавляет элемент в конец?", "option_a": "append()", "option_b": "push()", "option_c": "add()", "option_d": "extend_one()", "correct_option": "A"},
            {"question_text": "Что такое SQL Server?", "option_a": "Фреймворк", "option_b": "СУБД", "option_c": "Браузер", "option_d": "Язык программирования", "correct_option": "B"},
        ],
    },
    {
        "title": "Кино и сериалы",
        "description": "Фильмы, сериалы, персонажи и известные франшизы.",
        "questions": [
            {"question_text": "Кто снял «Титаник»?", "option_a": "Нолан", "option_b": "Кэмерон", "option_c": "Спилберг", "option_d": "Финчер", "correct_option": "B"},
            {"question_text": "Кто такой Тони Старк?", "option_a": "Халк", "option_b": "Тор", "option_c": "Железный человек", "option_d": "Соколиный глаз", "correct_option": "C"},
            {"question_text": "Как называется школа магии в Гарри Поттере?", "option_a": "Хогвартс", "option_b": "Нарния", "option_c": "Камелот", "option_d": "Оксфорд", "correct_option": "A"},
            {"question_text": "В каком фильме выбирают красную или синюю таблетку?", "option_a": "Начало", "option_b": "Матрица", "option_c": "Интерстеллар", "option_d": "Дюна", "correct_option": "B"},
            {"question_text": "Кто нес Кольцо Всевластья?", "option_a": "Сэм", "option_b": "Фродо", "option_c": "Бильбо", "option_d": "Арагорн", "correct_option": "B"},
            {"question_text": "Как зовут капитана «Черной жемчужины»?", "option_a": "Уилл Тёрнер", "option_b": "Джек Воробей", "option_c": "Барбосса", "option_d": "Дэви Джонс", "correct_option": "B"},
            {"question_text": "Какой сериал про Железный трон?", "option_a": "Ведьмак", "option_b": "Игра престолов", "option_c": "Викинги", "option_d": "Шерлок", "correct_option": "B"},
            {"question_text": "Кто сыграл Джокера в «Тёмном рыцаре»?", "option_a": "Хит Леджер", "option_b": "Феникс", "option_c": "Лето", "option_d": "Николсон", "correct_option": "A"},
            {"question_text": "В какой саге есть джедаи?", "option_a": "Стартрек", "option_b": "Звёздные войны", "option_c": "Аватар", "option_d": "Дюна", "correct_option": "B"},
            {"question_text": "Какой режиссер известен фильмом «Начало»?", "option_a": "Кэмерон", "option_b": "Нолан", "option_c": "Кубрик", "option_d": "Скотт", "correct_option": "B"},
        ],
    },
    {
        "title": "История и география",
        "description": "Столицы, страны, исторические события и открытия.",
        "questions": [
            {"question_text": "Столица Франции?", "option_a": "Берлин", "option_b": "Мадрид", "option_c": "Париж", "option_d": "Рим", "correct_option": "C"},
            {"question_text": "Кто открыл Америку в 1492 году?", "option_a": "Колумб", "option_b": "Магеллан", "option_c": "Кук", "option_d": "Ньютон", "correct_option": "A"},
            {"question_text": "Столица Японии?", "option_a": "Сеул", "option_b": "Пекин", "option_c": "Токио", "option_d": "Осака", "correct_option": "C"},
            {"question_text": "Где находятся пирамиды Гизы?", "option_a": "Ирак", "option_b": "Египет", "option_c": "Турция", "option_d": "Марокко", "correct_option": "B"},
            {"question_text": "Самый большой океан?", "option_a": "Атлантический", "option_b": "Тихий", "option_c": "Индийский", "option_d": "Северный Ледовитый", "correct_option": "B"},
            {"question_text": "Столица Великобритании?", "option_a": "Лондон", "option_b": "Манчестер", "option_c": "Ливерпуль", "option_d": "Глазго", "correct_option": "A"},
            {"question_text": "Первый человек в космосе?", "option_a": "Армстронг", "option_b": "Гагарин", "option_c": "Леонов", "option_d": "Титов", "correct_option": "B"},
            {"question_text": "Столица Италии?", "option_a": "Милан", "option_b": "Рим", "option_c": "Венеция", "option_d": "Неаполь", "correct_option": "B"},
            {"question_text": "В какой стране Берлин?", "option_a": "Австрия", "option_b": "Германия", "option_c": "Швейцария", "option_d": "Бельгия", "correct_option": "B"},
            {"question_text": "Как назывался торговый путь между Китаем и Европой?", "option_a": "Морской путь", "option_b": "Шёлковый путь", "option_c": "Янтарный путь", "option_d": "Северный путь", "correct_option": "B"},
        ],
    },
    {
        "title": "Наука и космос",
        "description": "Физика, биология, химия, астрономия.",
        "questions": [
            {"question_text": "Какая планета Красная?", "option_a": "Марс", "option_b": "Венера", "option_c": "Юпитер", "option_d": "Сатурн", "correct_option": "A"},
            {"question_text": "Какой газ нужен человеку для дыхания?", "option_a": "Азот", "option_b": "Кислород", "option_c": "Гелий", "option_d": "Водород", "correct_option": "B"},
            {"question_text": "Как называется спутник Земли?", "option_a": "Титан", "option_b": "Луна", "option_c": "Фобос", "option_d": "Европа", "correct_option": "B"},
            {"question_text": "При какой температуре кипит вода?", "option_a": "90", "option_b": "100", "option_c": "120", "option_d": "80", "correct_option": "B"},
            {"question_text": "Какой орган перекачивает кровь?", "option_a": "Мозг", "option_b": "Лёгкие", "option_c": "Сердце", "option_d": "Печень", "correct_option": "C"},
            {"question_text": "Самая близкая к Земле звезда?", "option_a": "Сириус", "option_b": "Полярная", "option_c": "Солнце", "option_d": "Вега", "correct_option": "C"},
            {"question_text": "Химическая формула воды?", "option_a": "CO2", "option_b": "H2O", "option_c": "O2", "option_d": "NaCl", "correct_option": "B"},
            {"question_text": "Кто сформулировал закон тяготения?", "option_a": "Эйнштейн", "option_b": "Ньютон", "option_c": "Галилей", "option_d": "Дарвин", "correct_option": "B"},
            {"question_text": "Сколько планет в Солнечной системе?", "option_a": "7", "option_b": "8", "option_c": "9", "option_d": "10", "correct_option": "B"},
            {"question_text": "Какая планета самая большая?", "option_a": "Марс", "option_b": "Сатурн", "option_c": "Юпитер", "option_d": "Земля", "correct_option": "C"},
        ],
    },
]


def _topic_to_dict(topic: QuizTopic, question_count: int) -> Dict[str, Any]:
    return {
        "id": topic.id,
        "title": topic.title,
        "description": topic.description,
        "is_custom": topic.is_custom,
        "owner_email": topic.owner_email,
        "room_id": topic.room_id,
        "question_count": question_count,
        "created_at": topic.created_at.isoformat() if topic.created_at else None,
    }


def ensure_default_quiz_topics(session: Session) -> None:
    existing_titles = {t.title for t in session.exec(select(QuizTopic).where(QuizTopic.is_custom == False)).all()}

    for topic_data in DEFAULT_QUIZ_TOPICS:
        if topic_data["title"] in existing_titles:
            continue

        topic = QuizTopic(
            title=topic_data["title"],
            description=topic_data.get("description"),
            is_custom=False,
            owner_email=None,
            room_id=None,
        )
        session.add(topic)
        session.commit()
        session.refresh(topic)

        for idx, q in enumerate(topic_data["questions"], start=1):
            session.add(
                QuizQuestion(
                    topic_id=topic.id,
                    question_text=q["question_text"],
                    option_a=q["option_a"],
                    option_b=q["option_b"],
                    option_c=q["option_c"],
                    option_d=q["option_d"],
                    correct_option=q["correct_option"],
                    order_index=idx,
                )
            )
        session.commit()


@router.get("/quiz/topics")
def list_quiz_topics(
    room_id: Optional[str] = Query(default=None),
    session: Session = Depends(get_session),
):
    ensure_default_quiz_topics(session)

    stmt = select(QuizTopic)
    topics = session.exec(stmt).all()

    result: List[Dict[str, Any]] = []
    for topic in topics:
        if not topic.is_custom:
            pass
        else:
            if room_id and topic.room_id != room_id:
                continue
            if not room_id:
                continue

        count = len(session.exec(select(QuizQuestion).where(QuizQuestion.topic_id == topic.id)).all())
        result.append(_topic_to_dict(topic, count))

    result.sort(key=lambda x: (x["is_custom"], x["title"].lower()))
    return result


@router.get("/quiz/topics/{topic_id}")
def get_quiz_topic(topic_id: int, session: Session = Depends(get_session)):
    ensure_default_quiz_topics(session)

    topic = session.get(QuizTopic, topic_id)
    if not topic:
        raise HTTPException(status_code=404, detail="Тема квиза не найдена")

    questions = session.exec(
        select(QuizQuestion)
        .where(QuizQuestion.topic_id == topic_id)
        .order_by(QuizQuestion.order_index, QuizQuestion.id)
    ).all()

    return {
        **_topic_to_dict(topic, len(questions)),
        "questions": [
            {
                "id": q.id,
                "question_text": q.question_text,
                "option_a": q.option_a,
                "option_b": q.option_b,
                "option_c": q.option_c,
                "option_d": q.option_d,
                "correct_option": q.correct_option,
                "order_index": q.order_index,
            }
            for q in questions
        ],
    }


@router.post("/quiz/topics")
def create_quiz_topic(
    payload: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    title = (payload.get("title") or "").strip()
    description = (payload.get("description") or "").strip() or None
    questions = payload.get("questions") or []
    room_id = (payload.get("room_id") or "").strip() or None

    if len(title) < 3:
        raise HTTPException(status_code=422, detail="Название квиза должно быть минимум 3 символа")

    if not room_id:
        raise HTTPException(status_code=422, detail="room_id обязателен")

    if not isinstance(questions, list) or len(questions) < 5:
        raise HTTPException(status_code=422, detail="Квиз должен содержать минимум 5 вопросов")

    if len(questions) > 50:
        raise HTTPException(status_code=422, detail="Квиз может содержать максимум 50 вопросов")

    topic = QuizTopic(
        title=title,
        description=description,
        is_custom=True,
        owner_email=current_user.email,
        room_id=room_id,
    )
    session.add(topic)
    session.commit()
    session.refresh(topic)

    for idx, item in enumerate(questions, start=1):
        question_text = (item.get("question_text") or "").strip()
        option_a = (item.get("option_a") or "").strip()
        option_b = (item.get("option_b") or "").strip()
        option_c = (item.get("option_c") or "").strip()
        option_d = (item.get("option_d") or "").strip()
        correct_option = (item.get("correct_option") or "").strip().upper()

        if not question_text:
            raise HTTPException(status_code=422, detail=f"Вопрос #{idx}: пустой текст вопроса")
        if not all([option_a, option_b, option_c, option_d]):
            raise HTTPException(status_code=422, detail=f"Вопрос #{idx}: заполните все 4 варианта")
        if correct_option not in {"A", "B", "C", "D"}:
            raise HTTPException(status_code=422, detail=f"Вопрос #{idx}: correct_option должен быть A, B, C или D")

        session.add(
            QuizQuestion(
                topic_id=topic.id,
                question_text=question_text,
                option_a=option_a,
                option_b=option_b,
                option_c=option_c,
                option_d=option_d,
                correct_option=correct_option,
                order_index=int(item.get("order_index") or idx),
            )
        )

    session.commit()

    total = len(session.exec(select(QuizQuestion).where(QuizQuestion.topic_id == topic.id)).all())

    return {
        "ok": True,
        "topic": _topic_to_dict(topic, total),
    }