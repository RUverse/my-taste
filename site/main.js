"use strict";

(() => {
  const body = document.body;
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)");

  // Seeded generators keep the layout the same on every visit. The tops have their own, so
  // tuning them never moves the bands sideways.
  const seeded = (start) => {
    let seed = start;
    return () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };
  const random = seeded(20261005);
  const between = (min, max) => min + (max - min) * random();
  const tops = seeded(1005);

  // Every rectangle hangs from just under the top bar with a slanted top edge, like a curtain:
  // --dy moves the edge up or down, --sl and --sr drop its left and right corners.
  const slant = (el) => {
    const pick = (min, max) => `${Math.round(min + (max - min) * tops())}px`;
    el.style.setProperty("--dy", pick(-8, 14));
    el.style.setProperty("--sl", pick(0, 28));
    el.style.setProperty("--sr", pick(0, 28));
  };

  // Everything the cursor can nudge: { el, edge(), offset, target }.
  const movers = [];

  // Bands: semi-transparent strips that overlap into a banding pattern.
  const backLayer = document.querySelector(".bands");
  const frontLayer = document.querySelector(".bands-front");
  const bands = [];
  const addBand = (x, width, alpha, gap) => {
    const el = document.createElement("div");
    el.className = gap ? "band is-gap" : "band";
    el.style.setProperty("--x", `${Math.round(x)}px`);
    el.style.setProperty("--w", `${Math.round(width)}px`);
    el.style.setProperty("--a", alpha.toFixed(3));
    slant(el);
    backLayer.append(el);
    bands.push({ el, gap, center: x + width / 2 });
    movers.push({
      el,
      // Both layers start at the same left edge.
      edge: () => backLayer.offsetLeft + el.offsetLeft + el.offsetWidth / 2,
      offset: 0,
      target: 0,
    });
  };
  // Sizes are in pixels so phones get the same rectangles as desktops, only fewer of them.
  // One band per slot keeps them spread out; the jitter makes them overlap.
  const SPAN = 3840;
  for (let x = 0; x < SPAN; x += 120) {
    addBand(x + between(-45, 45), between(80, 260), between(0.03, 0.08), false);
  }
  for (let x = 40; x < SPAN; x += 300) {
    addBand(x + between(0, 200), between(3, 45), between(0.5, 0.85), true);
  }

  // Every band crossing the hero sits in front of it except the few nearest its middle, so the
  // hero reads as standing among them. The thin gaps stay behind; in front they cut the letters.
  const hero = document.querySelector(".hero");
  const layerBands = () => {
    // offsetLeft ignores the hero's transform, so this is its home position even on a page.
    const middle = hero.offsetLeft + hero.offsetWidth / 2 - backLayer.offsetLeft;
    const keepBehind = hero.offsetWidth * 0.17;
    for (const band of bands) {
      const front = !band.gap && Math.abs(band.center - middle) > keepBehind;
      const layer = front ? frontLayer : backLayer;
      if (band.el.parentElement !== layer) layer.append(band.el);
    }
  };
  layerBands();
  window.addEventListener("resize", layerBands);


  // Curtain panels: offset from the curtain's edge (px), shade, opacity, and stagger.
  const curtain = document.querySelector(".curtain");
  const panels = [
    [0, 2, 0.55],
    [36, 1, 0.8],
    [72, 3, 0.88],
    [150, 1, 0.6],
    [250, 4, 0.55],
    [370, 2, 0.5],
    [500, 3, 0.55],
    [660, 4, 0.45],
  ];
  panels.forEach(([offset, shade, alpha], index) => {
    const el = document.createElement("div");
    el.className = "panel";
    el.style.setProperty("--o", `${offset}px`);
    el.style.setProperty("--open-delay", `${index * 0.03}s`);
    el.style.setProperty("--close-delay", `${(panels.length - index) * 0.02}s`);
    const fill = document.createElement("span");
    fill.style.setProperty("--shade", `var(--shade-${shade})`);
    fill.style.setProperty("--a", String(alpha));
    slant(fill);
    el.append(fill);
    // The solid sheet behind the page comes last, on top of the panels.
    curtain.insertBefore(el, curtain.querySelector(".sheet"));
    // Panels slide in and out, so their edge is read where it is now. Only the inner fill
    // takes the cursor's push, so the outer box's position is unaffected by it.
    movers.push({ el: fill, edge: () => el.getBoundingClientRect().left, live: true, offset: 0, target: 0 });
  });

  // The cursor pushes the closest rectangles a little to either side.
  const RADIUS = 150;
  const MAX_PUSH = 22;
  let edges = [];
  let frame = 0;
  const measure = () => {
    edges = movers.map((mover) => mover.edge());
  };
  const measureLive = () => {
    movers.forEach((mover, index) => {
      if (mover.live) edges[index] = mover.edge();
    });
  };
  const step = () => {
    let moving = false;
    for (const mover of movers) {
      const delta = mover.target - mover.offset;
      if (Math.abs(delta) > 0.05) {
        mover.offset += delta * 0.12;
        moving = true;
      } else {
        mover.offset = mover.target;
      }
      mover.el.style.transform = mover.offset ? `translate3d(${mover.offset.toFixed(2)}px,0,0)` : "";
    }
    frame = moving ? requestAnimationFrame(step) : 0;
  };
  const aim = (x) => {
    movers.forEach((mover, index) => {
      if (x === null) {
        mover.target = 0;
        return;
      }
      const u = (edges[index] - x) / RADIUS;
      // u·e^(−u²) peaks at u ≈ 0.707 with 0.429, and passes smoothly through 0 at the cursor.
      mover.target = (MAX_PUSH / 0.429) * u * Math.exp(-u * u);
    });
    if (!frame) frame = requestAnimationFrame(step);
  };
  const onPointer = (event) => {
    if (reduceMotion.matches || event.pointerType === "touch") return;
    measureLive();
    aim(event.clientX);
  };
  measure();
  window.addEventListener("resize", measure);
  document.addEventListener("pointermove", onPointer, { passive: true });
  document.documentElement.addEventListener("pointerleave", () => aim(null));
  reduceMotion.addEventListener("change", () => aim(null));

  // Pages: the hash names the open page, or a section inside one; an empty hash is the home view.
  const pages = new Map([...document.querySelectorAll(".page")].map((page) => [page.id, page]));
  const pageLinks = document.querySelectorAll("a[data-page]");
  const scroller = document.querySelector(".pages");
  const mini = document.querySelector(".mini");
  // The pages are a stack in the order of the menu: each lies on top of those to its left.
  const order = [...new Set([...document.querySelectorAll(".nav a[data-page]")].map((link) => link.dataset.page))];
  // Addresses from before the pages were renamed.
  const MOVED = { "media-server": "watch", "share-collections": "taste-collections", login: "sign-in" };
  let current = null;

  // The open page's sections, listed under the small logo.
  const index = document.querySelector(".index");
  const indexList = index.querySelector("ol");
  let marks = [];
  let spyFrame = 0;
  const topOf = (section) => section.closest(".page").offsetTop + section.offsetTop;
  const spy = () => {
    spyFrame = 0;
    // A section is the current one once its top is above the upper third of the window.
    const line = scroller.scrollTop + scroller.clientHeight * 0.35;
    let on = null;
    for (const mark of marks) {
      if (topOf(mark.section) <= line) on = mark;
    }
    for (const mark of marks) {
      if (mark === on) mark.link.setAttribute("aria-current", "true");
      else mark.link.removeAttribute("aria-current");
    }
  };
  const buildIndex = (page) => {
    marks = [];
    indexList.replaceChildren();
    if (page) {
      for (const section of page.querySelectorAll("[data-index]")) {
        const link = document.createElement("a");
        link.href = `#${section.id}`;
        link.textContent = section.dataset.index;
        const item = document.createElement("li");
        item.append(link);
        indexList.append(item);
        marks.push({ section, link });
      }
    }
    index.hidden = marks.length === 0;
    index.inert = marks.length === 0;
    spy();
  };
  scroller.addEventListener(
    "scroll",
    () => {
      if (!spyFrame) spyFrame = requestAnimationFrame(spy);
    },
    { passive: true },
  );
  window.addEventListener("resize", spy);
  const scrollToSection = (section, smooth) => {
    // Leave the section's own top padding above the heading, less a little air.
    const pad = parseFloat(getComputedStyle(section).paddingTop) || 0;
    scroller.scrollTo({
      top: topOf(section) + Math.max(0, pad - 56),
      behavior: smooth && !reduceMotion.matches ? "smooth" : "auto",
    });
  };

  // What a hash points at: a page, and perhaps a section of it.
  const resolve = (hash) => {
    const id = MOVED[hash] || hash;
    if (!id) return { page: null, section: null };
    if (pages.has(id)) return { page: id, section: null };
    const target = document.getElementById(id);
    const page = target && target.closest(".page");
    return page && target.hasAttribute("data-index") ? { page: page.id, section: target } : { page: null, section: null };
  };

  const show = (id, { focus = true, section = null } = {}) => {
    const next = pages.has(id) ? id : null;
    if (next === current) {
      if (section) scrollToSection(section, true);
      return;
    }
    body.classList.toggle("is-page", next !== null);
    // From the home view the page rides in with the sheet. Between pages, one further right in
    // the menu slides in over the page being left; one further left is uncovered as the page
    // being left slides away.
    body.classList.toggle("is-arriving", current === null && next !== null);
    const back = current !== null && next !== null && order.indexOf(next) < order.indexOf(current);
    // Read before any class changes: reading layout part-way through them would make the
    // browser apply a half-changed page, and the slide would be skipped.
    const scrolled = scroller.scrollTop;
    pages.forEach((page, key) => {
      if (key === next && page.classList.contains("is-leaving")) {
        // Reopened while still on its way out: render it afresh, so it starts from its place
        // in the stack.
        window.clearTimeout(page.leaving);
        page.classList.remove("is-leaving", "is-above");
        page.style.removeProperty("--left-at");
        page.style.display = "none";
        void page.offsetWidth;
        page.style.removeProperty("display");
      } else if (key === current && key !== next) {
        // The page being left stays rendered until it is out of sight: covered by the next
        // one, slid off it, or gone with the sheet. Between pages the scroller goes back to
        // the top at once, so the page being left is held where it was.
        page.classList.remove("is-active", "is-below");
        page.classList.add("is-leaving");
        page.classList.toggle("is-above", back);
        page.style.setProperty("--left-at", next ? `${-scrolled}px` : "0px");
        window.clearTimeout(page.leaving);
        page.leaving = window.setTimeout(() => {
          page.classList.remove("is-leaving", "is-above");
          page.style.removeProperty("--left-at");
        }, 800);
      }
      page.classList.toggle("is-below", key === next && back);
      page.classList.toggle("is-active", key === next);
      page.inert = key !== next;
    });
    pageLinks.forEach((link) => {
      if (link.closest(".nav") && link.dataset.page === next) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    // Only one logo is ever reachable: the hero at home, the small one on a page.
    hero.inert = next !== null;
    mini.inert = next === null;
    const wasOpen = current !== null;
    current = next;
    // Going home, the page keeps its place while it slides away; the next one starts at the top.
    if (next) scroller.scrollTop = 0;
    buildIndex(next ? pages.get(next) : null);
    if (section) scrollToSection(section, false);
    if (focus && next) {
      (section || pages.get(next).querySelector("h2")).focus({ preventScroll: true });
    } else if (focus && wasOpen) {
      // The hero is still covered for a moment; focus it once the curtain has moved.
      requestAnimationFrame(() => document.querySelector(".mark-link").focus({ preventScroll: true }));
    }
    // The fixed layers never scroll the document, but the browser's jump to the anchor may.
    window.scrollTo(0, 0);
  };

  const fromHash = () => resolve(decodeURIComponent(window.location.hash.slice(1)));
  const open = (options) => {
    const { page, section } = fromHash();
    if (section) section.tabIndex = -1;
    show(page, { ...options, section });
  };
  window.addEventListener("hashchange", () => open());
  // Page links update the URL themselves: following the anchor would scroll the target
  // section into view, starting the page halfway down.
  document.addEventListener("click", (event) => {
    const link = event.target.closest("a[data-page], .mark-link, .mini, .index a");
    if (!link || event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (link.closest(".index")) {
      const mark = marks.find((entry) => entry.link === link);
      window.history.replaceState(null, "", link.hash);
      scrollToSection(mark.section, true);
      // Focusable only from here, so a keyboard or screen reader continues from the section.
      mark.section.tabIndex = -1;
      mark.section.focus({ preventScroll: true });
      return;
    }
    const id = link.dataset.page || null;
    if (id === current) {
      scroller.scrollTo({ top: 0, behavior: reduceMotion.matches ? "auto" : "smooth" });
      return;
    }
    window.history.pushState(null, "", id ? `#${id}` : window.location.pathname + window.location.search);
    show(id);
  });
  // Back and Forward also scroll to the section; reset that once the browser has done it.
  window.history.scrollRestoration = "manual";
  window.addEventListener("popstate", () => {
    const { page, section } = fromHash();
    show(page, { section });
    requestAnimationFrame(() => {
      if (section) scrollToSection(section, false);
      else scroller.scrollTop = 0;
    });
  });
  const goHome = () => {
    if (!current) return;
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    show(null);
  };
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") goHome();
  });
  // The browser scrolls a linked page's section into view once the document loads; undo it.
  window.addEventListener(
    "load",
    () => {
      const { section } = fromHash();
      if (section) scrollToSection(section, false);
      else scroller.scrollTop = 0;
      window.scrollTo(0, 0);
    },
    { once: true },
  );

  // Waitlist: the form on the Sign in page posts JSON to the hub, which keeps the list.
  const form = document.querySelector(".waitlist-form");
  const done = document.querySelector(".waitlist-done");
  const status = form.querySelector(".waitlist-status");
  const submit = form.querySelector('[type="submit"]');
  const say = (message, tone = "") => {
    status.textContent = message;
    status.dataset.tone = tone;
  };
  form.addEventListener("input", (event) => {
    event.target.removeAttribute("aria-invalid");
    say("");
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const fields = form.elements;
    for (const field of [fields.email, fields.audience]) {
      if (!field.checkValidity()) {
        field.setAttribute("aria-invalid", "true");
        say(field.name === "email" ? "Enter a valid email address." : "Choose who MyTaste is for.", "error");
        field.focus();
        return;
      }
    }
    const data = new FormData(form);
    say("");
    submit.disabled = true;
    submit.textContent = "Joining…";
    try {
      const response = await fetch(form.action, {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify({
          email: data.get("email"),
          audience: data.get("audience"),
          interests: data.getAll("interests"),
          website: data.get("website"),
        }),
      });
      const reply = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(reply.error || "Something went wrong. Try again in a moment.");
      form.reset();
      form.hidden = true;
      done.hidden = false;
      done.querySelector("h3").focus();
    } catch (error) {
      say(error instanceof TypeError ? "Couldn't reach MyTaste. Check your connection and try again." : error.message, "error");
    } finally {
      submit.disabled = false;
      submit.textContent = "Join the waitlist";
    }
  });

  // Open a linked page without animating the curtain in.
  body.classList.add("no-anim");
  open({ focus: false });
  requestAnimationFrame(() => requestAnimationFrame(() => body.classList.remove("no-anim")));
})();
