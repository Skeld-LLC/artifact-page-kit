/* ==========================================================================
   Pictures live inside this page, not beside it, because not every Claude app
   serves a page's side files. They sit in "art packs" at the end of the
   document (pagekit.packs_html writes them) and are handed out here by name.
     <img data-a="i_home">                     gets its picture as soon as its pack is open
     background: #222 var(--a-tx_grain, none)  the same pictures, for CSS. Keep the "none":
                                               without it the browser drops the whole line
                                               until the picture is there
     Assets.ready("scene", function (state) {}) runs once "core" and "scene" are both done.
                                               It always runs. state is "ok", "bad" (the pack
                                               is damaged) or "none" (the page has no such pack)
     Assets.status("i_home")                   "ready", "loading" (its pack is on its way), "closed"
                                               (nobody has asked for its pack) or "missing"
     Assets.img("i_home")                      a promise of a decoded picture, for a canvas
     Assets.data("i_home")                     a promise of its data: address, for a saved copy
   "core" opens by itself. Any other pack opens when a page asks for it with ready():
   until then its pictures stay blank. Each one opens the moment it has arrived,
   without waiting for the rest of the page. Change data-a on a picture and the new one
   is shown. A picture that is damaged, or that no pack has, is named once in the
   browser's console and listed in Assets.state().missing.
   ========================================================================== */
var Assets = (function () {
  "use strict";
  function map() { return Object.create(null); }
  var urls = map(), blobs = map(), raw = map(), imgs = map(), missing = map();   // by picture name
  var done = map(), wanted = map(), waiting = [], index = null;                  // by pack name
  var mode = "blob", proof = 0, proven = [];   // proof: 0 blob pictures not tried yet, 1 being tried, 2 settled
  var DOT = "UklGRhoAAABXRUJQVlA4TA0AAAAvAAAAEAcQERGIiP4HAA==";   // the smallest WebP there is
  var parsed = document.readyState !== "loading";
  wanted.core = 1;

  function report(name, why) {
    if (missing[name]) return;
    missing[name] = why;
    if (window.console && console.warn) console.warn("Assets: " + why);
  }
  function damaged(name) { report(name, 'the picture "' + name + '" is damaged'); }
  function toBlob(bin) {
    var n = bin.length, u = new Uint8Array(n), i;
    for (i = 0; i < n; i++) u[i] = bin.charCodeAt(i);
    return new Blob([u], { type: "image/webp" });
  }
  /* a picture's address, or "" when its text is damaged */
  function toUrl(name, b64) {
    var bin;
    if (mode === "blob") {
      try { bin = atob(b64); } catch (e) { damaged(name); return ""; }
      try { blobs[name] = toBlob(bin); return URL.createObjectURL(blobs[name]); } catch (e2) { mode = "data"; }
    }
    return "data:image/webp;base64," + b64;
  }
  function take(d) {
    var names = Object.keys(d).filter(function (k) {
      var u = toUrl(k, d[k]);
      if (!u) return false;
      urls[k] = u; delete missing[k];
      if (mode === "blob" && proof < 2) raw[k] = d[k];   // kept only until blob pictures are known to work
      return true;
    });
    if (!names.length) return;
    publish(names);
    probe();
  }
  function publish(names) {
    var css = "", st;
    names.forEach(function (k) { css += "--a-" + k + ':url("' + urls[k] + '");'; });
    st = document.createElement("style");
    st.setAttribute("data-art", "1");
    st.textContent = ":root{" + css + "}";
    document.head.appendChild(st);
    fill(document);
  }
  function set(im) {
    var name = im.getAttribute("data-a"), u = urls[name];
    if (u) { if (im.getAttribute("src") !== u) im.src = u; return; }
    if (!name || !parsed || status(name) !== "missing") return;
    report(name, 'no pack has a picture called "' + name + '"');
    /* the picture shown under its last name would be the wrong one */
    u = im.getAttribute("src");
    if (u && Object.keys(urls).some(function (k) { return urls[k] === u; })) im.removeAttribute("src");
  }
  function fill(root) {
    if (root.nodeType === 1 && root.tagName === "IMG" && root.hasAttribute("data-a")) { set(root); return; }
    if (!root.querySelectorAll) return;
    Array.prototype.forEach.call(root.querySelectorAll("img[data-a]"), set);
  }
  /* if this browser refuses blob pictures, fall back to plain data URIs once */
  function probe() {
    if (proof) return;
    if (mode === "data") { settle(); return; }
    proof = 1;
    var im = new Image();
    im.onload = function () { raw = map(); settle(); };
    im.onerror = function () {
      mode = "data"; imgs = map(); blobs = map();
      Array.prototype.forEach.call(document.querySelectorAll("style[data-art]"), function (s) { s.parentNode.removeChild(s); });
      Object.keys(raw).forEach(function (k) { urls[k] = toUrl(k, raw[k]); });
      raw = map();
      Array.prototype.forEach.call(document.querySelectorAll("img[data-a]"), function (i2) { i2.removeAttribute("src"); });
      publish(Object.keys(urls));
      settle();
    };
    try { im.src = URL.createObjectURL(toBlob(atob(DOT))); } catch (e) { im.onerror(); }
  }
  function settle() { var list = proven; proof = 2; proven = []; list.forEach(function (fn) { fn(); }); }
  /* a picture that didn't draw may only mean that this browser refuses blob pictures: wait until that is known */
  function onceProven(fn) { if (proof === 2) fn(); else proven.push(fn); }
  function decode(name, res) {
    var im = new Image(), u = urls[name];
    im.onload = function () { res(im); };
    im.onerror = function () {
      onceProven(function () { if (urls[name] !== u) decode(name, res); else { damaged(name); delete imgs[name]; res(null); } });
    };
    im.src = u;
  }
  document.addEventListener("error", function (e) {
    var im = e.target, name = im && im.tagName === "IMG" && im.getAttribute("data-a"), u = name && urls[name];
    if (u && im.getAttribute("src") === u) onceProven(function () { if (urls[name] === u) damaged(name); });
  }, true);

  /* a pack can be read once the browser is past it: something follows it, or the whole page is here */
  function text(pack) { var el = document.getElementById("pack-" + pack); return el && (parsed || el.nextSibling) ? el : null; }
  /* pack-index names every pack and its pictures, ahead of the packs themselves */
  function readIndex() {
    var el;
    if (index || !(el = text("index"))) return index;
    try { index = JSON.parse(el.textContent); } catch (e) { index = null; }
    return index;
  }
  function tryOpen(pack) {
    var el, d;
    if (done[pack]) return;
    if (!document.getElementById("pack-" + pack)) {
      if (parsed || (readIndex() && !Object.prototype.hasOwnProperty.call(index, pack))) done[pack] = "none";
      return;
    }
    if (!(el = text(pack))) return;
    try { d = JSON.parse(el.textContent); } catch (e) { d = null; }
    el.textContent = "";
    done[pack] = d && typeof d === "object" ? "ok" : "bad";
    if (done[pack] === "ok") take(d);
    else if (window.console && console.warn) console.warn('Assets: the art pack "' + pack + '" is damaged, so its pictures are missing');
  }
  function sweep() {
    var go;
    tryOpen("core");
    Object.keys(wanted).forEach(tryOpen);
    go = waiting.filter(function (w) { return done.core && done[w[0]]; });
    if (!go.length) return;
    waiting = waiting.filter(function (w) { return go.indexOf(w) < 0; });
    /* one part of the page failing must not stop the parts behind it: its error is thrown again on its own */
    go.forEach(function (w) { try { w[1](done[w[0]]); } catch (e) { setTimeout(function () { throw e; }, 0); } });
  }
  function unopened() {
    return Array.prototype.some.call(document.querySelectorAll('script[id^="pack-"]'), function (s) {
      var pack = s.id.slice(5);
      return pack !== "index" && !done[pack];
    });
  }
  function status(name) {
    var pack;
    if (urls[name]) return missing[name] ? "missing" : "ready";
    if (readIndex()) {
      for (pack in index) if (index[pack].indexOf(name) >= 0) return done[pack] ? "missing" : wanted[pack] ? "loading" : "closed";
      return "missing";
    }
    return !parsed ? "loading" : unopened() ? "closed" : "missing";
  }

  if (!parsed) document.addEventListener("DOMContentLoaded", function () { parsed = true; sweep(); fill(document); });
  else sweep();
  if (window.MutationObserver) new MutationObserver(function (ms) {
    var i, j, n;
    for (i = 0; i < ms.length; i++) {
      if (ms[i].type === "attributes") { fill(ms[i].target); continue; }
      for (j = 0; j < ms[i].addedNodes.length; j++) { n = ms[i].addedNodes[j]; if (n.nodeType === 1) fill(n); }
    }
    if (!parsed) sweep();
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ["data-a"] });

  return {
    ready: function (pack, fn) {
      wanted[pack] = 1;
      tryOpen("core"); tryOpen(pack);
      if (done.core && done[pack]) fn(done[pack]); else waiting.push([pack, fn]);
    },
    /* pictures carried as text inside a script join the same registry: name -> base64 WebP */
    add: take,
    has: function (name) { return !!urls[name]; },
    url: function (name) { return urls[name] || ""; },
    status: status,
    /* null when the picture isn't open or can't be decoded */
    img: function (name) {
      if (imgs[name]) return imgs[name];
      if (!urls[name]) return Promise.resolve(null);
      return (imgs[name] = new Promise(function (res) { decode(name, res); }));
    },
    /* takes a name or an address handed out before; null when it is neither */
    data: function (name) {
      if (!urls[name]) name = Object.keys(urls).filter(function (k) { return urls[k] === name; })[0];
      if (!name) return Promise.resolve(null);
      if (!blobs[name]) return Promise.resolve(urls[name]);
      return new Promise(function (res) {
        var r = new FileReader();
        r.onload = function () { res(r.result); };
        r.onerror = function () { res(null); };
        r.readAsDataURL(blobs[name]);
      });
    },
    fill: fill,
    state: function () { return { mode: mode, packs: done, count: Object.keys(urls).length, missing: Object.keys(missing) }; }
  };
})();
