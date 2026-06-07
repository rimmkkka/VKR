//games.js

function getToken() {
  return localStorage.getItem("access_token");
}

function authHeaders() {
  const token = getToken();
  return token
    ? {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + token,
      }
    : {
        "Content-Type": "application/json",
      };
}

function requireAuth() {
  const token = getToken();

  if (!token) {
    if (window.openAuthModal) {
      window.openAuthModal();
    } else {
      alert("Для создания комнаты необходимо войти в аккаунт.");
    }
    return false;
  }

  return true;
}


async function apiGet(url) {
  const res = await fetch(url, {
    headers: getToken() ? { "Authorization": "Bearer " + getToken() } : {},
  });

  if (res.status === 401) {
    localStorage.removeItem("access_token");
    if (window.openAuthModal) window.openAuthModal();
    throw new Error("Необходима авторизация");
  }

  if (!res.ok) {
    throw new Error(await res.text());
  }

  return res.json();
}

async function apiPost(url, body) {
  const res = await fetch(url, {
    method: "POST",
    headers: authHeaders(),
    body: JSON.stringify(body),
  });

  if (res.status === 401) {
    localStorage.removeItem("access_token");
    if (window.openAuthModal) window.openAuthModal();
    throw new Error("Необходима авторизация");
  }

  if (!res.ok) {
    const data = await res.json().catch(() => ({ detail: "Ошибка" }));
    throw new Error(data.detail || "Ошибка");
  }

  return res.json();
}


function setMsg(el, text, ok = false) {
  if (!el) return;
  el.textContent = text;
  el.className = "sidebar-msg " + (ok ? "ok" : "error");
  el.style.display = "block";
}

function roomItemHtml(room) {
  const id = room.id || room.room_id || room.roomId;
  const name = room.name || "Комната";
  const players = room.players_count || (room.players ? room.players.length : 0);

  const gameMap = {
    mafia: "Мафия",
    quiz: "Квиз",
    storytelling: "Продолжи историю",
    crocodile: "Крокодил",
  };

  const game = room.game ? `• ${gameMap[room.game] || room.game}` : "";

  return `
    <a class="room-item" href="/rooms/${id}">
      <div class="room-item-top">
        <div class="room-item-name">${name}</div>
        <div class="room-item-pill">${players} чел.</div>
      </div>
      <div class="room-item-sub">${id} ${game}</div>
    </a>
  `;
}

async function loadRooms() {
  const list = document.getElementById("roomsList");
  if (!list) return;

  list.innerHTML = `<div class="rooms-empty">Загрузка…</div>`;

  try {
    const rooms = await apiGet("/api/rooms");

    if (!rooms.length) {
      list.innerHTML = `<div class="rooms-empty">Пока нет активных комнат</div>`;
      return;
    }

    list.innerHTML = rooms.map(roomItemHtml).join("");
  } catch (e) {
    list.innerHTML = `<div class="rooms-empty">Не удалось загрузить комнаты</div>`;
  }
}


document.addEventListener("DOMContentLoaded", () => {
  const roomMsg = document.getElementById("roomMsg");
  const roomCodeInput = document.getElementById("roomCode");
  const roomNameInput = document.getElementById("roomName");

  // Обновить список комнат
  document
    .getElementById("refreshRoomsBtn")
    ?.addEventListener("click", loadRooms);

  // Войти по коду комнаты
  document
    .getElementById("joinRoomBtn")
    ?.addEventListener("click", () => {
      const id = roomCodeInput?.value?.trim();
      if (!id) {
        setMsg(roomMsg, "Введите код комнаты");
        return;
      }
      window.location.href = `/rooms/${id}`;
    });

  // Создать комнату из боковой панели
  document
    .getElementById("createRoomBtn")
    ?.addEventListener("click", async () => {
      if (!requireAuth()) return;

      const name = roomNameInput?.value?.trim() || "Новая комната";

      try {
        const room = await apiPost("/api/rooms", {
          name,
          game: "mafia",
        });

        const id = room.id || room.room_id || room.roomId;

        setMsg(roomMsg, "Комната создана ✅", true);
        setTimeout(() => {
          window.location.href = `/rooms/${id}`;
        }, 400);
      } catch (e) {
        setMsg(roomMsg, e.message || "Ошибка создания");
      }
    });

  // Создать комнату с выбранной игрой из карточки
  document.querySelectorAll(".game-card .game-link").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      if (!requireAuth()) return;

      const card = e.target.closest(".game-card");
      if (!card) return;

      const title =
        card.querySelector("h3")?.textContent?.trim() || "Комната";
      const game = card.dataset.game || "mafia";

      try {
        const room = await apiPost("/api/rooms", {
          name: title,
          game: game,
        });

        const id = room.id || room.room_id || room.roomId;
        window.location.href = `/rooms/${id}`;
      } catch (err) {
        setMsg(roomMsg, err.message || "Ошибка создания");
      }
    });
  });

  loadRooms();
});