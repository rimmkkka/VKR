//auth_ui.js

(function () {
  const tokenKey = "access_token";

  const $ = (id) => document.getElementById(id);

  const authModal = $("authModal");
  const openAuthBtn = $("openAuth");     // может быть на главной
  const profileBtn = $("profileBtn");   // на /games и /rooms
  const closeAuthBtn = $("closeAuth");

  const tabRegister = $("tabRegister");
  const tabLogin = $("tabLogin");
  const registerForm = $("registerForm");
  const loginForm = $("loginForm");
  const regMsg = $("regMsg");
  const logMsg = $("logMsg");

  const profileBackdrop = $("profileBackdrop");
  const closeProfile = $("closeProfile");
  const profileNick = $("profileNick");
  const profileEmail = $("profileEmail");
  const logoutBtn = $("logoutBtn");

  function getToken() {
    return localStorage.getItem(tokenKey);
  }

  function setToken(token) {
    localStorage.setItem(tokenKey, token);
  }

  function clearToken() {
    localStorage.removeItem(tokenKey);
  }

  function clearMsgs() {
    if (regMsg) { regMsg.className = "auth-msg"; regMsg.textContent = ""; }
    if (logMsg) { logMsg.className = "auth-msg"; logMsg.textContent = ""; }
  }

  function showModal() {
    if (!authModal) return;
    authModal.classList.add("open");
  }

  function hideModal() {
    if (!authModal) return;
    authModal.classList.remove("open");
  }

  function showProfileDrawer() {
    if (!profileBackdrop) return;
    profileBackdrop.classList.add("open");
  }

  function hideProfileDrawer() {
    if (!profileBackdrop) return;
    profileBackdrop.classList.remove("open");
  }

  function setTab(which) {
    if (!tabRegister || !tabLogin || !registerForm || !loginForm) return;

    const isReg = which === "register";
    tabRegister.classList.toggle("active", isReg);
    tabLogin.classList.toggle("active", !isReg);
    registerForm.classList.toggle("hidden", !isReg);
    loginForm.classList.toggle("hidden", isReg);
    clearMsgs();
  }

  async function fetchMe() {
    const token = getToken();
    if (!token) return null;

    const res = await fetch("/auth/me", {
      headers: { "Authorization": "Bearer " + token }
    });

    if (!res.ok) return null;
    return await res.json().catch(() => null);
  }

  async function refreshHeaderAuthState() {
  const token = getToken();
  const gamesLinks = document.querySelectorAll(".auth-only-link");

  if (!token) {
    if (openAuthBtn) openAuthBtn.textContent = "Войти / Регистрация";
    if (profileBtn) profileBtn.textContent = "Войти / Регистрация";

    gamesLinks.forEach(link => {
      link.style.display = "none";
    });

    return;
  }

  const me = await fetchMe();

  if (!me) {
    clearToken();

    if (openAuthBtn) openAuthBtn.textContent = "Войти / Регистрация";
    if (profileBtn) profileBtn.textContent = "Войти / Регистрация";

    gamesLinks.forEach(link => {
      link.style.display = "none";
    });

    return;
  }

  if (openAuthBtn) openAuthBtn.textContent = "Профиль";
  if (profileBtn) profileBtn.textContent = "Профиль";

  if (profileNick) profileNick.textContent = me.nickname || "—";
  if (profileEmail) profileEmail.textContent = me.email || "—";

  gamesLinks.forEach(link => {
    link.style.display = "inline-block";
  });
}

  window.openAuthModal = showModal;

  if (openAuthBtn) {
    openAuthBtn.addEventListener("click", async (e) => {
      e.preventDefault();
      await refreshHeaderAuthState();
      const token = getToken();
      if (!token) showModal();
      else showProfileDrawer();
    });
  }

  if (profileBtn) {
    profileBtn.addEventListener("click", async (e) => {
      e.preventDefault();
      await refreshHeaderAuthState();
      const token = getToken();
      if (!token) showModal();
      else showProfileDrawer();
    });
  }

  if (closeAuthBtn) {
    closeAuthBtn.addEventListener("click", (e) => {
      e.preventDefault();
      hideModal();
    });
  }

  if (authModal) {
    authModal.addEventListener("click", (e) => {
      if (e.target === authModal) hideModal();
    });
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape") hideModal();
    });
  }

  if (closeProfile) {
    closeProfile.addEventListener("click", (e) => {
      e.preventDefault();
      hideProfileDrawer();
    });
  }

  if (profileBackdrop) {
    profileBackdrop.addEventListener("click", (e) => {
      if (e.target === profileBackdrop) hideProfileDrawer();
    });
  }

  if (tabRegister) tabRegister.addEventListener("click", () => setTab("register"));
  if (tabLogin) tabLogin.addEventListener("click", () => setTab("login"));



  if (registerForm) {
    registerForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearMsgs();

      const email = $("regEmail")?.value?.trim();
      const nickname = $("regNick")?.value?.trim();
      const password = $("regPassword")?.value;

      if (!email || !password || !nickname) return;

      if (nickname.length < 3) {
        regMsg.textContent = "Ник должен быть минимум 3 символа";
        regMsg.className = "auth-msg error";
        return;
      }

      const res = await fetch("/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password, nickname })
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({ detail: "Ошибка регистрации" }));
        regMsg.textContent = data.detail || "Ошибка регистрации";
        regMsg.className = "auth-msg error";
        return;
      }

      const data = await res.json();
      setToken(data.access_token);

      regMsg.textContent = "Успешно ✅";
      regMsg.className = "auth-msg ok";
      await refreshHeaderAuthState();

      setTimeout(() => {
        hideModal();
      }, 400);
    });
  }


  if (loginForm) {
    loginForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearMsgs();

      const email = $("logEmail")?.value?.trim();
      const password = $("logPassword")?.value;
      if (!email || !password) return;

      const form = new URLSearchParams();
      form.append("username", email);
      form.append("password", password);

      const res = await fetch("/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: form.toString()
      });

      if (!res.ok) {
        const data = await res.json().catch(() => ({ detail: "Ошибка входа" }));
        logMsg.textContent = data.detail || "Ошибка входа";
        logMsg.className = "auth-msg error";
        return;
      }

      const data = await res.json();
      setToken(data.access_token);

      logMsg.textContent = "Вы вошли ✅";
      logMsg.className = "auth-msg ok";
      await refreshHeaderAuthState();

      setTimeout(() => {
        hideModal();
      }, 400);
    });
  }

  if (logoutBtn) {
    logoutBtn.addEventListener("click", (e) => {
      e.preventDefault();
      clearToken();
      hideProfileDrawer();
      refreshHeaderAuthState();

      window.location.href = "/";
    });
  }

  setTab("register");
  refreshHeaderAuthState();

  window.AuthUI = {
    openModal: showModal,
    refreshHeaderAuthState,
    fetchMe,
  };
})();