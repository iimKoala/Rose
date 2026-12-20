// ROSE-OneTrick: which key press opens the OneTricks window, and the message Rose gets for it.
//   node --test test/onetrick.test.cjs
// No client: the plugin runs here against a stand-in window.
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const FILE = path.join(__dirname, "..", "Pengu Loader", "plugins", "ROSE-OneTrick", "index.js");
const { isHotkey } = require(FILE);
const press = (more = {}) => ({ key: "x", ctrlKey: true, target: { tagName: "DIV" }, ...more });

test("Ctrl+X alone, pressed once, outside a text field", () => {
  assert.equal(isHotkey(press()), true);
  assert.equal(isHotkey(press({ key: "X" })), true); // caps lock on
  assert.equal(isHotkey(press({ ctrlKey: false })), false);
  assert.equal(isHotkey(press({ key: "c" })), false);
  assert.equal(isHotkey(press({ shiftKey: true })), false);
  assert.equal(isHotkey(press({ altKey: true })), false);
  assert.equal(isHotkey(press({ repeat: true })), false);
});

test("Ctrl+X in a text field stays cut", () => {
  assert.equal(isHotkey(press({ target: { tagName: "INPUT" } })), false);
  assert.equal(isHotkey(press({ target: { tagName: "textarea" } })), false);
  assert.equal(isHotkey(press({ target: { tagName: "DIV", isContentEditable: true } })), false);
  // a field inside one of the client's components: the page sees the component, the path starts at the field
  assert.equal(isHotkey(press({ composedPath: () => [{ tagName: "INPUT" }, { tagName: "LOL-UIKIT-FLAT-INPUT" }] })), false);
});

test("in the client the key sends Rose one message", () => {
  const sent = [];
  let onKey = null;
  const window = { __roseBridge: { send: (payload) => sent.push(payload) }, addEventListener: (name, handler) => { if (name === "keydown") onKey = handler; } };
  vm.runInNewContext(fs.readFileSync(FILE, "utf8"), { window, console: { log() {} } });
  onKey(press());
  onKey(press({ target: { tagName: "INPUT" } }));
  assert.deepEqual(JSON.parse(JSON.stringify(sent)), [{ type: "onetrick-open" }]);
  delete window.__roseBridge; // Rose not connected yet: nothing sent, nothing thrown
  onKey(press());
  assert.equal(sent.length, 1);
});
