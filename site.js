// CARRY / CONSOLE switches. The hero device and the screens each have their own switch and saved choice.
// A saved CONSOLE is applied by the inline <head> script before first paint; this file syncs the buttons,
// saves new choices, and fades the layout change (instant when the visitor prefers reduced motion).
(function () {
  var KEYS = { hero: "melani-hero-mode", screens: "melani-screens-mode" };
  var TARGETS = { hero: ".hero-shot", screens: ".grid" };
  var FADE_MS = 350;      // matches the opacity transition in style.css
  var MAX_WAIT_MS = 700;  // longest we keep the area hidden waiting for the new image
  var root = document.documentElement;
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var turn = { hero: 0, screens: 0 };

  function current(scope) {
    return root.dataset[scope] === "console" ? "console" : "carry";
  }

  function apply(scope, mode) {
    if (mode === "console") root.dataset[scope] = "console";
    else delete root.dataset[scope];
  }

  function sync(scope, mode) {
    var buttons = document.querySelectorAll('.mode-switch[data-scope="' + scope + '"] [data-set-mode]');
    for (var i = 0; i < buttons.length; i++) {
      buttons[i].setAttribute("aria-pressed", String(buttons[i].getAttribute("data-set-mode") === mode));
    }
  }

  function setMode(scope, mode) {
    if (!KEYS[scope]) return;
    if (mode !== "console") mode = "carry";
    sync(scope, mode);
    try { localStorage.setItem(KEYS[scope], mode); } catch (e) { /* storage blocked: the switch still works */ }

    var target = document.querySelector(TARGETS[scope]);
    var mine = ++turn[scope];
    if (reduce || !target || current(scope) === mode) {
      apply(scope, mode);
      if (target) target.classList.remove("is-fading");
      return;
    }
    target.classList.add("is-fading");
    setTimeout(function () {
      if (turn[scope] !== mine) return;
      apply(scope, mode);
      var img = target.querySelector(".m-" + mode + " img, img.m-" + mode);
      var ready = img && img.decode ? img.decode().catch(function () {}) : Promise.resolve();
      var timeout = new Promise(function (resolve) { setTimeout(resolve, MAX_WAIT_MS); });
      Promise.race([ready, timeout]).then(function () {
        if (turn[scope] === mine) target.classList.remove("is-fading");
      });
    }, FADE_MS);
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest && event.target.closest("[data-set-mode]");
    var group = button && button.closest(".mode-switch");
    if (group) setMode(group.getAttribute("data-scope"), button.getAttribute("data-set-mode"));
  });

  sync("hero", current("hero"));
  sync("screens", current("screens"));
})();
