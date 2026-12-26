/* PrintCopy: save a printable copy of a one-file page.
   A Claude artifact page runs in a frame, where window.print() can't be counted on. This saves the page as it stands as
   a standalone HTML file through the downloads capability. The person opens the saved file, and it prints, or they press its button.
   The copy carries its pictures, what was typed or ticked, and drawings on a canvas. Scripts, frames and on... handlers
   are left out, and so is anything typed in a password box.
     claude.use("downloads").then(function (downloads) {       // null: this view can't save files, so hide the button
       button.onclick = function () {
         PrintCopy.save(downloads, {
           filename: "Edition-2026-12-13.html",
           strip: ".toolbar,.backdrop",        // selectors removed from the copy
           open: "details",                    // selectors set open (default: details)
           unfold: ".more",                    // selectors given height:auto and aria-hidden=false (folded text)
           rootAttrs: { "data-look": "day" },  // attributes set on <html> in the copy
           rootClass: "printcopy",             // classes on <html>, so the page's CSS can style the copy
           bodyRemove: "opened",               // classes taken off <body>
           ink: true,                          // words print dark on white (below). false: the page's own print
                                               // styles decide
           css: "",                            // CSS added last, for this page's own print rules
           button: "Print this page",          // the words on the copy's button, which never prints. false: no button
           autoPrint: 800                      // ms after the first opening before it prints by itself; 0: only the button
         }).then(saved, notSaved);
       };
     });
   With ink on, paper gets dark words, and the colours behind words are left out. Bars, dots and pictures with no words in
   them stay as the page has them: like any browser, the copy prints a CSS background only where the page sets
   print-color-adjust: exact. A bar with its label inside it loses the bar. Words over a picture get a white edge. A
   drawing on a canvas, and an SVG's shapes, keep their own colours, so draw them to be seen on white too.
   The promise is the capability's own. Call save from the click itself.
   PrintCopy.copyHtml(options) gives a promise of the file's text. */
var PrintCopy = (function () {
  "use strict";
  /* the copy opens like the page and prints soon after, so on paper everything that fades in is already there */
  var STILL = "@media print{*,*::before,*::after{animation-duration:0s!important;animation-delay:0s!important;transition:none!important}}";
  /* a :not() here also lifts a rule over the one that takes backgrounds away */
  var INK = "@media print{" +
    ":root{color-scheme:light!important}html,body{height:auto!important;overflow:visible!important}" +
    "*,*::before,*::after{color:#111!important;-webkit-text-fill-color:#111!important;box-shadow:none!important;text-shadow:none!important}" +
    "[data-print-over]{-webkit-text-stroke:max(3px,.16em) #fff!important;paint-order:stroke!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}" +
    "svg text,svg tspan{fill:#111!important;stroke:#fff!important;stroke-width:.2em!important;paint-order:stroke!important}" +
    ":not([data-print-shape]),:not([data-print-before])::before,:not([data-print-after])::after{background:none!important;border-color:#888!important}" +
    "[data-print-mask]{background:#111!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}" +
    "input:not([data-print-shape]),textarea:not([hidden]),select:not([hidden]){border:1px solid #888!important;background:#fff!important;-webkit-print-color-adjust:exact;print-color-adjust:exact}" +
    "input[type=checkbox],input[type=radio]{-webkit-appearance:auto!important;appearance:auto!important;background:none!important}" +
    "textarea{field-sizing:content;min-width:12em;min-height:3em}}";
  var BAR = ".print-copy-bar{position:fixed;top:12px;right:12px;z-index:2147483647}" +
    ".print-copy-bar button{min-height:44px;padding:0 18px;border:1px solid #111;border-radius:8px;background:#fff;color:#111;font:600 16px system-ui,sans-serif;cursor:pointer}" +
    "@media print{.print-copy-bar{display:none!important}}";
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }
  function words(s) { return String(s || "").split(/\s+/).filter(Boolean); }
  function add(parent, tag, text) { var n = document.createElement(tag); n.textContent = text; parent.appendChild(n); return n; }

  /* a shape is drawn by its background and holds no words: a bar, a dot, a picture. Paper keeps it as the page has it */
  function holdsWords(n) {
    if (/^(HTML|BODY|TEXTAREA|SELECT)$/i.test(n.tagName)) return true;
    if (/^INPUT$/i.test(n.tagName)) return !/^(checkbox|radio|range|color|image)$/i.test(n.type);
    if (/^(PROGRESS|METER)$/i.test(n.tagName)) return false;
    return !!(n.textContent.trim() || n.querySelector("input,textarea,select"));
  }
  /* a layer over most of something with words is their backdrop, and goes with the other colours behind words. A low one
     may be a bar, so it stays, unless it is the ::before or ::after of the words themselves */
  function isBackdrop(cs, w, h, holder, least) {
    var page = cs.position === "fixed" || !holder || holder === document.body;
    if (!/^(absolute|fixed)$/.test(cs.position) || h < least) return false;
    return w * h * 2 > (page ? window.innerWidth * window.innerHeight : holder.offsetWidth * holder.offsetHeight) && (page || holdsWords(holder));
  }
  function clear(cs) { return cs.backgroundImage === "none" && /^(transparent|rgba\(.*, 0\))$/.test(cs.backgroundColor); }
  /* a see-through layer of the words' own is a sheen or a scrim. A browser that leaves out backgrounds paints white in its
     place, which would blank the words under it. A dot or a line is too small for that, and an arrow made of borders has
     no background */
  function isVeil(cs, holder) {
    return /^(absolute|fixed)$/.test(cs.position) && Math.min(parseFloat(cs.width), parseFloat(cs.height)) > 12 && holdsWords(holder) && !clear(cs) &&
      !/url\(/.test(cs.backgroundImage) && /rgba\(|\/ [\d.]+\)/.test(cs.backgroundImage === "none" ? cs.backgroundColor : cs.backgroundImage);
  }
  function markShapes(from, to, cs) {
    if (!holdsWords(from) && !isBackdrop(cs, from.offsetWidth, from.offsetHeight, from.offsetParent, 100)) to.setAttribute("data-print-shape", "");
    ["before", "after"].forEach(function (part) {
      var ps = window.getComputedStyle(from, "::" + part);
      if (/^(""|'')$/.test(ps.content) && !isVeil(ps, from) && !isBackdrop(ps, parseFloat(ps.width), parseFloat(ps.height), from, 0)) to.setAttribute("data-print-" + part, "");
    });
  }

  /* words over a picture, or over a shape that stays, are marked to get a white edge: unseen on white paper. It is an
     outline drawn behind the letters, because a PDF writes the words again for every text shadow */
  function markOver(from, to) {
    var under = [];
    function meets(a) {
      return under.some(function (b) { return Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2; });
    }
    function wordsIn(n) {   // where its own words are
      var range = document.createRange(), all = [];
      if (document.body.contains(n)) each(n.childNodes, function (t) {
        if (t.nodeType !== 3 || !t.data.trim()) return;
        range.selectNodeContents(t);
        all.push.apply(all, range.getClientRects());
      });
      return all;
    }
    each(from, function (n, i) {
      var there = /^(IMG|VIDEO|CANVAS|SVG)$/i.test(n.tagName) || (to[i].hasAttribute("data-print-shape") && !clear(window.getComputedStyle(n)));
      ["before", "after"].forEach(function (part) {
        var ps = !there && to[i].hasAttribute("data-print-" + part) && window.getComputedStyle(n, "::" + part);
        there = there || (ps && /^(absolute|fixed)$/.test(ps.position) && !clear(ps));   // its own place can't be asked for
      });
      if (there) under.push(n.getBoundingClientRect());
    });
    if (under.length) each(from, function (n, i) {
      var written = ["before", "after"].some(function (part) { return !/^(none|normal|""|'')$/.test(window.getComputedStyle(n, "::" + part).content); });
      if (document.body.contains(n) && (written && meets(n.getBoundingClientRect()) || wordsIn(n).some(meets))) to[i].setAttribute("data-print-over", "");
    });
  }

  /* what a clone leaves behind: typed words, ticks, choices and canvas drawings. Also marks the shapes, and art that is
     a tinted mask, for the print rules above, and drops whatever could run */
  function carry(from, to) {
    var tag = from.tagName.toUpperCase(), type, im, cs, box, room, i, a;
    for (i = to.attributes.length - 1; i >= 0; i--) {
      a = to.attributes[i];
      if (/^on/i.test(a.name) || /^\s*javascript:/i.test(a.value)) to.removeAttribute(a.name);
    }
    if (!document.body.contains(from)) return;
    if (tag === "INPUT") {
      type = String(from.type).toLowerCase();
      if (type === "password") to.removeAttribute("value");
      else if (type === "checkbox" || type === "radio") { if (from.checked) to.setAttribute("checked", ""); else to.removeAttribute("checked"); }
      else if (type !== "file") to.setAttribute("value", from.value);
    } else if (tag === "TEXTAREA") to.textContent = (from.value.charAt(0) === "\n" ? "\n" : "") + from.value;
    else if (tag === "OPTION") { if (from.selected) to.setAttribute("selected", ""); else to.removeAttribute("selected"); }
    cs = window.getComputedStyle(from);
    markShapes(from, to, cs);
    /* a fade at the edge of a list is a mask too, but not a picture */
    if (to.hasAttribute("data-print-shape") && cs.backgroundImage === "none" && /url\(/.test(cs.maskImage || cs.webkitMaskImage || "")) to.setAttribute("data-print-mask", "");
    if (tag === "CANVAS") {
      im = document.createElement("img");
      each(to.attributes, function (b) { im.setAttribute(b.name, b.value); });
      if (!im.hasAttribute("alt")) im.setAttribute("alt", from.textContent.trim());
      try { im.setAttribute("src", from.toDataURL()); } catch (e) { return; }   // it holds a picture from another site
      /* the page's rules for "canvas" don't reach a picture, so it brings its shape along, as a share of its column */
      box = window.getComputedStyle(from.parentNode); room = from.parentNode.clientWidth - parseFloat(box.paddingLeft) - parseFloat(box.paddingRight);
      im.style.display = cs.display; im.style.height = "auto";
      if (from.offsetHeight && room > 0) {
        im.style.width = Math.round(from.offsetWidth / room * 1e4) / 100 + "%";
        im.style.aspectRatio = from.offsetWidth + " / " + from.offsetHeight;
      }
      to.parentNode.replaceChild(im, to);
    }
  }
  /* the loader's own style blocks list every open picture: keep the ones this page's styles name */
  function pruneArt(doc) {
    var css = "", used = {};
    if (doc.querySelector('link[rel~="stylesheet"]')) return;
    each(doc.querySelectorAll("style:not([data-art])"), function (s) { css += s.textContent; });
    each(doc.querySelectorAll('[style*="--a-"]'), function (n) { css += n.getAttribute("style"); });
    (css.match(/--a-[\w-]+/g) || []).forEach(function (n) { used[n] = 1; });
    each(doc.querySelectorAll("style[data-art]"), function (s) {
      s.textContent = s.textContent.replace(/(--a-[\w-]+):url\("[^"]*"\);/g, function (all, name) { return used[name] ? all : ""; });
    });
  }
  function build(o) {
    var live = document.documentElement, doc = live.cloneNode(true), from = live.querySelectorAll("*"), to = doc.querySelectorAll("*");
    var head = doc.querySelector("head"), body = doc.querySelector("body"), wait = o.autoPrint == null ? 800 : +o.autoPrint || 0, label = o.button == null ? "Print this page" : o.button, meta, bar, btn;
    each(from, function (n, i) { carry(n, to[i]); });
    carry(live, doc);
    if (o.ink !== false) markOver(from, to);
    each(doc.querySelectorAll("script,iframe,frame,object,embed,meta[charset],meta[http-equiv=refresh i],meta[http-equiv=content-type i]" + (o.strip ? "," + o.strip : "")), function (n) { n.remove(); });
    if (o.unfold) each(doc.querySelectorAll(o.unfold), function (m) { m.style.height = "auto"; m.setAttribute("aria-hidden", "false"); });
    if (o.open !== "" && o.open !== false) each(doc.querySelectorAll(o.open || "details"), function (d) { d.setAttribute("open", ""); });
    Object.keys(o.rootAttrs || {}).forEach(function (k) { doc.setAttribute(k, o.rootAttrs[k]); });
    words(o.rootClass).forEach(function (c) { doc.classList.add(c); });
    words(o.bodyRemove).forEach(function (c) { body.classList.remove(c); });
    pruneArt(doc);
    meta = document.createElement("meta"); meta.setAttribute("charset", "utf-8");
    head.insertBefore(meta, head.firstChild);
    add(head, "style", STILL);
    if (o.ink !== false) add(head, "style", INK);
    if (o.css) add(head, "style", o.css);
    if (label) {
      add(head, "style", BAR);
      bar = add(body, "div", ""); bar.className = "print-copy-bar";
      btn = add(bar, "button", label); btn.setAttribute("type", "button");
    }
    /* the copy's only script: the button, and printing by itself the first time it is opened */
    add(body, "script", "(function(){var b=document.querySelector('.print-copy-bar button'),k='print-copy-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 8) + "',w=" + wait + ",seen;" +
      "if(b)b.addEventListener('click',function(){window.print()});if(!w)return;" +
      "try{seen=localStorage.getItem(k);localStorage.setItem(k,'1')}catch(e){}" +
      "if(!seen)window.addEventListener('load',function(){setTimeout(function(){window.print()},w)})})()");
    return "<!DOCTYPE html>\n" + doc.outerHTML;
  }

  function read(blob) {
    return new Promise(function (res) {
      var r = new FileReader();
      r.onload = function () { res(r.result); };
      r.onerror = function () { res(null); };
      r.readAsDataURL(blob);
    });
  }
  /* a blob: address works only while the page is open, so the copy gets the picture itself */
  function toData(url) {
    var kit = window.Assets && window.Assets.data ? window.Assets.data(url) : Promise.resolve(null);
    return kit.then(function (d) { return d || fetch(url).then(function (r) { return r.blob(); }).then(read); }).catch(function () { return null; });
  }
  function copyHtml(o) {
    return new Promise(function (res) {
      if (window.Assets && window.Assets.ready) window.Assets.ready("core", res); else res();
    }).then(function () {
      var html = build(o || {}), urls = {};
      (html.match(/blob:[^\s"'()<>&\\]+/g) || []).forEach(function (u) { urls[u] = 1; });
      return Promise.all(Object.keys(urls).map(function (u) { return toData(u).then(function (d) { urls[u] = d; }); })).then(function () {
        var lost = Object.keys(urls).filter(function (u) { return !urls[u]; }).length;
        if (lost && window.console && console.warn) console.warn("PrintCopy: " + lost + " picture(s) could not be read, so the copy is without them");
        return html.replace(/blob:[^\s"'()<>&\\]+/g, function (u) { return urls[u] || u; });
      });
    });
  }
  function save(downloads, o) {
    var name = (o && o.filename) || "page.html";
    return Promise.resolve(downloads).then(function (dl) {
      if (!dl) return Promise.reject({ code: "no_downloads", message: "this view can't save files" });
      return copyHtml(o).then(function (html) {
        return dl.save({ filename: name.replace(/\.html?$/i, "") + ".html", data: new Blob([html], { type: "text/html" }) });
      });
    });
  }
  return { copyHtml: copyHtml, save: save };
})();
