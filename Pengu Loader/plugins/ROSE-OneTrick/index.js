/**
 * @name Rose-OneTrick
 * @author Rose Team
 * @description Ctrl+X in the client opens onetricks.gg in a window of Rose's own
 */
(function initRoseOneTrick() {
  "use strict";

  const LOG_PREFIX = "[Rose-OneTrick]";

  // Ctrl+X alone, pressed once, and not in a text field: there it stays "cut"
  function isHotkey(event) {
    if (!event || !event.ctrlKey || event.shiftKey || event.altKey || event.metaKey || event.repeat) return false;
    if (String(event.key).toLowerCase() !== "x") return false;
    // The first of the path: the field itself when it sits inside a component of the client
    const target = (event.composedPath && event.composedPath()[0]) || event.target || {};
    const tag = String(target.tagName || "").toUpperCase();
    return !(tag === "INPUT" || tag === "TEXTAREA" || target.isContentEditable);
  }

  if (typeof module === "object" && module && module.exports) {
    module.exports = { isHotkey };
    return;
  }

  // shortcut: a page of the client that is a frame of its own (the store) keeps its keys, add a listener there if it is missed
  window.addEventListener(
    "keydown",
    (event) => {
      if (!isHotkey(event)) return;
      const bridge = window.__roseBridge;
      if (!bridge) {
        console.log(`${LOG_PREFIX} Rose is not connected yet`);
        return;
      }
      // Rose opens the window, and leaves it shut while a game runs
      bridge.send({ type: "onetrick-open" });
    },
    true
  );
  console.log(`${LOG_PREFIX} Started`);
})();
