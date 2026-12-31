const state = {
  view: window.WEEBARR_PAGE || "seasonal",
  season: window.WEEBARR_DEFAULT_SEASON || "SPRING",
  year: window.WEEBARR_DEFAULT_YEAR || new Date().getFullYear(),
  seasonStatus: "loading",
  items: [],
  selectedId: null,
  query: "",
  filter: window.WEEBARR_INITIAL_FILTER || "all",
  audioFilter: "all",
  sort: "popularity",
  page: 1,
  pageSize: 12,
  theme: "dark",
  weebarr: window.WEEBARR_WEEBARR || {},
  requestSettings: window.WEEBARR_REQUEST_SETTINGS || {},
  filterOpen: false,
  openDropdown: null,
  hideRequested: false,
  statFilter: "all",
  spotlightDismissed: false,
  requestModalItemId: null,
  matchModalItemId: null,
  matchModalBackend: null,
  matchBusy: false,
};

const els = {
  season: document.querySelector("#seasonSelect"),
  filterSeason: document.querySelector("#filterSeasonSelect"),
  year: document.querySelector("#yearInput"),
  prevSeason: document.querySelector("#prevSeasonBtn"),
  nextSeason: document.querySelector("#nextSeasonBtn"),
  refresh: document.querySelector("#refreshBtn"),
  refreshLabel: document.querySelector("#refreshLabel"),
  scan: document.querySelector("#scanBtn"),
  filterButton: document.querySelector("#filterBtn"),
  filterMenu: document.querySelector("#filterMenu"),
  search: document.querySelector("#searchInput"),
  filter: document.querySelector("#statusFilter"),
  sort: document.querySelector("#sortSelect"),
  hideRequested: document.querySelector("#hideRequestedToggle"),
  sections: document.querySelector("#animeSections"),
  spotlight: document.querySelector("#spotlight"),
  toast: document.querySelector("#toast"),
  requestModal: document.querySelector("#requestModal"),
  requestModalForm: document.querySelector("#requestModalForm"),
  requestModalCopy: document.querySelector("#requestModalCopy"),
  requestModalSeasonGroup: document.querySelector("#requestModalSeasonGroup"),
  requestModalSeasons: document.querySelector("#requestModalSeasons"),
  requestModalSeasonFallback: document.querySelector("#requestModalSeasonFallback"),
  requestModalMonitorMode: document.querySelector("#requestModalMonitorMode"),
  requestModalSearchOnAdd: document.querySelector("#requestModalSearchOnAdd"),
  requestModalSeasonFolder: document.querySelector("#requestModalSeasonFolder"),
  requestModalSubmit: document.querySelector("#requestModalSubmit"),
  matchModal: document.querySelector("#matchModal"),
  matchModalTitle: document.querySelector("#matchModalTitle"),
  matchModalCopy: document.querySelector("#matchModalCopy"),
  matchSearchForm: document.querySelector("#matchSearchForm"),
  matchSearchInput: document.querySelector("#matchSearchInput"),
  matchSearchSubmit: document.querySelector("#matchSearchSubmit"),
  matchStatus: document.querySelector("#matchStatus"),
  matchResults: document.querySelector("#matchResults"),
  matchReset: document.querySelector("#matchReset"),
  themeButtons: document.querySelectorAll("[data-theme-choice]"),
  stats: {
    total: document.querySelector("#statTotal"),
    requestable: document.querySelector("#statRequestable"),
    requested: document.querySelector("#statRequested"),
    airingSoon: document.querySelector("#statAiringSoon"),
  },
  statCards: [...document.querySelectorAll("[data-stat-filter]")],
  libraryViewButtons: [...document.querySelectorAll("[data-library-view-choice]")],
};

const libraryViewKey = "weebarr-library-view";
const compactDetailsMedia = window.matchMedia("(max-width: 900px)");
const forceCompactPreview = new URLSearchParams(window.location.search).get("compactPreview") === "1";
const customSelectRoots = [...document.querySelectorAll("[data-ui-select]")];
const customSelects = new Map();
const seasonOrder = ["WINTER", "SPRING", "SUMMER", "FALL"];
els.filter.value = state.filter;
els.sort.value = state.sort;

function toast(message) {
  els.toast.textContent = message;
  els.toast.classList.add("show");
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => els.toast.classList.remove("show"), 3600);
}

function activeRequestBackend() {
  return state.requestSettings?.requestBackend || "seerr";
}

function activeRequestBackendName() {
  return activeRequestBackend() === "sonarr" ? "Sonarr Direct" : "Seerr";
}

function requestMatchLabel() {
  return activeRequestBackend() === "sonarr" ? "Sonarr Match" : "Seerr Match";
}

function configureRequestBackendLabel() {
  return activeRequestBackend() === "sonarr"
    ? "Configure Sonarr Direct"
    : "Configure Seerr";
}

function requestState(item) {
  return item?.request || item?.seerr || {};
}

function handledRequestStates() {
  return activeRequestBackend() === "sonarr"
    ? new Set(["in_library", "partial", "available"])
    : new Set(["partial", "requested", "available"]);
}

async function readError(response) {
  const text = await response.text();
  try {
    const payload = JSON.parse(text);
    if (Array.isArray(payload.detail)) {
      return payload.detail.map((entry) => entry.msg || String(entry)).join(" ");
    }
    return payload.detail || text;
  } catch {
    return text;
  }
}

function isElegance() {
  return document.body.dataset.themePalette === "elegance";
}

function readLibraryView() {
  try {
    return localStorage.getItem(libraryViewKey) === "posters" ? "posters" : "list";
  } catch {
    return "list";
  }
}

function setLibraryView(view) {
  document.body.dataset.libraryView = view;
  els.libraryViewButtons.forEach((button) => {
    button.setAttribute("aria-pressed", String(button.dataset.libraryViewChoice === view));
  });
}

function isCompactDetails() {
  return forceCompactPreview || compactDetailsMedia.matches;
}

function formatNumber(value) {
  if (value === null || value === undefined) return "--";
  return new Intl.NumberFormat().format(value);
}

function formatDate(value) {
  if (!value) return "Unknown";
  // A date without a time is a calendar day, not midnight UTC.
  const day = /^(\d{4})-(\d{2})-(\d{2})$/.exec(value);
  const date = day
    ? new Date(Number(day[1]), Number(day[2]) - 1, Number(day[3]))
    : new Date(value);
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(date);
}

function formatAiring(nextAiring) {
  if (!nextAiring) return "No airing date";
  const date = new Date(nextAiring.airingAt);
  const when = new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
  return `Ep ${nextAiring.episode} • ${when}`;
}

function formatBucketDate(value) {
  return new Intl.DateTimeFormat(undefined, {
    weekday: "long",
    month: "long",
    day: "numeric",
  }).format(new Date(value));
}

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function syncCustomSelect(configOrId) {
  const config =
    typeof configOrId === "string" ? customSelects.get(configOrId) : configOrId;
  if (!config) return;
  const { root, select, trigger, value, menu } = config;
  const selectedOption = select.options[select.selectedIndex];
  value.textContent = selectedOption ? selectedOption.textContent : "";
  root.dataset.value = select.value;
  menu.innerHTML = [...select.options]
    .map((option) => {
      const selected = option.value === select.value;
      return `
        <button
          class="ui-select-option ${selected ? "selected" : ""}"
          type="button"
          role="option"
          aria-selected="${String(selected)}"
          data-select-option="${select.id}"
          data-value="${escapeHtml(option.value)}"
        >
          <span>${escapeHtml(option.textContent)}</span>
          ${selected ? "<i aria-hidden=\"true\">●</i>" : ""}
        </button>
      `;
    })
    .join("");
  trigger.setAttribute("data-value", select.value);
}

function syncCustomSelects(selectIds) {
  if (Array.isArray(selectIds) && selectIds.length) {
    selectIds.forEach((selectId) => syncCustomSelect(selectId));
    return;
  }
  customSelects.forEach((config) => syncCustomSelect(config));
}

function setCustomSelectOpen(selectId = null) {
  state.openDropdown = selectId;
  customSelects.forEach((config, key) => {
    const open = key === selectId;
    config.root.classList.toggle("open", open);
    config.menu.hidden = !open;
    config.trigger.setAttribute("aria-expanded", String(open));
  });
}

function initializeCustomSelects() {
  customSelectRoots.forEach((root) => {
    const select = root.querySelector("select");
    const trigger = root.querySelector(".ui-select-trigger");
    const value = root.querySelector(".ui-select-value");
    const menu = root.querySelector(".ui-select-menu");
    if (!select || !trigger || !value || !menu) return;
    select.setAttribute("aria-hidden", "true");
    select.tabIndex = -1;
    const config = { root, select, trigger, value, menu };
    customSelects.set(select.id, config);
    syncCustomSelect(config);
    trigger.addEventListener("click", (event) => {
      event.stopPropagation();
      const nextOpen = state.openDropdown === select.id ? null : select.id;
      setFilterOpen(false);
      setCustomSelectOpen(nextOpen);
    });
    menu.addEventListener("click", (event) => {
      const option = event.target.closest("[data-select-option]");
      if (!option) return;
      const nextValue = option.dataset.value;
      if (select.value !== nextValue) {
        select.value = nextValue;
        select.dispatchEvent(new Event("change", { bubbles: true }));
      }
      syncCustomSelect(config);
      setCustomSelectOpen(null);
    });
    select.addEventListener("change", () => syncCustomSelect(config));
  });
}

function plainDescription(value, limit = 340) {
  const text = String(value || "No description from AniList.")
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  return escapeHtml(text.length > limit ? `${text.slice(0, limit - 1)}…` : text);
}

function titleCaseSeason(season) {
  return `${season[0]}${season.slice(1).toLowerCase()}`;
}

function resetPage() {
  state.page = 1;
}

function countLabel(count) {
  return `${count} ${count === 1 ? "title" : "titles"}`;
}

function scoreBucket(item) {
  const score = Number(item.averageScore || 0);
  if (!Number.isFinite(score) || score <= 0) return "Unrated";
  const stars = Math.max(1, Math.min(5, Math.ceil(score / 20)));
  return `${stars} Star${stars === 1 ? "" : "s"}`;
}

function airingBucket(item) {
  if (!item.nextAiring?.airingAt) return "No Airing Date";
  return formatBucketDate(item.nextAiring.airingAt);
}

function bucketLabel(item) {
  if (state.sort === "score") return scoreBucket(item);
  if (state.sort === "airing") return airingBucket(item);
  return item.bucket || "Seasonal";
}

function bucketMeta(bucketItems) {
  if (state.sort === "score") {
    return `${countLabel(bucketItems.length)} • grouped by rating`;
  }
  if (state.sort === "airing") {
    return `${countLabel(bucketItems.length)} • grouped by next airing`;
  }
  return `${countLabel(bucketItems.length)} • sorted by popularity`;
}

function totalPagesForCount(visibleCount) {
  return Math.max(1, Math.ceil(visibleCount / state.pageSize));
}

function sanitizePage(value, visibleCount = state.items.length) {
  const parsed = Number.parseInt(String(value), 10);
  if (!Number.isFinite(parsed) || parsed < 1) {
    return 1;
  }
  return Math.min(parsed, totalPagesForCount(visibleCount));
}

function seasonSummary(item) {
  return [item.installmentLabel, item.seasonLabel].filter(Boolean).join(" • ");
}

function ratingTooltip(item) {
  return item.averageScore
    ? `Average rating: ${(item.averageScore / 10).toFixed(2)} out of 10`
    : "Average rating is not available yet.";
}

function popularityTooltip(item) {
  return item.popularity
    ? `AniList popularity: ${formatNumber(item.popularity)} users`
    : "AniList popularity is not available yet.";
}

function totalEpisodesValue(item) {
  const episodes = Number(item?.episodes);
  if (!Number.isFinite(episodes) || episodes <= 0) return null;
  return episodes;
}

function totalEpisodesTooltip(item) {
  const episodes = totalEpisodesValue(item);
  return episodes
    ? `AniList total episodes: ${formatNumber(episodes)}`
    : "AniList total episode count is not available yet.";
}

function displayPosterUrl(item) {
  return safeUrlAttribute(item?.cover || item?.anilistCover);
}

function displayBannerUrl(item) {
  const url = safeExternalUrl(
    item?.banner || item?.anilistBanner || item?.cover || item?.anilistCover,
  );
  // The address sits inside a quoted CSS url() value.
  return escapeHtml(url.replace(/['()\\]/g, (character) => `%${character.charCodeAt(0).toString(16)}`));
}

function statsRowTemplate(item, extraClass = "") {
  const rating = item.averageScore ? (item.averageScore / 10).toFixed(2) : "--";
  const episodes = totalEpisodesValue(item);
  const classes = ["score-row", extraClass].filter(Boolean).join(" ");
  return `
    <div class="${classes}">
      <span class="media-stat media-stat-rating" title="${escapeHtml(ratingTooltip(item))}">
        <span class="media-stat-icon" aria-hidden="true">★</span>
        <span class="media-stat-value">${rating}</span>
      </span>
      <span class="media-stat media-stat-popularity" title="${escapeHtml(popularityTooltip(item))}">
        <span class="media-stat-icon media-stat-icon-popularity" aria-hidden="true"></span>
        <span class="media-stat-value">${formatNumber(item.popularity)}</span>
      </span>
      <span class="media-stat media-stat-episodes" title="${escapeHtml(totalEpisodesTooltip(item))}">
        <span class="media-stat-icon media-stat-icon-episodes" aria-hidden="true"></span>
        <span class="media-stat-value">${episodes ? formatNumber(episodes) : "TBD"}</span>
        <span class="media-stat-suffix">Episode${episodes === 1 ? "" : "s"}</span>
      </span>
    </div>
  `;
}

function rankTooltip(item) {
  return item.rank
    ? `Season popularity rank: #${item.rank}`
    : "Season popularity rank is not available yet.";
}

function availabilityTooltip(item) {
  return `Availability status: ${statusLabel(item)}`;
}

function cardMeta(item) {
  const seasonInfo = seasonSummary(item);
  if (seasonInfo) return seasonInfo;
  return item.format || "TV";
}

function applyTheme(
  choice = window.WeebarrTheme?.readThemeChoice?.() || "dark",
) {
  state.theme = choice;
  if (window.WeebarrTheme) {
    window.WeebarrTheme.setThemeContext(state.weebarr?.theme || {});
    window.WeebarrTheme.applyThemeChoice(choice);
  }
}

function updateSeasonControls() {
  els.season.value = state.season;
  els.year.value = state.year;
  [...els.filterSeason.options].forEach((option) => {
    option.textContent = `${titleCaseSeason(option.value)} ${state.year}`;
    option.selected = option.value === state.season;
  });
  syncCustomSelects(["seasonSelect", "filterSeasonSelect"]);
}

function shiftSeason(delta) {
  const index = seasonOrder.indexOf(state.season);
  let nextIndex = index + delta;
  let year = Number(state.year);
  if (nextIndex < 0) {
    nextIndex = seasonOrder.length - 1;
    year -= 1;
  } else if (nextIndex >= seasonOrder.length) {
    nextIndex = 0;
    year += 1;
  }
  state.season = seasonOrder[nextIndex];
  state.year = year;
  state.selectedId = null;
  resetPage();
  updateSeasonControls();
  loadSeason();
}

function audioState(item) {
  return item.audio || {
    state: "unknown",
    label: "EN Sub",
    englishDub: null,
    sourceLanguage: null,
    confidence: "missing",
  };
}

function audioTooltip(item) {
  const audio = audioState(item);
  if (audio.state === "en_dubbed") {
    return "English dub detected from MAL voice actor data.";
  }
  if (audio.englishDub === false) {
    return "No English voice actors were found in MAL character data.";
  }
  return "Dub status could not be confirmed. Showing source-language fallback.";
}

function audioFilterMatches(item) {
  const audio = audioState(item);
  if (state.audioFilter === "all") return true;
  if (state.audioFilter === "en_dubbed") return audio.englishDub === true;
  if (state.audioFilter === "source_only") {
    return audio.englishDub === false || ["ja_only", "ch_only"].includes(audio.state);
  }
  if (state.audioFilter === "unknown") return audio.englishDub === null;
  return audio.sourceLanguage === state.audioFilter;
}

function hasWeebarrRequest(item) {
  return Boolean(item.weebarrRequest?.requestedAt);
}

function isHiddenByRequestedToggle(item) {
  return handledRequestStates().has(requestState(item).state);
}

function isAiringSoon(item) {
  if (!item.nextAiring?.airingAt) return false;
  const now = Date.now();
  const soonCutoff = now + 7 * 24 * 60 * 60 * 1000;
  const airingAt = new Date(item.nextAiring.airingAt).getTime();
  return airingAt >= now && airingAt <= soonCutoff;
}

function statFilterMatches(item) {
  if (state.view !== "seasonal" || state.statFilter === "all") return true;
  if (state.statFilter === "needs_action") {
    return Boolean(requestState(item).requestable);
  }
  if (state.statFilter === "tracked") {
    return handledRequestStates().has(requestState(item).state);
  }
  if (state.statFilter === "airing_soon") {
    return isAiringSoon(item);
  }
  return true;
}

function visibleItems() {
  const query = state.query.trim().toLowerCase();
  let items = [...state.items];
  if (state.view === "requests") {
    items = items.filter(hasWeebarrRequest);
  }
  if (state.view === "seasonal" && state.hideRequested) {
    items = items.filter((item) => !isHiddenByRequestedToggle(item));
  }
  items = items.filter(statFilterMatches);
  if (query) {
    items = items.filter((item) => {
      const audio = audioState(item);
      const haystack = [
        item.title,
        item.romajiTitle,
        item.englishTitle,
        item.nativeTitle,
        audio.label,
        audio.sourceLanguage,
        ...(item.genres || []),
        ...(item.studios || []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });
  }
  if (state.filter !== "all") {
    items = items.filter((item) => {
      const seerr = requestState(item);
      if (state.filter === "needs_action") {
        return seerr.requestable;
      }
      if (state.filter === "requestable") {
        return seerr.state === "requestable";
      }
      return seerr.state === state.filter;
    });
  }
  items = items.filter(audioFilterMatches);
  if (state.sort === "score") {
    items.sort((a, b) => (b.averageScore || 0) - (a.averageScore || 0));
  } else if (state.sort === "airing") {
    items.sort((a, b) => {
      const left = a.nextAiring?.airingAt
        ? new Date(a.nextAiring.airingAt).getTime()
        : Number.MAX_SAFE_INTEGER;
      const right = b.nextAiring?.airingAt
        ? new Date(b.nextAiring.airingAt).getTime()
        : Number.MAX_SAFE_INTEGER;
      return left - right;
    });
  } else {
    items.sort((a, b) => a.rank - b.rank);
  }
  return items;
}

function syncStatCards() {
  els.statCards.forEach((card) => {
    const isSeasonal = state.view === "seasonal";
    const active = isSeasonal && card.dataset.statFilter === state.statFilter;
    card.classList.toggle("is-filter-active", active);
    card.setAttribute("aria-pressed", active ? "true" : "false");
    card.tabIndex = isSeasonal ? 0 : -1;
  });
}

function currentSelectedItem(items = state.items) {
  if (!state.selectedId) return null;
  return items.find((item) => String(item.id) === String(state.selectedId)) || null;
}

function syncSelectedItem(items) {
  if (!items.length) {
    state.selectedId = null;
    state.spotlightDismissed = false;
    return null;
  }
  const selected = currentSelectedItem(items);
  if (isCompactDetails()) {
    if (selected && items.some((item) => String(item.id) === String(selected.id))) {
      return selected;
    }
    state.selectedId = null;
    return null;
  }
  if (selected && items.some((item) => String(item.id) === String(selected.id))) {
    return selected;
  }
  // Elegance opens details only when a title is picked.
  if (state.spotlightDismissed || isElegance()) {
    state.selectedId = null;
    return null;
  }
  state.selectedId = String(items[0].id);
  return items[0];
}

function renderStats(stats) {
  const scopedItems =
    state.view === "requests" ? state.items.filter(hasWeebarrRequest) : state.items;
  const airingSoon = scopedItems.filter(isAiringSoon).length;
  const requestedCount = scopedItems.filter((item) =>
    handledRequestStates().has(requestState(item).state),
  ).length;
  const partialCount = scopedItems.filter(
    (item) => requestState(item).state === "partial",
  ).length;
  els.stats.total.textContent = formatNumber(
    state.view === "requests" ? scopedItems.length : stats.total,
  );
  els.stats.requestable.textContent = formatNumber(
    state.view === "requests" ? partialCount : stats.requestable,
  );
  els.stats.requested.textContent = formatNumber(
    state.view === "requests" ? requestedCount : stats.requested,
  );
  els.stats.airingSoon.textContent = formatNumber(airingSoon);
  syncStatCards();
}

function statusLabel(item) {
  const seerr = requestState(item);
  return seerr.label || "Unknown";
}

function matchSummary(item) {
  const request = requestState(item);
  if (request.manualMatchStale) return "Saved match unavailable";
  if (!request.title) return "None";
  const source = request.manualMatch ? "Manual match" : `Score ${request.matchScore || 0}`;
  const assigned = request.matchLabel ? ` · ${escapeHtml(request.matchLabel)}` : "";
  return `${escapeHtml(request.title)}${assigned} <span class="match-source">${source}</span>`;
}

function seasonName(seasonNumber) {
  return Number(seasonNumber) === 0 ? "Specials" : `Season ${seasonNumber}`;
}

function requestActionTemplate(item, inline = false) {
  const seerr = requestState(item);
  if (!seerr || seerr.state === "disabled") {
    return `<a class="${inline ? "request-btn" : "anilist-btn"}" href="/settings#connections" title="Open Weebarr connection settings">${configureRequestBackendLabel()}</a>`;
  }
  if (!seerr.requestable) {
    return "";
  }
  const isSonarr = activeRequestBackend() === "sonarr";
  const buttonText = isSonarr
    ? (["in_library", "partial"].includes(seerr.state)
      ? "Update in Sonarr"
      : "Request in Sonarr")
    : (seerr.state === "partial"
      ? "Request Missing"
      : (seerr.matchEpisode ? `Request ${seasonName(seerr.matchSeason)} in Seerr` : "Request in Seerr"));
  const buttonTitle = isSonarr
    ? "Choose the Sonarr Direct options for this title"
    : (seerr.matchEpisode
      ? `Seerr requests whole seasons, so this asks for all of ${seasonName(seerr.matchSeason)}`
      : "Send this title to Seerr");
  return `<button class="request-btn" type="button" data-request="${item.id}" title="${buttonTitle}">${buttonText}</button>`;
}

function safeExternalUrl(value) {
  try {
    const url = new URL(value);
    return ["http:", "https:"].includes(url.protocol) ? url.href : "";
  } catch {
    return "";
  }
}

function safeUrlAttribute(value) {
  return escapeHtml(safeExternalUrl(value));
}

function backendLinkTemplate(item) {
  const request = requestState(item);
  const href = safeExternalUrl(request.externalUrl);
  if (!href) return "";
  const name = request.backend === "sonarr" ? "Sonarr" : "Seerr";
  return `<a class="anilist-btn external-link backend-link" href="${escapeHtml(href)}" target="_blank" rel="noopener noreferrer" title="Open ${escapeHtml(request.title || item.title)} in ${name}">Open in ${name}</a>`;
}

function matchActionTemplate(item, details = false) {
  const request = requestState(item);
  if (request.state === "disabled" || !request.state) return "";
  if (!details && request.state !== "missing_mapping") return "";
  const label = ["missing_mapping", "unsupported"].includes(request.state) ? "Find match" : "Change match";
  return `<button class="anilist-btn match-btn" type="button" data-match="${item.id}" title="Search ${activeRequestBackendName()} for a matching series">${label}</button>`;
}

function actionButtonTemplate(item, inline = false) {
  const requestAction = requestActionTemplate(item, inline);
  const actions = [requestAction, backendLinkTemplate(item), matchActionTemplate(item)].filter(Boolean);
  if (!actions.length) {
    actions.push(externalLinkTemplate(item, "AniList", "anilist-btn external-link"));
  }
  return `<div class="card-actions">${actions.join("")}</div>`;
}

function externalLinkTemplate(item, label = "View on AniList", className = "anilist-btn external-link") {
  return `<a class="${className}" href="${safeUrlAttribute(item.siteUrl)}" target="_blank" rel="noreferrer" title="Open this anime on AniList">${label}</a>`;
}

function trailerTemplate(item, compact = false) {
  const trailer = item.trailer;
  if (!trailer || !trailer.embedUrl) return "";

  return `
    <section class="trailer-block ${compact ? "inline-trailer-block" : ""}">
      <div class="trailer-head">
        <div>
          <span class="trailer-kicker">Trailer</span>
          <h3>${escapeHtml(trailer.siteLabel || "Watch")}</h3>
        </div>
        ${
          trailer.watchUrl
            ? `<a class="anilist-btn external-link trailer-link" href="${safeUrlAttribute(trailer.watchUrl)}" target="_blank" rel="noreferrer" title="Open the trailer on ${escapeHtml(trailer.siteLabel || "the source site")}">Watch trailer</a>`
            : ""
        }
      </div>
      <div class="trailer-frame-shell">
        <iframe
          src="${safeUrlAttribute(trailer.embedUrl)}"
          title="${escapeHtml(`${item.title} trailer`)}"
          loading="lazy"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
          referrerpolicy="strict-origin-when-cross-origin"
          allowfullscreen
        ></iframe>
      </div>
    </section>
  `;
}

function voiceActorTemplate(actor) {
  return `
    <li class="cast-actor">
      ${actor.image ? `<img src="${safeUrlAttribute(actor.image)}" alt="${escapeHtml(actor.name)}" loading="lazy" />` : `<span class="cast-avatar-fallback">${escapeHtml((actor.name || "?").slice(0, 1))}</span>`}
      <div class="cast-actor-copy">
        <strong>${escapeHtml(actor.name)}</strong>
        <span class="cast-actor-language">${escapeHtml(actor.language || "Voice Actor")}</span>
        ${actor.nativeName ? `<span class="cast-actor-native">${escapeHtml(actor.nativeName)}</span>` : ""}
      </div>
      ${
        actor.siteUrl
          ? `<a class="cast-link external-link" href="${safeUrlAttribute(actor.siteUrl)}" target="_blank" rel="noreferrer" title="Open ${escapeHtml(actor.name)} on AniList">AniList</a>`
          : ""
      }
    </li>
  `;
}

function characterCardTemplate(character) {
  const voiceActors = Array.isArray(character.voiceActors) ? character.voiceActors : [];
  const voiceActorLabel = `${voiceActors.length} Voice Actor${voiceActors.length === 1 ? "" : "s"}`;
  return `
    <article class="cast-card">
      <div class="cast-character">
        <div class="cast-character-media">
          ${
            character.image
              ? `<img src="${safeUrlAttribute(character.image)}" alt="${escapeHtml(character.name)}" loading="lazy" />`
              : `<span class="cast-avatar-fallback">${escapeHtml((character.name || "?").slice(0, 1))}</span>`
          }
        </div>
        <div class="cast-character-copy">
          <div class="cast-character-head">
            <div>
              <h4>${escapeHtml(character.name)}</h4>
              ${character.nativeName ? `<p>${escapeHtml(character.nativeName)}</p>` : ""}
            </div>
            <span class="cast-role-pill">${escapeHtml(character.role || "Cast")}</span>
          </div>
          ${
            character.siteUrl
              ? `<a class="cast-link cast-character-link external-link" href="${safeUrlAttribute(character.siteUrl)}" target="_blank" rel="noreferrer" title="Open ${escapeHtml(character.name)} on AniList">Character Page</a>`
              : ""
          }
        </div>
      </div>
      ${
        voiceActors.length
          ? `
            <div class="cast-actor-disclosure">
              <button class="cast-actor-toggle" type="button" aria-expanded="false">
                <div class="cast-actor-toggle-copy">
                  <span class="cast-actor-kicker">Voice Cast</span>
                  <strong>${escapeHtml(voiceActorLabel)}</strong>
                </div>
                <span class="cast-actor-toggle-icon" aria-hidden="true"></span>
              </button>
              <div class="cast-actor-block" hidden>
                <ul class="cast-actor-list">
                  ${voiceActors.map(voiceActorTemplate).join("")}
                </ul>
              </div>
            </div>
          `
          : `<p class="cast-empty-copy cast-empty-copy-card">No voice actor data is listed for this character yet.</p>`
      }
    </article>
  `;
}

function charactersTemplate(item, compact = false) {
  if (!item?.id) return "";
  const wrapperClass = compact ? "cast-block inline-cast-block" : "cast-block";
  const total = Number(item.charactersTotal || 0);
  const shown = Number(item.charactersShown || (item.characters || []).length || 0);

  if (item.charactersError) {
    return `
      <section class="${wrapperClass}">
        <div class="cast-head">
          <div>
            <span class="cast-kicker">Characters & Voice Cast</span>
            <h3>Cast lookup failed</h3>
          </div>
        </div>
        <div class="cast-feedback">
          <p>${escapeHtml(item.charactersError)}</p>
          <button class="secondary-btn cast-retry-btn" type="button" data-retry-characters="${item.id}">Retry cast lookup</button>
        </div>
      </section>
    `;
  }

  if (!item.charactersLoaded || item.charactersLoading) {
    return `
      <section class="${wrapperClass}">
        <div class="cast-head">
          <div>
            <span class="cast-kicker">Characters & Voice Cast</span>
            <h3>Loading cast</h3>
          </div>
        </div>
        <div class="cast-feedback cast-loading">
          <p>Fetching AniList character and voice actor details for ${escapeHtml(item.title)}.</p>
        </div>
      </section>
    `;
  }

  if (!Array.isArray(item.characters) || !item.characters.length) {
    return `
      <section class="${wrapperClass}">
        <div class="cast-head">
          <div>
            <span class="cast-kicker">Characters & Voice Cast</span>
            <h3>No cast details yet</h3>
          </div>
        </div>
        <div class="cast-feedback">
          <p>AniList doesn’t currently expose character or actor data for this title.</p>
        </div>
      </section>
    `;
  }

  return `
    <section class="${wrapperClass}">
      <div class="cast-head">
        <div>
          <span class="cast-kicker">Characters & Voice Cast</span>
          <h3>${shown}${total && total !== shown ? ` of ${total}` : ""} listed</h3>
        </div>
        ${
          item.charactersSiteUrl || item.siteUrl
            ? `<a class="anilist-btn external-link cast-link-btn" href="${safeUrlAttribute(item.charactersSiteUrl || item.siteUrl)}" target="_blank" rel="noreferrer" title="Open the full cast page on AniList">Full cast</a>`
            : ""
        }
      </div>
      <div class="cast-list">
        ${(item.characters || []).map(characterCardTemplate).join("")}
      </div>
      ${
        item.charactersHasMore
          ? `<p class="cast-more">Showing the first ${shown} relevant cast entries from AniList.</p>`
          : ""
      }
    </section>
  `;
}

async function loadCharacters(item, force = false) {
  if (!item?.id) return;
  if (item.charactersLoading) return;
  if (item.charactersLoaded && !force) return;

  item.charactersLoading = true;
  item.charactersError = null;
  if (force) {
    item.charactersLoaded = false;
    item.characters = [];
  }
  renderAll();

  try {
    const response = await fetch(`/api/anime/${encodeURIComponent(item.id)}/characters`);
    if (!response.ok) {
      throw new Error(await readError(response));
    }
    const payload = await response.json();
    item.characters = Array.isArray(payload.characters) ? payload.characters : [];
    item.charactersLoaded = true;
    item.charactersShown = Number(payload.shown || item.characters.length || 0);
    item.charactersTotal = Number(payload.total || item.characters.length || 0);
    item.charactersHasMore = Boolean(payload.hasMore);
    item.charactersSiteUrl = payload.siteUrl || item.siteUrl || null;
  } catch (error) {
    item.charactersError = error instanceof Error ? error.message : "Unable to load cast details.";
  } finally {
    item.charactersLoading = false;
    renderAll();
  }
}

function inlineActionsTemplate(item) {
  const actions = [
    externalLinkTemplate(item, "AniList", "anilist-btn external-link inline-link"),
    backendLinkTemplate(item),
    matchActionTemplate(item, true),
  ];
  const requestAction = requestActionTemplate(item, true);
  if (requestAction) {
    actions.push(requestAction.replace('class="request-btn', 'class="request-btn inline-link'));
  }
  return `<div class="inline-actions inline-spotlight-actions">${actions.join("")}</div>`;
}

function requestDate(item) {
  return formatDate(item.weebarrRequest?.requestedAt);
}

function requestListTemplate(item) {
  const subtitle = item.romajiTitle && item.romajiTitle !== item.title ? item.romajiTitle : item.englishTitle || "";
  const summary = plainDescription(item.description, 150);
  const checked = hasWeebarrRequest(item) ? "checked" : "";
  return `
    <article class="request-row">
      <div class="request-row-media">
        ${displayPosterUrl(item) ? `<img src="${displayPosterUrl(item)}" alt="${escapeHtml(item.title)} poster" loading="lazy" />` : ""}
      </div>
      <div class="request-row-copy">
        <div class="request-row-head">
          <div class="request-row-title">
            <h3>${escapeHtml(item.title)}</h3>
            ${subtitle ? `<p>${escapeHtml(subtitle)}</p>` : ""}
          </div>
          <span class="request-check ${checked}" aria-label="Requested through Weebarr" role="img">
            <i aria-hidden="true"></i>
          </span>
        </div>
        <p class="request-row-summary">${summary}</p>
        <div class="request-row-foot">
          <span><strong>Requested</strong>${requestDate(item)}</span>
          <span><strong>Air Date</strong>${formatDate(item.startDate)}</span>
          <span><strong>Status</strong>${escapeHtml(statusLabel(item))}</span>
        </div>
        ${inlineActionsTemplate(item)}
      </div>
    </article>
  `;
}

function inlineDetailTemplate(item) {
  const seerr = requestState(item);
  const audio = audioState(item);
  return `
    <div class="inline-detail inline-spotlight">
      <div class="inline-spotlight-media" style="background-image: url('${displayBannerUrl(item)}')"></div>
      <div class="poster-pills spotlight-pills inline-spotlight-pills">
        <span class="rank-chip" title="${escapeHtml(rankTooltip(item))}">#${item.rank}</span>
        <span class="audio-chip ${escapeHtml(audio.state)}" title="${escapeHtml(audioTooltip(item))}">${escapeHtml(audio.label)}</span>
      </div>
      <div class="inline-spotlight-head">
        <div class="inline-spotlight-copy">
          <h3>${escapeHtml(item.title)}</h3>
          <p class="spotlight-subtitle">${escapeHtml(item.romajiTitle || item.englishTitle || item.title)}</p>
        </div>
        <button class="inline-detail-close" type="button" data-inline-close="${item.id}" aria-label="Close details">×</button>
      </div>
      ${statsRowTemplate(item, "inline-spotlight-score")}
      <div class="genre-row">${(item.genres || []).slice(0, 3).map((genre) => `<span>${escapeHtml(genre)}</span>`).join("")}</div>
      ${trailerTemplate(item, true)}
      <div class="detail-list inline-detail-list">
        <div><span>Season</span><strong>${escapeHtml(seasonSummary(item) || "Current season")}</strong></div>
        <div><span>Next Episode</span><strong>${formatAiring(item.nextAiring)}</strong></div>
        <div><span>Audio</span><strong><span class="audio-chip ${escapeHtml(audio.state)}" title="${escapeHtml(audioTooltip(item))}">${escapeHtml(audio.label)}</span></strong></div>
        <div><span>Overview</span><strong>${plainDescription(item.description, 520)}</strong></div>
        <div><span>Start Date</span><strong>${formatDate(item.startDate)}</strong></div>
        <div><span>${requestMatchLabel()}</span><strong>${matchSummary(item)}</strong></div>
        <div><span>Status</span><strong><span class="dot-status ${seerr.state}" title="${escapeHtml(availabilityTooltip(item))}"><i></i>${escapeHtml(statusLabel(item))}</span></strong></div>
      </div>
      ${inlineActionsTemplate(item)}
      ${charactersTemplate(item, true)}
    </div>
  `;
}

function cardTemplate(item) {
  const seerr = requestState(item);
  const audio = audioState(item);
  const compact = isCompactDetails();
  const isSelected = String(state.selectedId) === String(item.id);
  const selectLabel = compact && isSelected ? `Collapse details for ${item.title}` : `Open details for ${item.title}`;
  return `
    <article class="anime-card ${isSelected ? "selected" : ""} ${compact && isSelected ? "inline-selected" : ""}" data-id="${item.id}" aria-expanded="${compact ? String(isSelected) : "false"}">
      <div class="card-surface" data-select="${item.id}" role="button" tabindex="0" aria-label="${escapeHtml(selectLabel)}" aria-expanded="${compact ? String(isSelected) : "false"}">
        <div class="poster-column">
        <div class="poster">
          ${displayPosterUrl(item) ? `<img src="${displayPosterUrl(item)}" alt="${escapeHtml(item.title)} poster" loading="lazy" />` : ""}
        </div>
        <div class="poster-pills">
            <span class="rank-chip" title="${escapeHtml(rankTooltip(item))}">#${item.rank}</span>
            <span class="audio-chip ${escapeHtml(audio.state)}" title="${escapeHtml(audioTooltip(item))}">${escapeHtml(audio.label)}</span>
          </div>
        </div>
        <div class="card-body">
          <h3>${escapeHtml(item.title)}</h3>
          <p>${escapeHtml(item.romajiTitle || item.englishTitle || item.title)}</p>
          <div class="meta">${escapeHtml(cardMeta(item))}</div>
      ${statsRowTemplate(item)}
      <div class="next-line"><strong>Next Episode</strong>${formatAiring(item.nextAiring)}</div>
        </div>
      <div class="card-foot">
        <span class="dot-status ${seerr.state}" title="${escapeHtml(availabilityTooltip(item))}"><i></i>${escapeHtml(statusLabel(item))}</span>
        ${actionButtonTemplate(item)}
      </div>
      </div>
      ${compact && isSelected ? inlineDetailTemplate(item) : ""}
    </article>
  `;
}

function pagerPages(totalPages) {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }
  const pages = new Set([1, totalPages, state.page - 1, state.page, state.page + 1]);
  return [...pages]
    .filter((page) => page >= 1 && page <= totalPages)
    .sort((left, right) => left - right)
    .reduce((acc, page, index, allPages) => {
      if (index > 0 && page - allPages[index - 1] > 1) acc.push("ellipsis");
      acc.push(page);
      return acc;
    }, []);
}

function renderPager(visibleCount) {
  state.page = sanitizePage(state.page, visibleCount);
  const totalPages = totalPagesForCount(visibleCount);
  const first = visibleCount ? (state.page - 1) * state.pageSize + 1 : 0;
  const last = Math.min(state.page * state.pageSize, visibleCount);
  const totalSuffix = visibleCount === state.items.length ? "" : ` of ${state.items.length} total`;
  return `
    <div class="pager" aria-label="Pagination">
      <button type="button" data-page="${Math.max(1, state.page - 1)}" aria-label="Previous page" ${state.page === 1 ? "disabled" : ""}>‹</button>
      ${pagerPages(totalPages)
        .map((page) => {
          if (page === "ellipsis") return "<span>…</span>";
          return `<button class="${page === state.page ? "active" : ""}" type="button" data-page="${page}" aria-current="${page === state.page ? "page" : "false"}">${page}</button>`;
        })
        .join("")}
      <button type="button" data-page="${Math.min(totalPages, state.page + 1)}" aria-label="Next page" ${state.page === totalPages ? "disabled" : ""}>›</button>
      <small>Showing ${first}-${last} of ${visibleCount}${totalSuffix}</small>
    </div>
  `;
}

function renderSections(allItems) {
  syncSelectedItem(allItems);
  state.page = sanitizePage(state.page, allItems.length);
  const start = (state.page - 1) * state.pageSize;
  const items = allItems.slice(start, start + state.pageSize);
  if (!items.length) {
    const message =
      state.view === "requests"
        ? "No anime have been requested through Weebarr for this season yet."
        : "No anime match the current filters.";
    els.sections.innerHTML = `<div class="empty-state">${message}</div>${renderPager(0)}`;
    return;
  }
  if (state.view === "requests") {
    els.sections.innerHTML = `
      <section class="request-list">
        ${items.map(requestListTemplate).join("")}
      </section>
      ${renderPager(allItems.length)}
    `;
    return;
  }
  const groups = new Map();
  for (const item of items) {
    const bucket = bucketLabel(item);
    if (!groups.has(bucket)) groups.set(bucket, []);
    groups.get(bucket).push(item);
  }
  els.sections.innerHTML = `${[...groups.entries()]
    .map(
      ([bucket, bucketItems]) => `
    <section>
      <div class="bucket-heading">
        <h2>${escapeHtml(bucket)}</h2>
        <span class="meta">${escapeHtml(bucketMeta(bucketItems))}</span>
      </div>
      <div class="cards-grid">
        ${bucketItems.map(cardTemplate).join("")}
      </div>
    </section>
  `,
    )
    .join("")}${renderPager(allItems.length)}`;
  els.sections.querySelectorAll("[data-select]").forEach((button) => {
    button.addEventListener("click", (event) => {
      if (shouldIgnoreCardToggle(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
      toggleSelectedItem(String(button.dataset.select));
    });
    button.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      if (shouldIgnoreCardToggle(event.target)) return;
      event.preventDefault();
      event.stopPropagation();
      toggleSelectedItem(String(button.dataset.select));
    });
  });
  els.sections.querySelectorAll("[data-request]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      void requestItem(button.dataset.request);
    });
  });
  els.sections.querySelectorAll("[data-inline-close]").forEach((button) => {
    button.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      state.selectedId = null;
      state.spotlightDismissed = false;
      renderAll();
    });
  });
  bindCastDisclosureToggles(els.sections);
}

function renderSpotlight(item) {
  if (state.view === "requests") {
    els.spotlight.hidden = true;
    return;
  }
  if (isCompactDetails() || (!item && isElegance())) {
    els.spotlight.hidden = true;
    return;
  }

  els.spotlight.hidden = false;
  if (!item) {
    els.spotlight.innerHTML = `
      <div class="spotlight-empty">
        <span class="orb"></span>
        <h2>Select an anime</h2>
        <p>Pick a seasonal card to see mapping status, audio signal, next airing data, and the active request action.</p>
      </div>
    `;
    return;
  }

  const seerr = requestState(item);
  const audio = audioState(item);
  els.spotlight.innerHTML = `
    <button class="spotlight-close" type="button" aria-label="Close details">×</button>
    <div class="spotlight-media" style="background-image: url('${displayBannerUrl(item)}')"></div>
    <div class="poster-pills spotlight-pills">
      <span class="rank-chip" title="${escapeHtml(rankTooltip(item))}">#${item.rank}</span>
      <span class="audio-chip ${escapeHtml(audio.state)}" title="${escapeHtml(audioTooltip(item))}">${escapeHtml(audio.label)}</span>
    </div>
    <h2>${escapeHtml(item.title)}</h2>
    <p class="spotlight-subtitle">${escapeHtml(item.romajiTitle || item.englishTitle || item.title)}</p>
    ${statsRowTemplate(item, "spotlight-score")}
    <div class="genre-row">${(item.genres || []).slice(0, 3).map((genre) => `<span>${escapeHtml(genre)}</span>`).join("")}</div>
    ${trailerTemplate(item)}
    <div class="detail-list">
      <div><span>Season</span><strong>${escapeHtml(seasonSummary(item) || "Current season")}</strong></div>
      <div><span>Next Episode</span><strong>${formatAiring(item.nextAiring)}</strong></div>
      <div><span>Audio</span><strong><span class="audio-chip ${escapeHtml(audio.state)}" title="${escapeHtml(audioTooltip(item))}">${escapeHtml(audio.label)}</span></strong></div>
      <div><span>Overview</span><strong>${plainDescription(item.description)}</strong></div>
      <div><span>Start Date</span><strong>${formatDate(item.startDate)}</strong></div>
      <div><span>${requestMatchLabel()}</span><strong>${matchSummary(item)}</strong></div>
      <div><span>Status</span><strong><span class="dot-status ${seerr.state}" title="${escapeHtml(availabilityTooltip(item))}"><i></i>${escapeHtml(statusLabel(item))}</span></strong></div>
    </div>
    <div class="spotlight-actions">
      ${requestActionTemplate(item, true)}
      ${backendLinkTemplate(item)}
      ${matchActionTemplate(item, true)}
      ${externalLinkTemplate(item, "View on AniList", "anilist-btn external-link")}
    </div>
    ${charactersTemplate(item)}
  `;
  bindCastDisclosureToggles(els.spotlight);
}

function renderAll() {
  // A resize or filter change must not replace a pending load or a failed lookup.
  if (state.seasonStatus !== "ready") return;
  const filteredItems = visibleItems();
  const selected = syncSelectedItem(filteredItems);
  renderSections(filteredItems);
  renderSpotlight(selected);
  if (selected && !selected.charactersLoaded && !selected.charactersLoading && !selected.charactersError) {
    void loadCharacters(selected);
  }
}

function toggleSelectedItem(clickedId) {
  state.spotlightDismissed = false;
  if ((isCompactDetails() || isElegance()) && state.selectedId === clickedId) {
    state.selectedId = null;
  } else {
    state.selectedId = clickedId;
  }
  renderAll();
}

function setFilterOpen(open) {
  state.filterOpen = open;
  els.filterMenu.parentElement?.classList.toggle("is-open", open);
  if (open) {
    setCustomSelectOpen(null);
  }
  els.filterMenu.hidden = !open;
  els.filterButton.setAttribute("aria-expanded", String(open));
}

async function seasonLoadError(response) {
  if (response.status === 401) return "Your sign-in has ended. Reload the page to sign in again.";
  const payload = await response.json().catch(() => null);
  return typeof payload?.detail === "string" && payload.detail
    ? payload.detail
    : "Try again in a few minutes.";
}

let seasonLoadId = 0;

async function loadSeason({ refresh = false } = {}) {
  const loadId = ++seasonLoadId;
  state.seasonStatus = "loading";
  els.refresh.setAttribute("aria-busy", "true");
  els.refreshLabel.textContent = "Loading…";
  els.spotlight.hidden = true;
  els.sections.innerHTML = `<div class="loading" role="status">Loading ${state.season.toLowerCase()} ${state.year} anime from AniList, Jikan, and ${activeRequestBackendName()}...</div>`;
  let reason = "Weebarr could not be reached. Check your connection, then try again.";
  try {
    const url = `/api/seasonal?season=${encodeURIComponent(state.season)}&year=${encodeURIComponent(state.year)}&perPage=48${refresh ? "&refresh=true" : ""}`;
    const response = await fetch(url);
    reason = "Try again in a few minutes.";
    if (!response.ok) {
      reason = await seasonLoadError(response);
      throw new Error(reason);
    }
    const data = await response.json();
    if (loadId !== seasonLoadId) return;
    state.seasonStatus = "ready";
    state.items = data.items || [];
    renderStats(data.stats || {});
    renderAll();
  } catch (error) {
    if (loadId !== seasonLoadId) return;
    console.error("Season list failed to load", error);
    state.seasonStatus = "error";
    els.sections.innerHTML = `<div class="empty-state" role="alert">The season list did not load. ${escapeHtml(reason)}</div>`;
  } finally {
    if (loadId === seasonLoadId) {
      els.refresh.removeAttribute("aria-busy");
      els.refreshLabel.textContent = "Refresh";
    }
  }
}

async function scanSeason() {
  if (
    !window.confirm(
      `Run an automation scan for ${titleCaseSeason(state.season)} ${state.year}?`,
    )
  ) {
    return;
  }
  try {
    toast(
      `Scanning enabled automation buckets for ${titleCaseSeason(state.season)} ${state.year}...`,
    );
    const response = await fetch("/api/automation/scan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        season: state.season,
        year: state.year,
        force: true,
      }),
    });
    if (!response.ok) {
      throw new Error(await readError(response));
    }
    const result = await response.json();
    toast(
      `${result.message} Requested ${result.requested} title(s), skipped ${result.skipped}.`,
    );
    await loadSeason();
  } catch (error) {
    toast(`Automation scan failed. ${error.message}`);
  }
}

function closeRequestModal() {
  state.requestModalItemId = null;
  if (els.requestModal) {
    els.requestModal.hidden = true;
  }
  document.body.classList.remove("modal-open");
}

let matchSearchController = null;
let matchReturnFocus = null;

function closeMatchModal() {
  if (!els.matchModal || state.matchBusy) return;
  matchSearchController?.abort();
  matchSearchController = null;
  state.matchModalItemId = null;
  state.matchModalBackend = null;
  els.matchModal.hidden = true;
  document.body.classList.remove("modal-open");
  if (matchReturnFocus?.isConnected) {
    matchReturnFocus.focus();
  } else {
    document.querySelector(`[data-match="${state.selectedId}"]`)?.focus();
  }
}

function openMatchModal(id, trigger) {
  const item = state.items.find((anime) => String(anime.id) === String(id));
  if (!item || !els.matchModal || state.matchBusy) return;
  closeRequestModal();
  state.matchModalItemId = String(item.id);
  state.matchModalBackend = activeRequestBackend();
  matchReturnFocus = trigger;
  els.matchModalTitle.textContent = `Find a ${activeRequestBackend() === "sonarr" ? "Sonarr" : "Seerr"} match`;
  const current = requestState(item);
  els.matchModalCopy.textContent = `Choose the series that matches ${item.title}. If it belongs to a show under another name, search for that show and choose the season or episode. Saving a match does not request anything.`;
  els.matchSearchInput.value = (current.manualMatch && current.title)
    || item.englishTitle || item.title || item.romajiTitle || "";
  els.matchReset.hidden = !requestState(item).manualMatch;
  els.matchResults.innerHTML = "";
  els.matchModal.hidden = false;
  document.body.classList.add("modal-open");
  els.matchSearchInput.focus();
  els.matchSearchInput.select();
  void searchMatches();
}

async function searchMatches() {
  if (state.matchBusy || !state.matchModalItemId) return;
  matchSearchController?.abort();
  const controller = new AbortController();
  matchSearchController = controller;
  const query = els.matchSearchInput.value.trim();
  els.matchResults.innerHTML = "";
  if (!query) {
    els.matchStatus.textContent = "Enter a series title to search.";
    els.matchSearchSubmit.disabled = false;
    return;
  }
  els.matchStatus.textContent = "Searching for series…";
  els.matchSearchSubmit.disabled = true;
  try {
    const params = new URLSearchParams({ query, backend: state.matchModalBackend });
    const response = await fetch(`/api/matches/search?${params}`, { signal: controller.signal });
    if (!response.ok) throw new Error(await readError(response));
    const payload = await response.json();
    if (controller !== matchSearchController || !state.matchModalItemId) return;
    if (payload.backend !== state.matchModalBackend) throw new Error("The request backend changed. Close this dialog and reload the page.");
    const results = Array.isArray(payload.results) ? payload.results : [];
    els.matchStatus.textContent = results.length
      ? `${results.length} result${results.length === 1 ? "" : "s"}. Check the title, year, and overview before choosing.`
      : "No series found. Try an English title, alternate title, or the series name without a season number.";
    els.matchResults.innerHTML = results.map((result) => {
      const poster = safeExternalUrl(result.posterUrl);
      const external = safeExternalUrl(result.externalUrl);
      const name = payload.backend === "sonarr" ? "Sonarr" : "Seerr";
      return `<article class="match-result">
        ${poster ? `<img src="${escapeHtml(poster)}" alt="" loading="lazy" />` : '<div class="match-poster-placeholder" aria-hidden="true">?</div>'}
        <div class="match-result-copy">
          <h3>${escapeHtml(result.title || "Untitled series")}</h3>
          <span class="meta">${escapeHtml(result.year || "Year unknown")} · ${name === "Sonarr" ? "TVDB" : "TMDB"} ${escapeHtml(result.mediaId)}${result.inLibrary ? " · In library" : ""}</span>
          <p>${escapeHtml(result.overview || "No overview available.")}</p>
          <div class="match-result-actions">
            <button class="request-btn" type="button" data-use-match="${escapeHtml(result.mediaId)}">Use match</button>
            <button class="anilist-btn" type="button" data-pick-match="${escapeHtml(result.mediaId)}" aria-expanded="false">Choose season or episode</button>
            ${external ? `<a class="anilist-btn external-link" href="${escapeHtml(external)}" target="_blank" rel="noopener noreferrer">Open in ${name}</a>` : ""}
          </div>
          <div class="match-target" data-match-target hidden></div>
        </div>
      </article>`;
    }).join("");
  } catch (error) {
    if (error.name !== "AbortError" && controller === matchSearchController) {
      els.matchStatus.textContent = `Search failed: ${error.message}`;
    }
  } finally {
    if (controller === matchSearchController) els.matchSearchSubmit.disabled = false;
  }
}

async function fetchMatchOptions(path, params) {
  const query = new URLSearchParams({ backend: state.matchModalBackend, ...params });
  const response = await fetch(`/api/matches/${path}?${query}`);
  if (!response.ok) throw new Error(await readError(response));
  return response.json();
}

async function toggleMatchTarget(button) {
  const panel = button.closest(".match-result").querySelector("[data-match-target]");
  const open = panel.hidden;
  els.matchResults.querySelectorAll("[data-match-target]").forEach((other) => { other.hidden = true; });
  els.matchResults.querySelectorAll("[data-pick-match]").forEach((other) => { other.setAttribute("aria-expanded", "false"); });
  if (!open) return;
  panel.hidden = false;
  button.setAttribute("aria-expanded", "true");
  if (panel.dataset.loaded) return;
  panel.dataset.loaded = "true";
  const mediaId = button.dataset.pickMatch;
  const item = state.items.find((anime) => String(anime.id) === String(state.matchModalItemId));
  const current = requestState(item);
  const saved = current.manualMatch && Number.isInteger(current.matchSeason)
    && String(current.tmdbId || current.tvdbId) === String(mediaId) ? current : null;
  panel.innerHTML = '<p role="status">Loading seasons…</p>';
  try {
    const payload = await fetchMatchOptions("seasons", { mediaId });
    if (!panel.isConnected) return;
    if (!payload.seasons.length) {
      panel.innerHTML = '<p role="status">No seasons are listed for this series.</p>';
      return;
    }
    const numbers = payload.seasons.map((season) => season.seasonNumber);
    const standalone = ["MOVIE", "SPECIAL", "OVA"].includes(String(item?.format || "").toUpperCase());
    const initial = [saved?.matchSeason, standalone ? 0 : null, current.targetSeason]
      .find((number) => numbers.includes(number)) ?? numbers.find((number) => number > 0) ?? numbers[0];
    const note = state.matchModalBackend === "seerr"
      ? "Seerr requests and tracks whole seasons. An episode shows the status of its season, and requesting it asks for the whole season."
      : (payload.episodesSelectable
        ? "Choosing an episode requests only that episode."
        : "Add this series to Sonarr first if you want to choose a single episode.");
    panel.innerHTML = `
      <label><span>Season</span><select data-match-season>${payload.seasons.map((season) => `<option value="${season.seasonNumber}" ${season.seasonNumber === initial ? "selected" : ""}>${escapeHtml(season.label)}${season.episodeCount ? ` (${season.episodeCount} episode${season.episodeCount === 1 ? "" : "s"})` : ""}</option>`).join("")}</select></label>
      ${payload.episodesSelectable ? '<label><span>Episode</span><select data-match-episode></select></label>' : ""}
      <p>${note}</p>
      <p data-match-target-status role="status"></p>
      <button class="request-btn" type="button" data-save-target="${escapeHtml(mediaId)}">Save season match</button>`;
    const seasonSelect = panel.querySelector("[data-match-season]");
    const episodeSelect = panel.querySelector("[data-match-episode]");
    const status = panel.querySelector("[data-match-target-status]");
    const save = panel.querySelector("[data-save-target]");
    const syncSave = () => {
      save.textContent = episodeSelect?.value ? "Save episode match" : "Save season match";
    };
    const loadEpisodes = async (selectedEpisode = null) => {
      if (!episodeSelect) return;
      const season = seasonSelect.value;
      episodeSelect.innerHTML = '<option value="">Whole season</option>';
      syncSave();
      status.textContent = "Loading episodes…";
      try {
        const listed = await fetchMatchOptions("episodes", { mediaId, season });
        // A slower answer for a season chosen earlier must not replace this list.
        if (!panel.isConnected || seasonSelect.value !== season) return;
        episodeSelect.innerHTML += listed.episodes.map((episode) => {
          const date = episode.airDate ? ` (${formatDate(episode.airDate)})` : "";
          return `<option value="${episode.episodeNumber}">${escapeHtml(`${episode.episodeNumber}. ${episode.title || "Untitled"}${date}`)}</option>`;
        }).join("");
        if (listed.episodes.some((episode) => episode.episodeNumber === selectedEpisode)) {
          episodeSelect.value = String(selectedEpisode);
        }
        status.textContent = "";
        syncSave();
      } catch (error) {
        if (panel.isConnected && seasonSelect.value === season) status.textContent = `Unable to load episodes: ${error.message}`;
      }
    };
    seasonSelect.addEventListener("change", () => { void loadEpisodes(); });
    episodeSelect?.addEventListener("change", syncSave);
    await loadEpisodes(saved?.matchSeason === initial ? saved.matchEpisode : null);
  } catch (error) {
    // Let the next click try again.
    delete panel.dataset.loaded;
    if (panel.isConnected) panel.innerHTML = `<p role="status">Unable to load seasons: ${escapeHtml(error.message)}</p>`;
  }
}

async function saveMatch(mediaId = null, target = {}) {
  const itemId = state.matchModalItemId;
  const item = state.items.find((anime) => String(anime.id) === String(itemId));
  if (!item || state.matchBusy) return;
  matchSearchController?.abort();
  matchSearchController = null;
  state.matchBusy = true;
  els.matchModal.querySelectorAll("button, input, select").forEach((control) => { control.disabled = true; });
  els.matchStatus.textContent = mediaId ? "Saving match…" : "Restoring automatic matching…";
  els.matchStatus.focus();
  try {
    const backend = state.matchModalBackend;
    const response = await fetch(`/api/anime/${encodeURIComponent(itemId)}/match${mediaId ? "" : `?backend=${encodeURIComponent(backend)}`}`, {
      method: mediaId ? "PUT" : "DELETE",
      headers: { "Content-Type": "application/json" },
      ...(mediaId ? { body: JSON.stringify({ backend, mediaId: Number(mediaId), ...target }) } : {}),
    });
    if (!response.ok) throw new Error(await readError(response));
    const payload = await response.json();
    const currentItem = state.items.find((anime) => String(anime.id) === String(itemId));
    if (currentItem) {
      currentItem.request = payload.requestState;
      currentItem.seerr = currentItem.request;
      currentItem.cover = currentItem.request.posterUrl || currentItem.anilistCover || currentItem.cover;
      currentItem.banner = currentItem.request.backdropUrl || currentItem.anilistBanner || currentItem.banner;
      state.selectedId = String(currentItem.id);
    }
    // Refresh the counters and cards after the mapping changes requestability.
    const counts = state.items.reduce((stats, anime) => {
      const request = requestState(anime);
      stats.requestable += Number(Boolean(request.requestable));
      stats.requested += Number(handledRequestStates().has(request.state));
      return stats;
    }, { total: state.items.length, requestable: 0, requested: 0 });
    renderStats(counts);
    renderAll();
    state.matchBusy = false;
    closeMatchModal();
    toast(mediaId ? `Match saved for ${item.title}.` : `Automatic matching restored for ${item.title}.`);
  } catch (error) {
    els.matchStatus.textContent = `Unable to ${mediaId ? "save" : "reset"} match: ${error.message}`;
  } finally {
    state.matchBusy = false;
    els.matchModal.querySelectorAll("button, input, select").forEach((control) => { control.disabled = false; });
  }
}

function renderRequestModal(item) {
  const request = requestState(item);
  if (!els.requestModalCopy) return;
  const catalogSeasons = Array.isArray(request.catalogSeasons)
    ? request.catalogSeasons
    : [];
  const selectedSeasons = Array.isArray(request.requestSeasons)
    ? request.requestSeasons
    : [];
  els.requestModalCopy.textContent =
    request.state === "missing"
      ? `Choose the Sonarr Direct options for ${item.title}.`
      : `Choose how Sonarr Direct should update ${item.title}.`;
  const singleEpisode = Boolean(request.matchEpisode);
  if (singleEpisode) {
    els.requestModalCopy.textContent = `Weebarr will monitor only ${request.matchLabel} of ${request.title} for ${item.title}.`;
  }
  document.querySelectorAll("[data-season-request-option]").forEach((option) => { option.hidden = singleEpisode; });
  if (els.requestModalMonitorMode) {
    els.requestModalMonitorMode.value = request.monitorModeDefault || "all";
  }
  if (els.requestModalSearchOnAdd) {
    els.requestModalSearchOnAdd.checked = Boolean(request.searchOnAddDefault);
  }
  if (els.requestModalSeasonFolder) {
    els.requestModalSeasonFolder.checked = Boolean(request.seasonFolderDefault);
  }
  if (els.requestModalSeasonGroup && els.requestModalSeasons) {
    const canSelect = Boolean((request.seasonSelectionEnabled || request.matchLabel) && catalogSeasons.length && !singleEpisode);
    els.requestModalSeasonGroup.hidden = !canSelect;
    els.requestModalSeasonFallback.hidden = canSelect || singleEpisode;
    els.requestModalSeasons.innerHTML = canSelect
      ? catalogSeasons
        .map((seasonNumber) => `
          <label class="request-modal-season-option">
            <input
              type="checkbox"
              value="${seasonNumber}"
              ${selectedSeasons.includes(seasonNumber) ? "checked" : ""}
            />
            <span>${seasonName(seasonNumber)}</span>
          </label>
        `)
        .join("")
      : "";
  }
  syncCustomSelects(["requestModalMonitorMode"]);
}

function openRequestModal(item) {
  state.requestModalItemId = String(item.id);
  renderRequestModal(item);
  if (els.requestModal) {
    els.requestModal.hidden = false;
  }
  document.body.classList.add("modal-open");
}

function selectedRequestModalSeasons() {
  if (!els.requestModalSeasons) return [];
  return [...els.requestModalSeasons.querySelectorAll('input[type="checkbox"]:checked')]
    .map((input) => Number(input.value))
    .filter((value) => Number.isFinite(value));
}

async function performRequest(item, extraOptions = null) {
  const request = requestState(item);
  const mediaId = request.tmdbId || request.seriesId || request.tvdbId;
  if (!mediaId) {
    toast(`This title does not have a usable ${activeRequestBackendName()} match yet.`);
    return;
  }
  try {
    toast(
      activeRequestBackend() === "sonarr"
        ? `Sending ${item.title} to Sonarr Direct...`
        : `Sending ${item.title} to Seerr...`,
    );
    const response = await fetch("/api/request", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mediaId,
        animeId: item.id,
        tvdbId: request.tvdbId || null,
        title: item.title,
        season: item.season,
        year: item.seasonYear,
        seasons: request.requestSeasons,
        matchSeason: request.matchSeason ?? null,
        matchEpisode: request.matchEpisode ?? null,
        options: extraOptions,
      }),
    });
    if (!response.ok) {
      const detail = await readError(response);
      throw new Error(detail);
    }
    const payload = await response.json();
    const nextRequestState = payload.requestState || {
      backend: "seerr",
      state: "requested",
      label: "Requested",
      requestable: false,
    };
    item.request = { ...request, ...nextRequestState };
    item.seerr = item.request;
    item.weebarrRequest = payload.weebarrRequest || {
      requestedAt: new Date().toISOString(),
      backend: activeRequestBackend(),
      requestSeasons: item.request.requestSeasons,
      tmdbId: item.request.tmdbId,
      tvdbId: item.request.tvdbId,
      sonarrSeriesId: item.request.seriesId,
      title: item.title,
    };
    state.selectedId = String(item.id);
    closeRequestModal();
    renderAll();
    toast(
      activeRequestBackend() === "sonarr"
        ? `${item.title} was sent to Sonarr Direct.`
        : `${item.title} was requested in Seerr.`,
    );
  } catch (error) {
    if (error.message === "Already requested in Seerr") {
      item.request = {
        ...request,
        state: "requested",
        label: "Requested",
        requestable: false,
      };
      item.seerr = item.request;
      renderAll();
      toast(`${item.title} is already requested in Seerr.`);
      return;
    }
    toast(`Request failed: ${error.message}`);
  }
}

async function requestItem(id) {
  const item = state.items.find((anime) => String(anime.id) === String(id));
  if (!item) return;
  if (activeRequestBackend() === "sonarr") {
    openRequestModal(item);
    return;
  }
  await performRequest(item);
}

function shouldIgnoreCardToggle(target) {
  if (!(target instanceof Element)) return false;
  const interactive = target.closest(
    "a[href], button, input, select, textarea, summary, [role='button'], [contenteditable='true']",
  );
  if (!interactive) return false;
  if (interactive.matches(".card-surface,[data-select]")) return false;
  return true;
}

function toggleCastDisclosure(target) {
  if (!(target instanceof Element)) return false;
  const toggle = target.closest(".cast-actor-toggle");
  if (!(toggle instanceof HTMLButtonElement)) return false;
  const disclosure = toggle.closest(".cast-actor-disclosure");
  const actorBlock = disclosure?.querySelector(".cast-actor-block");
  if (!(disclosure instanceof HTMLElement) || !(actorBlock instanceof HTMLElement)) {
    return false;
  }
  const nextOpen = toggle.getAttribute("aria-expanded") !== "true";
  toggle.setAttribute("aria-expanded", String(nextOpen));
  disclosure.classList.toggle("is-open", nextOpen);
  actorBlock.hidden = !nextOpen;
  return true;
}

function bindCastDisclosureToggles(root) {
  if (!(root instanceof Element)) return;
  root.querySelectorAll(".cast-actor-toggle").forEach((toggle) => {
    if (!(toggle instanceof HTMLButtonElement)) return;
    if (toggle.dataset.castToggleBound === "true") return;
    toggle.dataset.castToggleBound = "true";
    toggle.addEventListener("click", (event) => {
      event.preventDefault();
      event.stopPropagation();
      toggleCastDisclosure(toggle);
    });
  });
}

els.refresh.addEventListener("click", () => {
  state.season = els.season.value;
  state.year = Number(els.year.value);
  state.selectedId = null;
  resetPage();
  updateSeasonControls();
  loadSeason({ refresh: true });
});

if (els.scan) {
  els.scan.addEventListener("click", () => {
    void scanSeason();
  });
}

els.prevSeason.addEventListener("click", () => shiftSeason(-1));
els.nextSeason.addEventListener("click", () => shiftSeason(1));

els.season.addEventListener("change", (event) => {
  state.season = event.target.value;
  state.selectedId = null;
  resetPage();
  updateSeasonControls();
  loadSeason();
});

els.filterSeason.addEventListener("change", (event) => {
  state.season = event.target.value;
  state.selectedId = null;
  resetPage();
  updateSeasonControls();
  loadSeason();
});

els.year.addEventListener("change", () => {
  state.year = Number(els.year.value);
  state.selectedId = null;
  resetPage();
  updateSeasonControls();
  loadSeason();
});

els.search.addEventListener("input", (event) => {
  state.query = event.target.value;
  resetPage();
  renderAll();
});

els.filter.addEventListener("change", (event) => {
  state.filter = event.target.value;
  resetPage();
  renderAll();
});

els.sort.addEventListener("change", (event) => {
  state.sort = event.target.value;
  resetPage();
  renderAll();
});

if (els.hideRequested) {
  els.hideRequested.addEventListener("change", (event) => {
    state.hideRequested = event.target.checked;
    resetPage();
    renderAll();
  });
}

if (els.requestModalForm) {
  els.requestModalForm.addEventListener("submit", (event) => {
    event.preventDefault();
    const item = state.items.find(
      (anime) => String(anime.id) === String(state.requestModalItemId),
    );
    if (!item) {
      closeRequestModal();
      return;
    }
    const selectedSeasons = selectedRequestModalSeasons();
    if (
      els.requestModalSeasonGroup?.hidden === false &&
      !selectedSeasons.length &&
      els.requestModalMonitorMode?.value !== "none"
    ) {
      toast("Choose at least one season.");
      return;
    }
    void performRequest(item, {
      selectedSeasons,
      monitorMode: els.requestModalMonitorMode?.value || "all",
      searchOnAdd: Boolean(els.requestModalSearchOnAdd?.checked),
      seasonFolder: Boolean(els.requestModalSeasonFolder?.checked),
    });
  });
}

document.querySelectorAll("[data-close-request-modal]").forEach((button) => {
  button.addEventListener("click", (event) => {
    event.preventDefault();
    closeRequestModal();
  });
});

els.matchSearchForm?.addEventListener("submit", (event) => {
  event.preventDefault();
  void searchMatches();
});

els.matchResults?.addEventListener("click", (event) => {
  const button = event.target.closest("[data-use-match]");
  if (button) void saveMatch(button.dataset.useMatch);
  const pick = event.target.closest("[data-pick-match]");
  if (pick) void toggleMatchTarget(pick);
  const save = event.target.closest("[data-save-target]");
  if (save) {
    const panel = save.closest("[data-match-target]");
    const episode = panel.querySelector("[data-match-episode]")?.value;
    void saveMatch(save.dataset.saveTarget, {
      seasonNumber: Number(panel.querySelector("[data-match-season]").value),
      ...(episode ? { episodeNumber: Number(episode) } : {}),
    });
  }
});

els.matchReset?.addEventListener("click", () => { void saveMatch(); });
document.querySelectorAll("[data-close-match-modal]").forEach((button) => {
  button.addEventListener("click", closeMatchModal);
});

document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-match]");
  if (!button) return;
  event.preventDefault();
  openMatchModal(button.dataset.match, button);
});

els.filterButton.addEventListener("click", (event) => {
  event.stopPropagation();
  setFilterOpen(!state.filterOpen);
});

els.filterMenu.addEventListener("click", (event) => {
  const button = event.target.closest("[data-quick-filter]");
  if (!button) return;
  const quickFilter = button.dataset.quickFilter;
  if (quickFilter === "clear") {
    state.filter = "all";
    state.audioFilter = "all";
    state.hideRequested = false;
    state.statFilter = "all";
    state.query = "";
    els.filter.value = state.filter;
    els.search.value = "";
    if (els.hideRequested) {
      els.hideRequested.checked = false;
    }
  } else if (
    quickFilter === "needs_action" ||
    quickFilter === "missing_mapping"
  ) {
    state.filter = quickFilter;
    if (quickFilter === "missing_mapping") {
      els.filter.value = quickFilter;
    } else {
      els.filter.value = "all";
    }
  } else {
    state.audioFilter = quickFilter;
  }
  resetPage();
  setFilterOpen(false);
  renderAll();
});

setLibraryView(readLibraryView());
els.libraryViewButtons.forEach((button) => {
  button.addEventListener("click", () => {
    const view = button.dataset.libraryViewChoice;
    setLibraryView(view);
    try {
      localStorage.setItem(libraryViewKey, view);
    } catch {
      // The view still changes for this visit when browser storage is off.
    }
  });
});

els.statCards.forEach((card) => {
  card.addEventListener("click", () => {
    if (state.view !== "seasonal") return;
    state.statFilter = card.dataset.statFilter || "all";
    state.selectedId = null;
    state.spotlightDismissed = false;
    resetPage();
    renderAll();
    syncStatCards();
  });
});

document.addEventListener("click", (event) => {
  if (!event.target.closest(".ui-select")) {
    setCustomSelectOpen(null);
  }
  if (state.filterOpen && !event.target.closest(".filter-actions")) {
    setFilterOpen(false);
  }
});

els.sections.addEventListener("click", (event) => {
  const pagerButton = event.target.closest("[data-page]");
  if (pagerButton) {
    state.page = sanitizePage(pagerButton.dataset.page, visibleItems().length);
    renderAll();
    return;
  }
  if (toggleCastDisclosure(event.target)) {
    event.preventDefault();
    event.stopPropagation();
    return;
  }
  const requestButton = event.target.closest("[data-request]");
  if (requestButton) {
    void requestItem(requestButton.dataset.request);
    return;
  }
  const retryCharactersButton = event.target.closest("[data-retry-characters]");
  if (retryCharactersButton) {
    const item = state.items.find((anime) => String(anime.id) === String(retryCharactersButton.dataset.retryCharacters));
    if (item) {
      void loadCharacters(item, true);
    }
    return;
  }
  if (shouldIgnoreCardToggle(event.target)) return;
  const card = event.target.closest(".anime-card");
  if (!card) return;
  toggleSelectedItem(String(card.dataset.id));
});

els.spotlight.addEventListener("click", (event) => {
  if (event.target.closest(".spotlight-close")) {
    state.selectedId = null;
    state.spotlightDismissed = true;
    renderAll();
    return;
  }
  if (toggleCastDisclosure(event.target)) {
    event.preventDefault();
    event.stopPropagation();
    return;
  }
  const requestButton = event.target.closest("[data-request]");
  if (requestButton) {
    void requestItem(requestButton.dataset.request);
    return;
  }
  const retryCharactersButton = event.target.closest("[data-retry-characters]");
  if (retryCharactersButton) {
    const item = state.items.find((anime) => String(anime.id) === String(retryCharactersButton.dataset.retryCharacters));
    if (item) {
      void loadCharacters(item, true);
    }
  }
});

els.themeButtons.forEach((button) => {
  button.addEventListener("click", () => applyTheme(button.dataset.themeChoice));
});

compactDetailsMedia.addEventListener("change", () => {
  renderAll();
});

document.addEventListener("keydown", (event) => {
  if (els.matchModal && !els.matchModal.hidden) {
    if (event.key === "Escape") {
      event.preventDefault();
      closeMatchModal();
      return;
    }
    if (event.key === "Tab") {
      const controls = [...els.matchModal.querySelectorAll('button:not(:disabled), input:not(:disabled), select:not(:disabled), a[href]')].filter((control) => control.getClientRects().length);
      const first = controls[0];
      const last = controls[controls.length - 1];
      if (!first) { event.preventDefault(); return; }
      if (!controls.includes(document.activeElement)) { event.preventDefault(); (event.shiftKey ? last : first).focus(); }
      else if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    }
  }
  if (event.key === "Escape") {
    setCustomSelectOpen(null);
    setFilterOpen(false);
    closeRequestModal();
  }
});

// Back and Forward can restore a page from before the theme changed.
window.addEventListener("pageshow", async (event) => {
  if (!event.persisted) return;
  try {
    const response = await fetch("/api/settings/weebarr");
    if (!response.ok) return;
    const { theme } = await response.json();
    state.weebarr = { ...state.weebarr, theme };
    applyTheme();
    renderAll();
  } catch {
    // Keep the restored page as it is.
  }
});

window.weebarrToggleSelect = toggleSelectedItem;
applyTheme();
if (window.WeebarrTheme) {
  window.WeebarrTheme.bindThemeButtons();
}
initializeCustomSelects();
document.body.classList.toggle("compact-preview", forceCompactPreview);
updateSeasonControls();
if (els.hideRequested) {
  els.hideRequested.checked = state.hideRequested;
}
syncStatCards();
loadSeason();
