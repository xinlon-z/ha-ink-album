const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

test("preview follows confirmations, ignores samples and respects editing", async () => {
  const nodes = {};
  const element = () => ({
    style: {}, dataset: {}, classList: { toggle() {} }, children: [],
    append(...items) { this.children.push(...items); },
    replaceChildren() { this.children = []; }, removeAttribute() {},
  });
  const data = {
    photos: [{ id: 1 }, { id: 2 }], last: 1, next: 2, panel_view: {style:"B1"},
    reading: [20, 40], style: "B1", refreshed_at: 1, photo_bytes: 0,
  };
  let poll, render;
  const previews = [];
  const context = {
    document: {
      getElementById: key => nodes[key] ??= element(),
      querySelectorAll: () => [], querySelector: element, createElement: element,
    },
    window: {addEventListener() {}}, Image: class {}, File: class {},
    language: "en", t: x => x, clearTimeout() {}, URL,
    setInterval(fn) { poll = fn; }, setTimeout(fn) { render = fn; },
    fetch: async (_, opts) => {
      if (opts.body) previews.push(JSON.parse(opts.body));
      return {ok:true, json: () => structuredClone(data), blob: () => new Blob()};
    },
  };
  vm.runInNewContext(fs.readFileSync("src/ink_album/static/app.js","utf8"), context);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(nodes.source.src, "source/1");
  nodes.source.onload();
  await render();
  assert.equal(previews[0].confirmed, true);
  const oldRender = render;
  data.seen = "new reading";
  await poll();
  assert.equal(render, oldRender);
  data.last = 2;
  data.refreshed_at++;
  await poll();
  assert.equal(nodes.source.src, "source/2");
  nodes.photos.children[0].onclick();
  nodes.source.onload();
  await render();
  assert.equal(previews.at(-1).confirmed, false);
  data.refreshed_at++;
  await poll();
  assert.equal(nodes.source.src, "source/1");
  nodes.follow.onclick();
  assert.equal(nodes.source.src, "source/2");
});
