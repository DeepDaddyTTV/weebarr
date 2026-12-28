/*
 * Places the optional right-side navigation in the strip iPhone Duo reserves for
 * its status bar and camera when Weebarr runs as a Home Screen app.
 *
 * iOS exposes that strip in two ways. Some versions report it as a side safe-area
 * inset once the page opts in with viewport-fit=cover. Others hide it, lay the page
 * out beside it, and only release it when the page asks for the full display size.
 * Every other device, and Safari itself, keeps the original viewport.
 */
(function () {
  const viewport = document.querySelector('meta[name="viewport"]');
  if (!viewport || !navigator.standalone) return;

  const root = document.documentElement;
  const originalContent = viewport.content;
  const coverContent = `${originalContent}, viewport-fit=cover`;
  const preferenceKey = "weebarr-right-navigation";
  const hiddenStripKey = "weebarr-hidden-side-strip";

  const STRIP_WIDTH = 84;
  const MIN_STRIP_WIDTH = 64;
  // Vertical space iOS keeps for the clock, status icons, and camera.
  const OUTER_STATUS_HEIGHT = 169;
  const INNER_STATUS_HEIGHT = 119;
  const COVER_SETTLE_MS = 150;
  const CONFIRM_MS = 600;
  const RETRY_MS = 700;
  const MAX_ATTEMPTS = 2;
  const TAP_SLOP = 10;
  // Window sizes iOS uses when it hides the strip, and the full display behind them.
  const DISPLAYS = [
    { name: "outer", window: 382, width: 466, height: 678 },
    { name: "inner", window: 867, width: 951, height: 669 },
  ];

  let extended = null;
  let attempts = 0;
  let lastShape = "";
  let settleTimer = 0;
  let confirmTimer = 0;
  let coverSince = 0;

  const probe = document.createElement("div");
  probe.setAttribute("aria-hidden", "true");
  probe.style.cssText =
    "position:fixed;inset:0;visibility:hidden;pointer-events:none;box-sizing:border-box;" +
    "padding:env(safe-area-inset-top) env(safe-area-inset-right) " +
    "env(safe-area-inset-bottom) env(safe-area-inset-left)";
  root.append(probe);

  function isDuo() {
    const size = [screen.width, screen.height].sort((a, b) => a - b).join("x");
    return size === "466x678" || size === "669x951";
  }

  function windowWidth() {
    return Math.round(window.innerWidth * (window.visualViewport?.scale || 1));
  }

  function isLandscape() {
    return window.matchMedia("(orientation: landscape)").matches;
  }

  function displayFor(width) {
    if (width < 600 && isLandscape()) return null;
    return DISPLAYS.find((item) => width === item.window || width === item.width) || null;
  }

  // The same display counts as one shape whether or not the strip is included, so
  // taking the strip never looks like the phone being folded or rotated.
  function currentShape() {
    const width = windowWidth();
    return `${screen.width}:${displayFor(width)?.name || width}:${isLandscape()}`;
  }

  function setViewport(content) {
    if (viewport.content === content) return;
    viewport.content = content;
    if (content === coverContent) coverSince = Date.now();
  }

  function schedule(delay) {
    window.clearTimeout(settleTimer);
    settleTimer = window.setTimeout(update, delay);
  }

  function release() {
    extended = null;
    window.clearTimeout(confirmTimer);
  }

  function reservedSide() {
    const style = getComputedStyle(probe);
    const left = parseFloat(style.paddingLeft) || 0;
    const right = parseFloat(style.paddingRight) || 0;
    // A regular phone in landscape has matching insets. The strip is one sided.
    if (Math.max(left, right) < MIN_STRIP_WIDTH || Math.abs(left - right) < 44) return null;
    return left > right ? { side: "left", width: left } : { side: "right", width: right };
  }

  function currentStrip() {
    const reserved = reservedSide();
    if (reserved) return reserved;
    if (extended && probe.getBoundingClientRect().width >= extended.width - 1) {
      return { side: "right", width: STRIP_WIDTH };
    }
    return null;
  }

  function render(strip) {
    root.classList.toggle("side-strip-cover", viewport.content !== originalContent);
    root.classList.toggle("side-strip", Boolean(strip));
    root.classList.toggle("side-strip-left", strip?.side === "left");
    root.classList.toggle("side-strip-extended", Boolean(strip && extended));
    if (!strip) return;
    const outer = Math.max(window.innerWidth, window.innerHeight) <= 678;
    root.style.setProperty("--side-strip-width", `${strip.width}px`);
    root.style.setProperty(
      "--side-strip-status",
      `${outer ? OUTER_STATUS_HEIGHT : INNER_STATUS_HEIGHT}px`,
    );
  }

  function confirmExtension() {
    if (!extended) return;
    if (currentStrip()) {
      if (!reservedSide()) sessionStorage.setItem(hiddenStripKey, "true");
      return;
    }
    release();
    setViewport(coverContent);
    render(null);
    if (attempts < MAX_ATTEMPTS) schedule(RETRY_MS);
  }

  function extend(display) {
    extended = display;
    attempts += 1;
    setViewport(
      `width=${display.width}, height=${display.height}, initial-scale=1, viewport-fit=cover`,
    );
    window.clearTimeout(confirmTimer);
    confirmTimer = window.setTimeout(confirmExtension, CONFIRM_MS);
  }

  function update() {
    const enabled = localStorage.getItem(preferenceKey) === "true" && isDuo();
    // The inner display uses ordinary top and bottom bars when it is held upright.
    if (!enabled || (windowWidth() >= 600 && !isLandscape())) {
      release();
      attempts = 0;
      lastShape = "";
      setViewport(originalContent);
      render(null);
      return;
    }

    const shape = currentShape();
    if (shape !== lastShape) {
      lastShape = shape;
      attempts = 0;
      if (extended) {
        // Folding or rotating leaves a fixed viewport size behind. Measure again.
        release();
        setViewport(coverContent);
        render(null);
        schedule(COVER_SETTLE_MS);
        return;
      }
    }

    if (!extended) {
      setViewport(coverContent);
      const display = displayFor(windowWidth());
      if (display && windowWidth() === display.window && !reservedSide()) {
        const wait = sessionStorage.getItem(hiddenStripKey)
          ? 0
          : COVER_SETTLE_MS - (Date.now() - coverSince);
        if (wait > 0) {
          schedule(wait);
        } else if (attempts < MAX_ATTEMPTS) {
          extend(display);
        }
      }
    }
    render(currentStrip());
  }

  // iOS can draw the page in a strip it hides without delivering taps to the
  // controls there. Pass those taps on, and leave any that arrive normally alone.
  let tap = null;

  function railControlAt(x, y) {
    const rail = document.querySelector(".mobile-app-bar");
    if (!rail || rail.inert || document.querySelector(".connection-modal:not([hidden])")) {
      return null;
    }
    return (
      Array.from(rail.querySelectorAll("a, button")).find((control) => {
        const box = control.getBoundingClientRect();
        return (
          box.width > 0 && x >= box.left && x <= box.right && y >= box.top && y <= box.bottom
        );
      }) || null
    );
  }

  document.addEventListener(
    "touchstart",
    (event) => {
      tap = null;
      if (!root.classList.contains("side-strip-extended") || event.touches.length !== 1) return;
      const touch = event.touches[0];
      const control = railControlAt(touch.clientX, touch.clientY);
      if (!control || control.contains(event.target)) return;
      tap = { control, x: touch.clientX, y: touch.clientY };
    },
    { capture: true, passive: true },
  );
  document.addEventListener(
    "touchend",
    (event) => {
      const touch = event.changedTouches[0];
      const started = tap;
      tap = null;
      if (!started || !touch) return;
      if (Math.hypot(touch.clientX - started.x, touch.clientY - started.y) > TAP_SLOP) return;
      event.preventDefault();
      started.control.click();
    },
    { capture: true, passive: false },
  );
  document.addEventListener("touchcancel", () => (tap = null), { capture: true, passive: true });

  window.addEventListener(
    "scroll",
    () => {
      // The page has no sideways content, but iOS can still slide it by the strip.
      if (extended && window.scrollX) window.scrollTo(0, window.scrollY);
    },
    { passive: true },
  );

  const recheck = () => schedule(0);
  window.addEventListener("resize", recheck);
  window.addEventListener("orientationchange", recheck);
  window.visualViewport?.addEventListener("resize", recheck);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    attempts = 0;
    schedule(COVER_SETTLE_MS);
  });
  // A fold can settle after the last resize event, so watch the layout itself too.
  if ("ResizeObserver" in window) new ResizeObserver(recheck).observe(probe);

  window.WeebarrSideStrip = { update };
  update();
})();
