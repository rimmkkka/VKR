# app/main.py
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .models import create_db_and_tables
from .api.auth import router as auth_router
from .api.rooms import router as rooms_router, get_manager
from .api.games import router as games_router

app = FastAPI()

BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

app.include_router(auth_router)
app.include_router(rooms_router)
app.include_router(games_router)


@app.on_event("startup")
def on_startup():
    create_db_and_tables()


@app.get("/")
async def home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/games")
async def games(request: Request):
    return templates.TemplateResponse("games.html", {"request": request})


@app.get("/rooms/{room_id}")
async def room_page(request: Request, room_id: str):
    manager = get_manager()
    room = manager.get_room(room_id)
    if not room:
        room = {
            "id": room_id,
            "name": f"Комната {room_id[:6]}",
            "game": "mafia",
            "status": "stopped",
        }
    return templates.TemplateResponse("room.html", {"request": request, "room": room})


@app.get("/quiz-builder")
async def quiz_builder(request: Request):
    room_id = request.query_params.get("room_id")
    return templates.TemplateResponse(
        "quiz_builder.html",
        {
            "request": request,
            "room_id": room_id,
        },
    )


@app.websocket("/ws/rooms/{room_id}")
async def ws_room(websocket: WebSocket, room_id: str):
    manager = get_manager()
    client_id = str(uuid4())

    await manager.connect(room_id, client_id, websocket)

    try:
        while True:
            data = await websocket.receive_json()
            try:
                await manager.handle_message(room_id, client_id, data)
            except Exception as e:
                await manager.send_to(
                    room_id,
                    client_id,
                    {
                        "type": "system",
                        "text": f"Ошибка сервера при обработке действия: {type(e).__name__}: {e}",
                    },
                )
                import traceback
                traceback.print_exc()

    except WebSocketDisconnect:
        await manager.disconnect(room_id, client_id)

    except Exception:
        import traceback
        traceback.print_exc()
        await manager.disconnect(room_id, client_id)