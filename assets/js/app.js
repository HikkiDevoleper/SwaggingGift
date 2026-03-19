const CONFIG = {
  spinCost: 15,
  channelId: "@cheatdurov",
  channelUrl: "https://t.me/cheatdurov",
};

const tg = window.Telegram.WebApp;
const tgUser = tg.initDataUnsafe?.user || {};

let state = {
  spinning: false,
  freeUsed: false,
  spins: 0,
  wins: 0,
  starsSpent: 0,
  joinedAt: null,
  inventory: [],
};

// --- Helpers ---
const $ = (id) => document.getElementById(id);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const showToast = (msg, d = 2500) => {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  setTimeout(() => t.classList.remove("show"), d);
};

// --- Main logic ---
function init() {
  tg.ready();
  tg.expand();
  tg.enableClosingConfirmation();
  
  // Theme check
  tg.setHeaderColor(tg.colorScheme === 'dark' ? "#0e0e10" : "#ffffff");
  
  loadState();
  buildPrizesTable();
  renderProfile();
  renderInventory();
  updateSpinButton();
  
  handleStartParam();

  setTimeout(() => {
    $("loader").classList.add("hidden");
    $("app").style.opacity = "1";
  }, 600);
}

function saveState() {
  const k = `sg_data_${tgUser.id || 'anon'}`;
  localStorage.setItem(k, JSON.stringify(state));
}

function loadState() {
  const k = `sg_data_${tgUser.id || 'anon'}`;
  const s = localStorage.getItem(k);
  if (s) Object.assign(state, JSON.parse(s));
  else {
    state.joinedAt = new Date().toLocaleDateString();
    saveState();
  }
}

function buildPrizesTable() {
  const c = $("prizes-list");
  c.innerHTML = "";
  PRIZES.forEach(p => {
    const pct = ((p.weight / TOTAL_WEIGHT) * 100).toFixed(1);
    const d = document.createElement("div");
    d.className = "prize-row";
    d.innerHTML = `
      <div class="prize-emoji">${p.emoji}</div>
      <div class="prize-info">
        <div class="prize-name">${p.name}</div>
        <div class="prize-rarity">${p.rarity}</div>
      </div>
      <div class="prize-chance">${pct}%</div>
    `;
    c.appendChild(d);
  });
}

function renderProfile() {
  const n = tgUser.first_name || tgUser.username || "Игрок";
  $("profile-name").textContent = n;
  $("stat-spins").textContent = state.spins;
  $("stat-wins").textContent = state.wins;
  $("stat-stars").textContent = state.starsSpent + " ⭐";
  $("stat-joined").textContent = state.joinedAt || "—";
  
  const av = $("profile-avatar");
  if (tgUser.photo_url) {
    av.innerHTML = `<img src="${tgUser.photo_url}" style="width:100%;height:100%;border-radius:50%;object-fit:cover">`;
  } else {
    av.textContent = n[0] || "?";
  }
}

function updateSpinButton() {
  $("spin-cost-label").textContent = CONFIG.spinCost + " ⭐";
  $("free-spin-btn").style.display = state.freeUsed ? "none" : "block";
}

async function handleSpin() {
  if (state.spinning) return;
  tg.sendData(JSON.stringify({ action: "request_invoice" }));
  showToast("Запрос счета...");
}

async function handleFreeSpin() {
  if (state.spinning || state.freeUsed) return;
  tg.sendData(JSON.stringify({ action: "check_subscription" }));
  showToast("Проверка подписки...");
}

async function doSpin(winner, tag, stars = 0, cid = "") {
  state.spinning = true;
  $("spin-btn").disabled = true;
  $("free-spin-btn").disabled = true;

  await animateSpin(winner);

  state.spins++;
  state.starsSpent += stars;
  const isNothing = winner.key === "nothing";
  if (!isNothing) {
    state.wins++;
    state.inventory.unshift({
      ...winner,
      date: new Date().toLocaleDateString(),
      tag: tag || null,
    });
  }

  saveState();
  renderProfile();
  renderInventory();
  showResult(winner, tag);

  tg.sendData(JSON.stringify({
    action: "spin_result",
    prize_key: winner.key,
    is_free: tag === "бесплатный",
    stars,
    charge_id: cid,
  }));

  tg.HapticFeedback.notificationOccurred(isNothing ? "error" : "success");

  state.spinning = false;
  $("spin-btn").disabled = false;
  updateSpinButton();
}

async function animateSpin(w) {
  const row = $("slots-row");
  const slots = Array.from(row.children);
  const frames = [100, 100, 120, 150, 200, 280, 400, 600, 800];
  
  $("spin-progress").classList.add("visible");
  $("result-card").classList.remove("visible");

  for (let i = 0; i < frames.length; i++) {
    const last = i === frames.length - 1;
    const progress = Math.round(((i + 1) / frames.length) * 100);
    $("spin-progress-fill").style.width = progress + "%";
    
    slots.forEach((s, idx) => {
      s.textContent = (idx === 2 && last) ? w.emoji : NICE_EMOJIS[Math.floor(Math.random() * NICE_EMOJIS.length)];
      s.classList.add("spinning");
      setTimeout(() => s.classList.remove("spinning"), 100);
    });
    
    if (last) slots[2].classList.add("locked");
    await sleep(frames[i]);
  }
  $("spin-progress").classList.remove("visible");
}

function showResult(w, t) {
  const c = $("result-card");
  if (w.key === "nothing") {
    c.innerHTML = `<span class="result-nothing">💀</span><div class="result-nothing-text">Неудача</div><div class="sub">Попробуй еще раз!</div>`;
  } else {
    c.innerHTML = `
      <span class="result-prize-emoji">${w.emoji}</span>
      <div class="result-title">${w.name}</div>
      <div class="result-rarity"><span class="rarity-dot ${w.cls}"></span>${w.rarity}</div>
      <div class="result-bar ${w.cls}"></div>
      <div class="result-delivery"><strong>Выигрыш!</strong> Подарок придет в Telegram в течение 5-15 минут.</div>
    `;
  }
  c.classList.add("visible");
  c.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function handleStartParam() {
  const p = tg.initDataUnsafe?.start_param || "";
  if (p.startsWith("spin_")) {
    const parts = p.split("_");
    const k = parts[1];
    const w = PRIZES.find(x => x.key === k) || PRIZES[PRIZES.length-1];
    setTimeout(() => doSpin(w, null, parseInt(parts[3]||0), parts[2]), 800);
  } else if (p.startsWith("free_")) {
    const k = p.split("_")[1];
    const w = PRIZES.find(x => x.key === k) || PRIZES[PRIZES.length-1];
    state.freeUsed = true;
    saveState();
    setTimeout(() => doSpin(w, "бесплатный"), 800);
  }
}

function showPage(id, el) {
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  $("page-" + id).classList.add("active");
  el.classList.add("active");
  tg.HapticFeedback.impactOccurred("light");
}

function renderInventory() {
  const c = $("inventory-list");
  if (!state.inventory.length) {
    c.innerHTML = `<div class="empty-state"><span class="icon">🎒</span><span class="title">Пусто</span><span class="sub">Пока у тебя нет подарков.</span></div>`;
    return;
  }
  c.innerHTML = "";
  state.inventory.slice(0, 30).forEach(i => {
    const d = document.createElement("div");
    d.className = "inv-card";
    d.innerHTML = `
      <div class="inv-emoji">${i.emoji}</div>
      <div class="inv-info">
        <div class="inv-name">${i.name}</div>
        <div class="inv-meta">${i.date} ${i.tag ? `- ${i.tag}` : ''}</div>
      </div>
      <span class="inv-badge ${i.cls}">${i.rarity}</span>
    `;
    c.appendChild(d);
  });
}

init();
