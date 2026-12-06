// The landing page: everything here is an enhancement. With no script the page still reads top to bottom
// (the inline script in <head> drops the `js` class again if this file never runs).
(function () {
  'use strict';
  window.__land = true;
  var doc = document;
  var still = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var $ = function (sel, root) { return (root || doc).querySelector(sel); };
  var $$ = function (sel, root) { return Array.prototype.slice.call((root || doc).querySelectorAll(sel)); };

  /* ---- the bar gets a background once the page moves under it ---- */
  var nav = $('[data-nav]');
  var stick = function () { nav.classList.toggle('is-stuck', window.scrollY > 8); };
  if (nav) { stick(); window.addEventListener('scroll', stick, { passive: true }); }

  /* ---- dots: one per ad in the comparison ---- */
  $$('[data-dots]').forEach(function (box) {
    var total = +box.dataset.total, red = +box.dataset.red || 0, yellow = +box.dataset.yellow || 0;
    var html = '';
    for (var i = 0; i < total; i++) {
      html += '<i class="' + (i < red ? 'r' : i < red + yellow ? 'y' : '') + '" style="--n:' + i + '"></i>';
    }
    box.innerHTML = html;
  });

  /* ---- things appear, and marks land, as they scroll into view ----
     Numbers do not count up: a number caught half-way is a wrong number. */
  var rise = $$('[data-rise]'), marks = $$('[data-marks]');
  function show(el) { el.classList.add('is-in'); }
  if (still || !('IntersectionObserver' in window)) {
    rise.forEach(function (el) { el.classList.add('is-in'); });
    marks.forEach(function (el) { el.classList.add('marks-in'); });
  } else {
    var seen = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        seen.unobserve(e.target);
        show(e.target);
      });
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    rise.forEach(function (el) { seen.observe(el); });
    var inked = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        inked.unobserve(e.target);
        e.target.classList.add('marks-in');
      });
    }, { rootMargin: '0px 0px -16% 0px', threshold: 0.5 });
    marks.forEach(function (el) { inked.observe(el); });
  }

  /* ---- the specimen: three recorded examples behind three tabs ---- */
  var spec = $('[data-spec]');
  if (spec) {
    var tabs = $$('[role="tab"]', spec), panels = $$('[role="tabpanel"]', spec), open = $('[data-open]', spec);
    var replay = function (panel) {
      // Restart the pen strokes so each example is marked in front of the visitor.
      $$('.m-fix, .m-ask, .m-add, .stamp__ring path, .stamp--ask, .spec__scrawl > span', panel).forEach(function (el) {
        el.style.animation = 'none';
        void el.getBoundingClientRect();
        el.style.animation = '';
      });
      // The arrow of the handwritten note is drawn again, after the mark it points at.
      $$('.draw [pathLength]', panel).forEach(function (el) {
        el.style.transition = 'none';
        el.style.strokeDashoffset = '1';
        void el.getBoundingClientRect();
        el.style.transition = '';
        el.style.strokeDashoffset = '';
      });
    };
    var select = function (id, focus) {
      tabs.forEach(function (tab) {
        var on = tab.dataset.tab === id;
        tab.classList.toggle('is-on', on);
        tab.setAttribute('aria-selected', on ? 'true' : 'false');
        tab.tabIndex = on ? 0 : -1;
        if (on && focus) tab.focus();
      });
      panels.forEach(function (panel) {
        var on = panel.dataset.panel === id;
        panel.classList.toggle('is-on', on);
        if (on && !still) replay(panel);
      });
      if (open) open.href = '/kontrol?ornek=' + id;
    };
    tabs.forEach(function (tab, i) {
      tab.addEventListener('click', function () { select(tab.dataset.tab); });
      tab.addEventListener('keydown', function (e) {
        var step = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        var to = e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : step ? (i + step + tabs.length) % tabs.length : -1;
        if (to < 0) return;
        e.preventDefault();
        select(tabs[to].dataset.tab, true);
      });
    });
    // /#ornek-sabun opens the page on that example.
    var wanted = panels.filter(function (p) { return '#' + p.id === location.hash; })[0];
    if (wanted) select(wanted.dataset.panel);
  }

  /* ---- the ribbon of photos drifts; the row is repeated so it never runs out ---- */
  var track = $('[data-ribbon]');
  if (track && !still) {
    var row = track.firstElementChild, width = row.getBoundingClientRect().width;
    if (width > 0) {
      var copies = Math.max(1, Math.ceil(window.innerWidth / width));
      for (var c = 0; c < copies; c++) {
        var copy = row.cloneNode(true);
        copy.setAttribute('aria-hidden', 'true');
        $$('img', copy).forEach(function (img) { img.alt = ''; });
        track.appendChild(copy);
      }
      track.style.setProperty('--shift', -width + 'px');
      track.style.setProperty('--t', Math.round(width / 26) + 's');
      track.classList.add('is-moving');
      // Anything that moves for more than a few seconds can be stopped.
      var line = $('.ribbon__line'), pause = doc.createElement('button');
      var icon = function (paused) {
        return paused ? '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.5v9l7.5-4.5z"/></svg>'
          : '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 1.5h2.6v9H2.5zM6.9 1.5h2.6v9H6.9z"/></svg>';
      };
      pause.type = 'button';
      pause.className = 'ribbon__pause';
      pause.setAttribute('aria-label', 'Fotoğraf şeridini durdur');
      pause.innerHTML = icon(false);
      pause.addEventListener('click', function () {
        var paused = track.classList.toggle('is-paused');
        pause.setAttribute('aria-label', paused ? 'Fotoğraf şeridini oynat' : 'Fotoğraf şeridini durdur');
        pause.innerHTML = icon(paused);
      });
      if (line) line.appendChild(pause);
    }
  }

  /* ---- where am I: the section link in the bar gets the highlighter ---- */
  var links = $$('.nav__links a');
  if (links.length && 'IntersectionObserver' in window) {
    var byId = {};
    links.forEach(function (a) { byId[a.getAttribute('href').slice(1)] = a; });
    var here = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        var a = byId[e.target.id];
        if (!a) return;
        if (e.isIntersecting) {
          links.forEach(function (l) { l.removeAttribute('aria-current'); });
          a.setAttribute('aria-current', 'true');
        } else if (a.getAttribute('aria-current')) {
          a.removeAttribute('aria-current');
        }
      });
    }, { rootMargin: '-45% 0px -50% 0px' });
    Object.keys(byId).forEach(function (id) { var s = doc.getElementById(id); if (s) here.observe(s); });
  }

  /* ---- offline fallback page ---- */
  if ('serviceWorker' in navigator && (location.protocol === 'https:' || location.hostname === 'localhost' || location.hostname === '127.0.0.1')) {
    window.addEventListener('load', function () { navigator.serviceWorker.register('/sw.js').catch(function () {}); });
  }
})();
