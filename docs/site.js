/* VaverUI showcase — small progressive enhancements, no dependencies. */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ---------------------------------------------------------- reveal */
  var revealEls = Array.prototype.slice.call(document.querySelectorAll(".reveal"));
  if (!("IntersectionObserver" in window) || reduceMotion) {
    revealEls.forEach(function (el) { el.classList.add("in"); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.06 });
    revealEls.forEach(function (el) { io.observe(el); });
  }

  /* ------------------------------------------------------ nav spy */
  var navLinks = Array.prototype.slice.call(document.querySelectorAll(".nav-links a[href^='#']"));
  var sections = navLinks.map(function (a) {
    return document.querySelector(a.getAttribute("href"));
  });
  if ("IntersectionObserver" in window && sections.length) {
    var spy = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        var id = "#" + entry.target.id;
        navLinks.forEach(function (a) {
          a.classList.toggle("active", a.getAttribute("href") === id);
        });
      });
    }, { rootMargin: "-35% 0px -55% 0px", threshold: 0 });
    sections.forEach(function (s) { if (s) spy.observe(s); });
  }

  /* --------------------------------------------------------- copy */
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var target = document.querySelector(btn.getAttribute("data-copy"));
      if (!target) return;
      var text = target.textContent.replace(/\s+$/g, "");
      var old = btn.textContent;
      function done(ok) {
        btn.textContent = ok ? "tersalin ✓" : "gagal";
        window.setTimeout(function () { btn.textContent = old; }, 1600);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(false); });
      } else {
        try {
          var ta = document.createElement("textarea");
          ta.value = text;
          ta.style.position = "fixed";
          ta.style.opacity = "0";
          document.body.appendChild(ta);
          ta.select();
          document.execCommand("copy");
          document.body.removeChild(ta);
          done(true);
        } catch (err) {
          done(false);
        }
      }
    });
  });

  /* ----------------------------------------------------- lightbox */
  var items = Array.prototype.slice.call(document.querySelectorAll("img[data-lightbox]"));
  var box = document.getElementById("lightbox");
  if (!box || !items.length) return;
  var imgEl = document.getElementById("lb-img");
  var capEl = document.getElementById("lb-cap");
  var current = 0;
  var lastFocus = null;

  function render(i) {
    current = (i + items.length) % items.length;
    var el = items[current];
    imgEl.src = el.currentSrc || el.src;
    imgEl.alt = el.alt || "";
    capEl.textContent = el.getAttribute("data-caption") || el.alt || "";
  }

  function open(i) {
    lastFocus = document.activeElement;
    render(i);
    box.hidden = false;
    window.requestAnimationFrame(function () { box.classList.add("open"); });
    document.body.style.overflow = "hidden";
    box.querySelector("[data-lb-close]").focus();
  }

  function close() {
    box.classList.remove("open");
    document.body.style.overflow = "";
    window.setTimeout(function () {
      if (!box.classList.contains("open")) box.hidden = true;
    }, 200);
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }

  items.forEach(function (el, i) {
    el.style.cursor = "zoom-in";
    el.addEventListener("click", function () { open(i); });
    if (el.tagName === "IMG" && !el.closest("a, button")) {
      el.setAttribute("tabindex", "0");
      el.setAttribute("role", "button");
      el.addEventListener("keydown", function (ev) {
        if (ev.key === "Enter" || ev.key === " ") {
          ev.preventDefault();
          open(i);
        }
      });
    }
  });

  box.addEventListener("click", function (ev) {
    if (ev.target === box || ev.target.closest("[data-lb-close]")) {
      close();
      return;
    }
    if (ev.target.closest("[data-lb-prev]")) { render(current - 1); return; }
    if (ev.target.closest("[data-lb-next]")) { render(current + 1); return; }
  });

  document.addEventListener("keydown", function (ev) {
    if (box.hidden) return;
    if (ev.key === "Escape") { close(); }
    else if (ev.key === "ArrowLeft") { render(current - 1); }
    else if (ev.key === "ArrowRight") { render(current + 1); }
  });

  // Basic swipe support for touch screens.
  var touchX = null;
  box.addEventListener("touchstart", function (ev) {
    if (ev.touches.length === 1) touchX = ev.touches[0].clientX;
  }, { passive: true });
  box.addEventListener("touchend", function (ev) {
    if (touchX === null) return;
    var dx = ev.changedTouches[0].clientX - touchX;
    touchX = null;
    if (Math.abs(dx) > 48) render(current + (dx < 0 ? 1 : -1));
  }, { passive: true });
})();
