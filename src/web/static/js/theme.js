(function () {
  const themeChoiceKey = "weebarr-theme-choice";
  const legacyThemeChoiceKey = "weebarr-theme";
  const rightNavigationKey = "weebarr-right-navigation";
  const mobileNavigation = window.matchMedia("(max-width: 1024px)");
  const prefersLight = window.matchMedia("(prefers-color-scheme: light)");
  // Light-mode text colors for the default accents, which are too pale to read.
  const lightAccentInks = {
    "#28c7ff": "#006f9c",
    "#ff3c7d": "#c2185b",
    "#b466ff": "#8a35d6",
    "#55e18d": "#127a4a",
    "#ffd166": "#8a5a00",
  };
  const state = {
    context: window.WEEBARR_THEME_CONTEXT || {
      activeThemeId: "neon-lights",
      themes: [],
    },
  };

  function readThemeChoice() {
    return (
      localStorage.getItem(themeChoiceKey) ||
      localStorage.getItem(legacyThemeChoiceKey) ||
      "dark"
    );
  }

  function writeThemeChoice(choice) {
    localStorage.setItem(themeChoiceKey, choice);
    localStorage.setItem(legacyThemeChoiceKey, choice);
  }

  function resolveMode(choice) {
    if (choice === "system") {
      return prefersLight.matches ? "light" : "dark";
    }
    return choice;
  }

  function hexToRgba(value, alpha = 1) {
    const normalized = String(value || "").replace("#", "").trim();
    if (![6, 8].includes(normalized.length)) {
      return value;
    }
    const channels =
      normalized.length === 8
        ? [
            Number.parseInt(normalized.slice(0, 2), 16),
            Number.parseInt(normalized.slice(2, 4), 16),
            Number.parseInt(normalized.slice(4, 6), 16),
            Number.parseInt(normalized.slice(6, 8), 16) / 255,
          ]
        : [
            Number.parseInt(normalized.slice(0, 2), 16),
            Number.parseInt(normalized.slice(2, 4), 16),
            Number.parseInt(normalized.slice(4, 6), 16),
            1,
          ];
    return `rgba(${channels[0]}, ${channels[1]}, ${channels[2]}, ${Math.max(
      0,
      Math.min(1, channels[3] * alpha),
    )})`;
  }

  function withAlpha(value, alpha) {
    return hexToRgba(value, alpha);
  }

  function accentInk(value, mode) {
    if (mode !== "light") return value;
    return lightAccentInks[String(value || "").toLowerCase()] || value;
  }

  function derivedThemeVariables(tokens, mode) {
    return {
      "--bg": tokens.bg,
      "--bg-2": tokens.bg2,
      "--page-tail": tokens.pageTail,
      "--page-glow-a": tokens.pageGlowA,
      "--page-glow-b": tokens.pageGlowB,
      "--page-glow-c": tokens.pageGlowC,
      "--panel": tokens.panel,
      "--panel-2": tokens.panel2,
      "--panel-3": tokens.panel3,
      "--media-scrim": tokens.mediaScrim,
      "--line": tokens.line,
      "--line-strong": tokens.lineStrong,
      "--text": tokens.text,
      "--muted": tokens.muted,
      "--subtle": tokens.subtle,
      "--cyan": tokens.cyan,
      "--pink": tokens.pink,
      "--purple": tokens.purple,
      "--green": tokens.green,
      "--warning": tokens.warning,
      "--cyan-ink": accentInk(tokens.cyan, mode),
      "--pink-ink": accentInk(tokens.pink, mode),
      "--purple-ink": accentInk(tokens.purple, mode),
      "--green-ink": accentInk(tokens.green, mode),
      "--warning-ink": accentInk(tokens.warning, mode),
      "--hover-gradient": `linear-gradient(135deg, ${withAlpha(
        tokens.cyan,
        0.92,
      )}, ${withAlpha(tokens.purple, 0.78)} 50%, ${withAlpha(
        tokens.pink,
        0.92,
      )})`,
      "--hover-fill": `linear-gradient(145deg, ${withAlpha(
        tokens.cyan,
        0.08,
      )}, ${withAlpha(tokens.purple, 0.04)} 48%, ${withAlpha(
        tokens.pink,
        0.08,
      )})`,
      "--hover-glow": `0 18px 42px ${withAlpha(
        tokens.cyan,
        0.16,
      )}, 0 22px 48px ${withAlpha(tokens.pink, 0.12)}`,
      "--cyan-08": withAlpha(tokens.cyan, 0.08),
      "--cyan-10": withAlpha(tokens.cyan, 0.1),
      "--cyan-12": withAlpha(tokens.cyan, 0.12),
      "--cyan-18": withAlpha(tokens.cyan, 0.18),
      "--cyan-24": withAlpha(tokens.cyan, 0.24),
      "--cyan-42": withAlpha(tokens.cyan, 0.42),
      "--cyan-58": withAlpha(tokens.cyan, 0.58),
      "--cyan-64": withAlpha(tokens.cyan, 0.64),
      "--pink-08": withAlpha(tokens.pink, 0.08),
      "--pink-09": withAlpha(tokens.pink, 0.09),
      "--pink-10": withAlpha(tokens.pink, 0.1),
      "--pink-12": withAlpha(tokens.pink, 0.12),
      "--pink-15": withAlpha(tokens.pink, 0.15),
      "--pink-18": withAlpha(tokens.pink, 0.18),
      "--pink-22": withAlpha(tokens.pink, 0.22),
      "--pink-42": withAlpha(tokens.pink, 0.42),
      "--pink-46": withAlpha(tokens.pink, 0.46),
      "--pink-64": withAlpha(tokens.pink, 0.64),
      "--purple-08": withAlpha(tokens.purple, 0.08),
      "--purple-10": withAlpha(tokens.purple, 0.1),
      "--purple-11": withAlpha(tokens.purple, 0.11),
      "--purple-22": withAlpha(tokens.purple, 0.22),
      "--purple-42": withAlpha(tokens.purple, 0.42),
      "--purple-46": withAlpha(tokens.purple, 0.46),
      "--purple-64": withAlpha(tokens.purple, 0.64),
      "--green-09": withAlpha(tokens.green, 0.09),
      "--green-10": withAlpha(tokens.green, 0.1),
      "--green-11": withAlpha(tokens.green, 0.11),
      "--green-12": withAlpha(tokens.green, 0.12),
      "--warning-10": withAlpha(tokens.warning, 0.1),
      "--warning-11": withAlpha(tokens.warning, 0.11),
      "--warning-12": withAlpha(tokens.warning, 0.12),
    };
  }

  function activeTheme(context) {
    const themes = Array.isArray(context?.themes) ? context.themes : [];
    return (
      themes.find((theme) => theme.id === context?.activeThemeId) ||
      themes[0] || {
        id: "neon-lights",
        name: "Neon Lights",
        tokens: { dark: {}, light: {} },
      }
    );
  }

  function applyThemeTokens(tokens, mode) {
    Object.entries(derivedThemeVariables(tokens, mode)).forEach(([key, value]) => {
      document.documentElement.style.setProperty(key, value);
    });
  }

  function applyThemeChoice(choice = readThemeChoice(), context = state.context) {
    state.context = context || state.context;
    // Sign-in and setup keep their dark artwork in every mode.
    const resolved = ["auth", "setup", "setup-backend"].includes(document.body.dataset.page)
      ? "dark"
      : resolveMode(choice);
    const theme = activeTheme(state.context);
    const tokens =
      theme.tokens?.[resolved] || theme.tokens?.dark || theme.tokens?.light || {};
    document.body.dataset.theme = resolved;
    document.body.dataset.themeChoice = choice;
    document.body.dataset.themePalette = theme.id || "neon-lights";
    writeThemeChoice(choice);
    applyThemeTokens(tokens, resolved);
    document.querySelectorAll("[data-theme-choice]").forEach((button) => {
      button.classList.toggle("active", button.dataset.themeChoice === choice);
    });
    document.dispatchEvent(
      new CustomEvent("weebarr:theme-applied", {
        detail: {
          choice,
          resolved,
          theme,
        },
      }),
    );
  }

  function setThemeContext(context) {
    state.context = context || state.context;
    applyThemeChoice(readThemeChoice(), state.context);
  }

  function bindThemeButtons(scope = document) {
    scope.querySelectorAll("[data-theme-choice]").forEach((button) => {
      button.addEventListener("click", () => {
        applyThemeChoice(button.dataset.themeChoice || "dark");
      });
    });
  }

  function ensureTooltipLayer() {
    let layer = document.querySelector("#appTooltip");
    if (!layer) {
      layer = document.createElement("div");
      layer.id = "appTooltip";
      layer.className = "app-tooltip";
      layer.setAttribute("role", "tooltip");
      document.body.appendChild(layer);
    }
    return layer;
  }

  function tooltipAnchors() {
    return document.querySelectorAll(".tooltip-anchor[data-tooltip]");
  }

  function positionTooltip(layer, anchor) {
    const rect = anchor.getBoundingClientRect();
    layer.style.left = "0px";
    layer.style.top = "0px";
    const layerRect = layer.getBoundingClientRect();
    const viewportPadding = 16;
    const maxLeft = Math.max(
      viewportPadding,
      window.innerWidth - layerRect.width - viewportPadding,
    );
    const centeredLeft = rect.left + rect.width / 2 - layerRect.width / 2;
    const left = Math.min(Math.max(centeredLeft, viewportPadding), maxLeft);
    let top = rect.bottom + 10;
    let placement = "below";
    if (top + layerRect.height > window.innerHeight - viewportPadding) {
      top = Math.max(viewportPadding, rect.top - layerRect.height - 10);
      placement = "above";
    }
    layer.dataset.placement = placement;
    layer.style.left = `${Math.round(left)}px`;
    layer.style.top = `${Math.round(top)}px`;
  }

  function bindTooltips() {
    if (!document.body) return;
    document.documentElement.classList.add("js-tooltip-ready");
    const layer = ensureTooltipLayer();
    let activeAnchor = null;

    const showTooltip = (anchor) => {
      const text = anchor?.dataset?.tooltip?.trim();
      if (!text) return;
      activeAnchor = anchor;
      layer.textContent = text;
      layer.classList.add("visible");
      positionTooltip(layer, anchor);
    };

    const hideTooltip = () => {
      activeAnchor = null;
      layer.classList.remove("visible");
      layer.textContent = "";
      delete layer.dataset.placement;
    };

    document.addEventListener("mouseover", (event) => {
      const anchor = event.target.closest(".tooltip-anchor[data-tooltip]");
      if (!anchor) {
        if (!event.relatedTarget?.closest?.(".tooltip-anchor[data-tooltip]")) {
          hideTooltip();
        }
        return;
      }
      if (anchor !== activeAnchor) {
        showTooltip(anchor);
      } else {
        positionTooltip(layer, anchor);
      }
    });

    document.addEventListener("mouseout", (event) => {
      const anchor = event.target.closest(".tooltip-anchor[data-tooltip]");
      if (!anchor) return;
      if (event.relatedTarget?.closest?.(".tooltip-anchor[data-tooltip]") === anchor) {
        return;
      }
      hideTooltip();
    });

    document.addEventListener("focusin", (event) => {
      const anchor = event.target.closest(".tooltip-anchor[data-tooltip]");
      if (anchor) showTooltip(anchor);
    });

    document.addEventListener("focusout", (event) => {
      const anchor = event.target.closest(".tooltip-anchor[data-tooltip]");
      if (!anchor) return;
      if (event.relatedTarget?.closest?.(".tooltip-anchor[data-tooltip]") === anchor) {
        return;
      }
      hideTooltip();
    });

    window.addEventListener(
      "scroll",
      () => {
        if (activeAnchor) {
          positionTooltip(layer, activeAnchor);
        }
      },
      true,
    );
    window.addEventListener("resize", () => {
      if (activeAnchor) {
        positionTooltip(layer, activeAnchor);
      }
    });

    tooltipAnchors().forEach((anchor) => {
      if (!anchor.hasAttribute("tabindex")) {
        anchor.tabIndex = 0;
      }
    });
  }

  function bindMobileMenu() {
    const toggle = document.querySelector("[data-mobile-menu-toggle]");
    const drawer = document.querySelector("#mobileNavDrawer");
    const backdrop = document.querySelector("[data-mobile-menu-close]");
    const closeButton = document.querySelector("[data-mobile-menu-close-button]");
    const appBar = document.querySelector(".mobile-app-bar");
    const main = document.querySelector("main");
    if (!toggle || !drawer || !backdrop) return;

    const preference = document.querySelector("#rightNavigation");
    const syncPreference = () => {
      const enabled = localStorage.getItem(rightNavigationKey) === "true";
      document.body.classList.toggle("right-navigation", enabled);
      if (preference) preference.checked = enabled;
      window.WeebarrSideStrip?.update();
    };
    preference?.addEventListener("change", () => {
      localStorage.setItem(rightNavigationKey, String(preference.checked));
      syncPreference();
    });
    window.addEventListener("storage", (event) => {
      if (event.key === rightNavigationKey || event.key === null) syncPreference();
    });
    window.addEventListener("pageshow", syncPreference);
    syncPreference();

    const setOpen = (open) => {
      const wasOpen = document.body.classList.contains("mobile-nav-open");
      document.body.classList.toggle("mobile-nav-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      backdrop.hidden = !open;
      drawer.inert = mobileNavigation.matches && !open;
      if (appBar) appBar.inert = open;
      if (main) main.inert = open;
      if (open) {
        drawer.scrollTop = 0;
        closeButton?.focus({ preventScroll: true });
      } else if (wasOpen && mobileNavigation.matches) {
        toggle.focus({ preventScroll: true });
      }
    };

    setOpen(false);
    toggle.addEventListener("click", () => {
      setOpen(!document.body.classList.contains("mobile-nav-open"));
    });
    backdrop.addEventListener("click", () => setOpen(false));
    closeButton?.addEventListener("click", () => setOpen(false));
    drawer.querySelectorAll("a").forEach((link) => {
      link.addEventListener("click", () => setOpen(false));
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    });
    mobileNavigation.addEventListener("change", () => setOpen(false));
  }

  function bindMobileBrandBar() {
    const heroLogo = document.querySelector(".mobile-brand-wordmark");
    const appBar = document.querySelector(".mobile-app-bar");
    if (!appBar) return;

    if (!heroLogo) {
      document.body.classList.add("mobile-brand-compact");
      return;
    }

    let pending = false;
    const sync = () => {
      pending = false;
      if (!mobileNavigation.matches) {
        document.body.classList.remove("mobile-brand-compact");
        return;
      }
      const logoRect = heroLogo.getBoundingClientRect();
      const appBarHeight = appBar.getBoundingClientRect().height || 58;
      document.body.classList.toggle("mobile-brand-compact", logoRect.bottom <= appBarHeight + 2);
    };
    const schedule = () => {
      if (pending) return;
      pending = true;
      window.requestAnimationFrame(sync);
    };

    sync();
    window.addEventListener("scroll", schedule, { passive: true });
    window.addEventListener("resize", schedule);
    mobileNavigation.addEventListener("change", schedule);
  }

  async function bindVersionUpdateCard() {
    const card = document.querySelector("[data-version-update-card]");
    if (!card) return;

    const versionText = card.querySelector("[data-version-update-text]");
    try {
      const response = await fetch("/api/update-status", {
        headers: { Accept: "application/json" },
        credentials: "same-origin",
      });
      if (!response.ok) return;

      const payload = await response.json();
      if (!payload?.outdated || !payload?.latest_version) return;

      if (payload.upgrade_url) {
        card.href = payload.upgrade_url;
      }
      if (versionText) {
        versionText.textContent = `v${payload.latest_version}`;
      }
      card.hidden = false;
    } catch (_error) {
      // Ignore transient update-check issues and keep the sidebar quiet.
    }
  }

  function registerServiceWorker() {
    if (!("serviceWorker" in navigator) || !window.isSecureContext) return;
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/service-worker.js").catch(() => {});
    });
  }

  prefersLight.addEventListener("change", () => {
    if (readThemeChoice() === "system") {
      applyThemeChoice("system");
    }
  });

  window.WeebarrTheme = {
    activeTheme: () => activeTheme(state.context),
    applyThemeChoice,
    bindThemeButtons,
    readThemeChoice,
    resolveMode,
    setThemeContext,
  };

  if (document.body) {
    applyThemeChoice(readThemeChoice(), state.context);
    bindTooltips();
    bindMobileMenu();
    bindMobileBrandBar();
    bindVersionUpdateCard();
    registerServiceWorker();
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      applyThemeChoice(readThemeChoice(), state.context);
      bindTooltips();
      bindMobileMenu();
      bindMobileBrandBar();
      bindVersionUpdateCard();
      registerServiceWorker();
    });
  }
})();
