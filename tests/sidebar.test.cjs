const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

const { connectAlbumSidebar } = vm.runInNewContext(
  fs.readFileSync("src/ink_album/static/sidebar.js", "utf8") +
    "\n;({connectAlbumSidebar})",
);

function fixture(path) {
  const id = "sidebar-panel-" + path;
  const label = { nodeType: 3, data: "Ink Album" };
  const tooltip = { ...label };
  const tip = {
    matches: () => true,
    getAttribute: () => id,
    childNodes: [tooltip],
  };
  const item = {
    querySelector: () => ({ childNodes: [label] }),
    nextElementSibling: tip,
  };
  const sidebar = {
    shadowRoot: { getElementById: (key) => (key === id ? item : null) },
    addController(value) {
      this.controller = value;
    },
    removeController(value) {
      assert.equal(value, this.controller);
      delete this.controller;
    },
  };
  const app = {
    hass: { locale: { language: "zh-Hans" } },
    shadowRoot: {
      querySelector: () => ({ shadowRoot: { querySelector: () => sidebar } }),
    },
  };
  const events = {};
  const host = {
    parent: {
      location: { pathname: "/" + path + "/" },
      document: { querySelector: () => app, documentElement: {} },
    },
    addEventListener: (name, fn) => (events[name] = fn),
    MutationObserver: class {
      constructor(fn) {
        this.fn = fn;
      }
      observe() {
        host.notify = this.fn;
      }
      disconnect() {
        delete host.notify;
      }
    },
  };
  const languages = [];
  connectAlbumSidebar(host, (value) => languages.push(value));
  return { host, sidebar, label, tooltip, app, events, languages, tip };
}

test("repository and local installations switch labels and detach on navigation", () => {
  for (const path of ["abc12345_ink_album", "local_ink_album"]) {
    const { host, sidebar, label, tooltip, app, events, languages } =
      fixture(path);
    assert.equal(label.data, "墨水相框");
    assert.equal(tooltip.data, label.data);
    label.data = "Ink Album";
    host.notify();
    assert.equal(label.data, "墨水相框");
    app.hass.locale.language = "en-GB";
    sidebar.controller.hostUpdated();
    assert.equal(label.data, "Ink Album");
    assert.equal(tooltip.data, label.data);
    assert.deepEqual(languages, ["zh", "en"]);
    events.pagehide();
    assert.equal(host.notify, undefined);
    assert.equal(sidebar.controller, undefined);
    app.hass.locale.language = "zh-CN";
    events.pageshow({ persisted: true });
    assert.equal(label.data, "墨水相框");
  }
});

test("leave other apps, user labels and unrelated tooltips alone", () => {
  assert.deepEqual(fixture("other").languages, []);
  const f = fixture("local_ink_album");
  f.label.data = "Studio";
  f.tip.getAttribute = () => "other";
  f.app.hass.locale.language = "en";
  f.host.notify();
  assert.equal(f.label.data, "Studio");
  assert.equal(f.tooltip.data, "墨水相框");
});

test("standalone and isolated previews do not need HA", () => {
  const host = {};
  host.parent = host;
  connectAlbumSidebar(host, assert.fail);
  host.parent = {
    get location() {
      throw Error("isolated");
    },
  };
  connectAlbumSidebar(host, assert.fail);
});
