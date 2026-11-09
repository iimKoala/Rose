function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function cardHtml(account) {
  const tier = (account.tier || "").trim().toUpperCase();
  const division = (account.division || "").trim();
  const isUnranked = !tier || tier === "UNRANKED";
  const lp = account.lp || 0;
  const tierDisplay = isUnranked ? "UNRANKED" : tier;
  const divisionDisplay = isUnranked ? "" : division;
  const barWidth = ["MASTER", "GRANDMASTER", "CHALLENGER"].includes(tier)
    ? "100%"
    : Math.min(lp, 100) + "%";

  let nameSection;
  if (account.riotId) {
    nameSection = escapeHtml(account.riotId);
  } else {
    nameSection =
      escapeHtml(account.username) +
      '<br><span class="card-subtext">Sign in once to fill in Riot ID and rank</span>';
  }

  let emblemHtml = "";
  if (!isUnranked) {
    emblemHtml =
      '<img class="card-emblem" src="emblems/' +
      escapeHtml(tier.toLowerCase()) +
      '.png" alt="">';
  }

  let divisionHtml = "";
  if (divisionDisplay) {
    divisionHtml =
      '<span class="card-division">' + escapeHtml(divisionDisplay) + "</span>";
  }

  let lpHtml = "";
  if (!isUnranked) {
    lpHtml =
      '<div class="card-lp">' +
      escapeHtml(String(lp)) +
      " LP</div>" +
      '<div class="card-lp-bar"><div class="card-lp-fill" style="width:' +
      barWidth +
      '"></div></div>';
  }

  let lastSeasonHtml = "";
  if (account.lastSeason) {
    lastSeasonHtml =
      '<div class="card-meta">Last season: ' +
      escapeHtml(account.lastSeason) +
      "</div>";
  }

  let noteHtml = "";
  if (account.note) {
    noteHtml =
      '<div class="card-note">' + escapeHtml(account.note) + "</div>";
  }

  let regionBadge = "";
  if (account.region) {
    regionBadge =
      '<span class="card-badge">' + escapeHtml(account.region) + "</span>";
  }

  let levelBadge = "";
  if (account.level) {
    levelBadge =
      '<span class="card-badge">Lv ' + escapeHtml(String(account.level)) + "</span>";
  }

  let activeBadge = "";
  if (account.isActive) {
    activeBadge = '<span class="card-badge badge-active">ACTIVE</span>';
  }

  return (
    '<div class="card" data-id="' +
    escapeHtml(String(account.id)) +
    '">' +
    '<div class="card-header">' +
    nameSection +
    "</div>" +
    '<div class="card-badges">' +
    regionBadge +
    levelBadge +
    activeBadge +
    "</div>" +
    emblemHtml +
    '<div class="card-rank">' +
    escapeHtml(tierDisplay) +
    " " +
    divisionHtml +
    "</div>" +
    lpHtml +
    lastSeasonHtml +
    noteHtml +
    '<button class="card-login login-btn">LOG IN</button>' +
    "</div>"
  );
}

const TIERS = ["CHALLENGER","GRANDMASTER","MASTER","DIAMOND","EMERALD","PLATINUM","GOLD","SILVER","BRONZE","IRON"];
const DIVISIONS = ["I","II","III","IV"];
const TIER_COLORS = {
  Iron: "#6b6461", Bronze: "#8c513a", Silver: "#8a9aa6", Gold: "#c8aa6e",
  Platinum: "#4e9996", Emerald: "#2dbb7f", Diamond: "#576bce",
  Master: "#9d48e0", Grandmaster: "#cd4545", Challenger: "#f4c874", Unranked: "#5b5a56"
};

var cardEls = new Map();
var allAccounts = [];
var loginAccount, spinTween, pulseTween;

function applyFilters(animate) {
  var search = (document.getElementById("search").value || "").toLowerCase();
  var region = document.getElementById("region").value;
  var sort = document.getElementById("sort").value;

  var filtered = allAccounts.filter(function(acc) {
    if (region && acc.region !== region) return false;
    if (search) {
      var riotId = (acc.riotId || "").toLowerCase();
      var username = (acc.username || "").toLowerCase();
      var note = (acc.note || "").toLowerCase();
      if (riotId.indexOf(search) === -1 && username.indexOf(search) === -1 && note.indexOf(search) === -1) {
        return false;
      }
    }
    return true;
  });

  filtered.sort(function(a, b) {
    if (sort === "rank") return rankScore(b) - rankScore(a);
    if (sort === "name") return ((a.riotId || a.username) || "").localeCompare((b.riotId || b.username) || "");
    if (sort === "level") return (b.level || 0) - (a.level || 0);
    return rankScore(b) - rankScore(a);
  });

  var grid = document.getElementById("grid");

  if (animate) {
    var state = Flip.getState(".card");
  }

  allAccounts.forEach(function(acc) {
    var cardEl = cardEls.get(acc.id);
    if (cardEl) cardEl.style.display = "none";
  });
  filtered.forEach(function(acc) {
    var cardEl = cardEls.get(acc.id);
    if (cardEl) { cardEl.style.display = ""; grid.appendChild(cardEl); }
  });

  if (animate) {
    Flip.from(state, { duration: 0.35, ease: "power2.out", absolute: true, onEnter: function(els) { return gsap.fromTo(els, { opacity: 0, scale: 0.9 }, { opacity: 1, scale: 1, duration: 0.25 }); }, onLeave: function(els) { return gsap.to(els, { opacity: 0, scale: 0.9, duration: 0.2 }); } });
  }

  document.getElementById("account-count").textContent = filtered.length + " of " + allAccounts.length + " accounts";
}

function rankScore(a) {
  const tierIdx = TIERS.indexOf((a.tier || "").trim().toUpperCase());
  if (tierIdx === -1) return -1;
  const divIdx = Math.max(DIVISIONS.indexOf((a.division || "").trim()), 0);
  return (TIERS.length - tierIdx) * 100000 + (DIVISIONS.length - divIdx) * 10000 + (a.lp || 0);
}

function render(accounts) {
  allAccounts = [...accounts];
  var grid = document.getElementById("grid");
  grid.innerHTML = "";
  cardEls.clear();
  var sorted = [...accounts].sort((a, b) => rankScore(b) - rankScore(a));
  for (var i = 0; i < sorted.length; i++) {
    var container = document.createElement("div");
    container.innerHTML = cardHtml(sorted[i]);
    var cardEl = container.firstElementChild;
    cardEls.set(sorted[i].id, cardEl);
    grid.appendChild(cardEl);
  }
  var rankList = document.getElementById("rank-list");
  rankList.innerHTML = "";
  var counts = {};
  for (var j = 0; j < sorted.length; j++) {
    var t = (sorted[j].tier || "").trim().toUpperCase();
    if (!t || t === "UNRANKED") t = "UNRANKED";
    counts[t] = (counts[t] || 0) + 1;
  }
  for (var k = 0; k < TIERS.length; k++) {
    var tierName = TIERS[k];
    var display = tierName.charAt(0) + tierName.slice(1).toLowerCase();
    var count = counts[tierName] || 0;
    var color = TIER_COLORS[display] || TIER_COLORS.Unranked;
    var li = document.createElement("li");
    li.className = "rank-distribution-item";
    li.innerHTML = '<span class="tier-diamond" style="background:' + color + '"></span><span class="tier-name"></span><span class="tier-count"></span>';
    li.querySelector(".tier-name").textContent = display;
    li.querySelector(".tier-count").textContent = count;
    rankList.appendChild(li);
  }
  var unranked = counts["UNRANKED"] || 0;
  var li2 = document.createElement("li");
  li2.className = "rank-distribution-item";
  li2.innerHTML = '<span class="tier-diamond" style="background:' + TIER_COLORS.Unranked + '"></span><span class="tier-name"></span><span class="tier-count"></span>';
  li2.querySelector(".tier-name").textContent = "Unranked";
  li2.querySelector(".tier-count").textContent = unranked;
  rankList.appendChild(li2);
  document.getElementById("account-count").textContent = accounts.length + " accounts";
  applyFilters(false);
  var regions = {};
  for (var m = 0; m < accounts.length; m++) {
    if (accounts[m].region) regions[accounts[m].region] = true;
  }
  var regionEl = document.getElementById("region");
  regionEl.innerHTML = "<option value=\"\">All regions</option>";
  var sortedRegions = Object.keys(regions).sort();
  for (var n = 0; n < sortedRegions.length; n++) {
    var opt = document.createElement("option");
    opt.value = sortedRegions[n];
    opt.textContent = sortedRegions[n];
    regionEl.appendChild(opt);
  }
}

document.addEventListener("DOMContentLoaded", function() {
  gsap.registerPlugin(Flip);
  render(window.FAKE_ACCOUNTS || []);
  document.getElementById("search").addEventListener("input", function() { applyFilters(true); });
  document.getElementById("region").addEventListener("change", function() { applyFilters(true); });
  document.getElementById("sort").addEventListener("change", function() { applyFilters(true); });
  document.getElementById("grid").addEventListener("click", function(e) {
    var card = e.target.closest(".card");
    if (!card) return;
    var loginBtn = e.target.closest(".login-btn");
    if (loginBtn) {
      e.stopPropagation();
      var accId = parseInt(card.getAttribute("data-id"), 10);
      var acc = null;
      for (var i = 0; i < allAccounts.length; i++) {
        if (allAccounts[i].id === accId) { acc = allAccounts[i]; break; }
      }
      if (!acc) return;
      showLogin(acc);
      var steps = [
        "Closing League...",
        "Starting the Riot Client",
        "Signing out of the Riot Client",
        "Filling in the sign-in",
        "Waiting for the sign-in (finish any two-factor prompt in the Riot Client)...",
        "Starting League"
      ];
      for (var s = 0; s < steps.length; s++) {
        (function(idx) {
          setTimeout(function() { setStep(steps[idx]); }, (idx + 1) * 1500);
        })(s);
      }
      setTimeout(function() { finishLogin(true, "Signed in. League is starting."); }, steps.length * 1500 + 500);
      return;
    }
    var cards = document.querySelectorAll(".card");
    for (var i = 0; i < cards.length; i++) cards[i].classList.remove("selected");
    card.classList.add("selected");
  });
  document.getElementById("login-close").addEventListener("click", function() {
    hideLogin();
  });
});

var LOGIN_STEPS = [
  "Closing League",
  "Starting the Riot Client",
  "Signing out of the Riot Client",
  "Filling in the sign-in",
  "Waiting for the sign-in",
  "Starting League"
];

window.showLogin = function(account) {
  loginAccount = account;
  var name = account.riotId || account.username || "";
  document.getElementById("login-name").textContent = name;
  document.getElementById("login-title").textContent = "LOGGING IN";
  document.getElementById("login-message").textContent = "";
  document.getElementById("login-message").style.color = "";
  document.getElementById("login-close").classList.remove("visible");
  document.getElementById("login-close").style.display = "";
  document.getElementById("login-close").style.opacity = "";
  var stepEls = document.querySelectorAll(".login-step");
  for (var i = 0; i < stepEls.length; i++) {
    stepEls[i].classList.remove("done", "current");
  }
  document.getElementById("login-progress").style.width = "0%";
  var diamond = document.getElementById("login-diamond");
  var emblem = document.getElementById("login-emblem");
  emblem.style.display = "none";
  diamond.style.display = "";
  gsap.killTweensOf(diamond);
  if (spinTween) spinTween.kill();
  if (pulseTween) pulseTween.kill();
  gsap.set(diamond, { rotation: 0, scale: 1 });
  spinTween = gsap.to(diamond, { rotation: 360, duration: 4, ease: "none", repeat: -1 });
  pulseTween = gsap.to(diamond, { scale: 1.08, yoyo: true, repeat: -1, duration: 1.2, ease: "sine.inOut" });
  var overlay = document.getElementById("login-screen");
  overlay.style.display = "flex";
  gsap.fromTo(overlay, { opacity: 0 }, { opacity: 1, duration: 0.3 });
};

window.setStep = function(message) {
  var stepIndex = -1;
  for (var i = 0; i < LOGIN_STEPS.length; i++) {
    if (message.startsWith(LOGIN_STEPS[i])) { stepIndex = i; break; }
  }
  if (stepIndex < 0) return;
  var stepEls = document.querySelectorAll(".login-step");
  for (var i = 0; i < stepEls.length; i++) {
    stepEls[i].classList.remove("done", "current");
    if (i < stepIndex) stepEls[i].classList.add("done");
    else if (i === stepIndex) stepEls[i].classList.add("current");
  }
  var total = LOGIN_STEPS.length;
  var pct = Math.round(((stepIndex + 1) / total) * 100);
  gsap.to("#login-progress", { width: pct + "%", duration: 0.4 });
  var currentEl = stepEls[stepIndex];
  if (currentEl) {
    gsap.fromTo(currentEl, { x: -6, opacity: 0.5 }, { x: 0, opacity: 1, duration: 0.3, ease: "power2.out" });
    currentEl.style.color = "var(--gold)";
  }
};

window.finishLogin = function(ok, message) {
  if (spinTween) spinTween.kill();
  if (pulseTween) pulseTween.kill();
  var diamond = document.getElementById("login-diamond");
  var emblem = document.getElementById("login-emblem");
  if (ok) {
    var tier = (loginAccount.tier || "").trim().toUpperCase();
    if (tier && tier !== "UNRANKED") {
      gsap.set(diamond, { rotation: 0, scale: 1 });
      diamond.style.display = "none";
      emblem.src = "emblems/" + tier.toLowerCase() + ".png";
      emblem.style.display = "block";
      gsap.fromTo(emblem, { scale: 0.6 }, { scale: 1, duration: 0.5, ease: "back.out(1.7)" });
    }
    document.getElementById("login-title").textContent = "YOU'RE IN!";
    var stepEls = document.querySelectorAll(".login-step");
    for (var i = 0; i < stepEls.length; i++) stepEls[i].classList.add("done");
    gsap.to("#login-progress", { width: "100%", duration: 0.4 });
  } else {
    gsap.set(diamond, { rotation: 0, scale: 1 });
    emblem.style.display = "none";
    document.getElementById("login-title").textContent = "COULDN'T SIGN IN";
  }
  document.getElementById("login-message").textContent = message;
  if (!ok) document.getElementById("login-message").style.color = "var(--danger)";
  var closeBtn = document.getElementById("login-close");
  closeBtn.style.display = "inline-block";
  gsap.to(closeBtn, { opacity: 1, duration: 0.3 });
};

function hideLogin() {
  var overlay = document.getElementById("login-screen");
  gsap.to(overlay, { opacity: 0, duration: 0.3, onComplete: function() {
    overlay.style.display = "none";
    var closeBtn = document.getElementById("login-close");
    closeBtn.style.display = "";
    closeBtn.style.opacity = "";
  }});
}
