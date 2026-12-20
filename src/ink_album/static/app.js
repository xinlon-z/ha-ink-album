const $ = (id) => document.getElementById(id);
let following = true;
let editingInterval = false;
let state,
  id,
  c,
  timer,
  rev = 0,
  dirty = false,
  url,
  hide,
  loading = false;
const defaults = () => ({ x: 0.5, y: 0.5, zoom: 1, rotate: 0, red: 1 });
function toast(t) {
  $("notice").textContent = translate(t);
  clearTimeout(hide);
  hide = setTimeout(() => ($("notice").textContent = ""), 4000);
}
async function request(path, body) {
  const r = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "X-Album": "1",
            "Content-Type":
              body instanceof File
                ? "application/octet-stream"
                : "application/json",
          },
          body: body instanceof File ? body : JSON.stringify(body),
        },
  );
  if (!r.ok)
    throw Error(
      r.status === 413
        ? "File too large"
        : r.status === 400
          ? "Invalid image or parameters"
          : "Request failed",
    );
  return r;
}
async function sync(d) {
  state = await (await request(d ? "change" : "state", d)).json();
  draw();
}
function formatBytes(bytes) {
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let i = 0;
  while (bytes >= 1000 && i < units.length - 1) {
    bytes /= 1000;
    i++;
  }
  return Number(bytes.toFixed(bytes < 10 ? 2 : 1)) + " " + units[i];
}

function drawStorage({ version, photo_bytes, disk }) {
  $("version").textContent = "v" + version;
  $("photoSize").textContent = formatBytes(photo_bytes);
  $("capacity").hidden = !disk || !(disk.used + disk.free);
  if ($("capacity").hidden) {
    $("diskSpace").textContent = t("Disk space unavailable");
    return;
  }
  const { used, free } = disk;
  $("diskSpace").textContent =
    t("Disk used") + " " + formatBytes(used) + " · " +
    t("Available") + " " + formatBytes(free);
  $("used").style.width = (100 * used) / (used + free) + "%";
}

function draw() {
  drawStorage(state);
  const p = state.photos,
    sel = p.findIndex((a) => a.id === id);
  $("connection").textContent = t(
    state.local ? "Local preview" : state.online ? "Connected" : "Connecting",
  );
  $("connection").classList.toggle("live", state.online);
  $("reading").textContent =
    (state.seen ? "" : t("Sample") + " ") +
    state.reading.join(" °C  ·  ") +
    " %";
  $("sampled").textContent = state.sampled || "—";
  $("info").textContent = t(state.enabled ? state.result : "Frame paused");
  $("sent").textContent = t("Last refresh") + " · " + (state.sent || "—");
  if (!editingInterval) $("interval").value = state.interval;
  $("enable").textContent = t(state.enabled ? "Pause frame" : "Enable frame");
  $("enable").disabled = state.local || !state.online;
  $("editor").hidden = !p.length;
  $("empty").hidden = !!p.length;
  $("count").textContent = p.length;
  document
    .querySelectorAll("[data-style]")
    .forEach((b) => b.classList.toggle("on", b.dataset.style === state.style));
  document
    .querySelectorAll("[data-mode]")
    .forEach((b) => b.classList.toggle("on", b.dataset.mode === state.mode));
  $("follow").hidden = following || !p.some((a) => a.id === state.last);
  const key = JSON.stringify([
    language,
    id,
    state.next,
    state.last,
    p.map((a) => a.id),
  ]);
  if ($("photos").dataset.key === key) return;
  $("photos").dataset.key = key;
  $("photos").replaceChildren();
  p.forEach((a, n) => {
    const b = document.createElement("button");
    b.className = "card" + (id === a.id ? " on" : "");
    const img = new Image();
    img.loading = "lazy";
    img.src = "thumb/" + a.id;
    const caption = document.createElement("span");
    caption.textContent = n + 1 + " · " + a.name;
    b.append(img, caption);
    if (a.id === state.next || a.id === state.last) {
      let tag = document.createElement("b");
      tag.textContent = t(a.id === state.next ? "Next" : "Last shown");
      b.append(tag);
    }
    b.onclick = () => select(a);
    $("photos").append(b);
  });
  $("left").disabled = sel <= 0;
  $("right").disabled = sel >= p.length - 1;
  if (sel >= 0) $("name").textContent = p[sel].name;
}
function select(a, follow = false) {
  if (!a || (dirty && !confirm(t("Discard unsaved changes?")))) return;
  following = follow;
  id = a.id;
  c = { ...defaults(), ...a.crop };
  dirty = false;
  rev++;
  draw();
  clearTimeout(timer);
  $("preview").removeAttribute("src");
  $("source").onload = () => update(false);
  $("source").src = "source/" + id;
}
function layout() {
  const box = $("crop"),
    img = $("source");
  box.style.aspectRatio = state.style === "B1" ? "400/254" : "4/3";
  const W = box.clientWidth,
    H = box.clientHeight;
  if (!W || !img.naturalWidth) return;
  const swap = c.rotate % 2,
    iw = img.naturalWidth,
    ih = img.naturalHeight;
  const k = Math.max(W / (swap ? ih : iw), H / (swap ? iw : ih)) * c.zoom;
  const w = (swap ? ih : iw) * k,
    h = (swap ? iw : ih) * k;
  const x = Math.max(W / 2, Math.min(w - W / 2, c.x * w)),
    y = Math.max(H / 2, Math.min(h - H / 2, c.y * h));
  Object.assign(img.style, {
    width: iw * k + "px",
    height: ih * k + "px",
    left: (W + w - iw * k) / 2 - x + "px",
    top: (H + h - ih * k) / 2 - y + "px",
    transform: "rotate(" + c.rotate * 90 + "deg)",
  });
  return { w, h, x, y };
}
function update(edit = true) {
  if (!c) return;
  if (edit) {
    dirty = true;
    following = false;
    $("follow").hidden = !state.photos.some((a) => a.id === state.last);
  }
  const view = following && id === state.last && state.panel_view;
  $("previewTitle").textContent = t(view ? "Last confirmed image" : "Edit preview");
  layout();
  $("zoom").value = c.zoom;
  $("red").value = c.red;
  $("ratio").textContent = Math.round(c.red * 100) + "%";
  $("save").textContent = t(dirty ? "Save crop" : "Saved");
  $("save").disabled = !dirty;
  clearTimeout(timer);
  const seq = ++rev;
  $("hint").textContent = t("Rendering…");
  timer = setTimeout(async () => {
    try {
      const blob = await (
        await request("change", {
          op: "preview",
          confirmed: Boolean(view),
          id,
          style: state.style,
          crop: c,
        })
      ).blob();
      if (seq !== rev) return;
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(blob);
      $("preview").src = url;
      $("hint").textContent =
        (view ? state.sent : "400 × 300") + " · " +
        t((view || state).style === "B1" ? "White footer" : "Translucent overlay");
    } catch (e) {
      if (seq === rev) toast(e.message);
    }
  }, 180);
}
const points = new Map();
const dist = () => {
  let [a, b] = points.values();
  return Math.hypot(a.x - b.x, a.y - b.y);
};
$("crop").onpointerdown = (e) => {
  e.currentTarget.setPointerCapture(e.pointerId);
  points.set(e.pointerId, e);
};
$("crop").onlostpointercapture = (e) => points.delete(e.pointerId);
$("crop").onpointermove = (e) => {
  let old = points.get(e.pointerId);
  if (!old) return;
  let d = points.size === 2 ? dist() : 0;
  points.set(e.pointerId, e);
  if (d) c.zoom = Math.max(1, Math.min(5, (c.zoom * dist()) / d));
  else {
    let view = layout();
    if (!view) return;
    let { x, y, w, h } = view;
    c.x = Math.max(0, Math.min(1, (x + old.x - e.x) / w));
    c.y = Math.max(0, Math.min(1, (y + old.y - e.y) / h));
  }
  update();
};
window.onresize = () => {
  if (c) layout();
};
for (let key of ["zoom", "red"])
  $(key).oninput = (e) => {
    c[key] = +e.target.value;
    update();
  };
$("rotate").onclick = () => {
  c.rotate = (c.rotate + 1) % 4;
  [c.x, c.y] = [1 - c.y, c.x];
  update();
};
$("reset").onclick = () => {
  c = defaults();
  update();
};
$("save").onclick = async () => {
  await sync({ op: "crop", id, crop: c });
  dirty = false;
  update(false);
  toast("Crop saved");
};
$("pick").onclick = async () => {
  if (dirty) await $("save").onclick();
  await sync({ op: "pick", id });
  toast("Queued for next wake");
};
$("remove").onclick = async () => {
  if (confirm(t("Remove this photo from the album?"))) {
    dirty = false;
    await sync({ op: "remove", id });
    select(state.photos[0]);
  }
};
$("left").onclick = () => sync({ op: "move", id, step: -1 });
$("right").onclick = () => sync({ op: "move", id, step: 1 });
$("enable").onclick = () => sync({ op: "enable", value: !state.enabled });
for (let op of ["mode", "style"])
  document.querySelectorAll("[data-" + op + "]").forEach(
    (b) =>
      (b.onclick = async () => {
        await sync({ op, value: b.dataset[op] });
        if (op === "style") {
          following = false;
          draw();
          update(false);
        }
      }),
  );
$("files").onchange = async (e) => {
  let files = Array.from(e.target.files),
    first,
    bad = 0;
  e.target.disabled = true;
  loading = true;
  try {
    for (let [n, file] of files.entries()) {
      toast(t("Importing") + " " + (n + 1) + " / " + files.length);
      try {
        let i = await (
          await request("upload?name=" + encodeURIComponent(file.name), file)
        ).json();
        first ??= i;
      } catch {
        bad++;
      }
    }
    await sync();
    select(state.photos.find((a) => a.id === first));
    toast(
      t("Added") +
        " " +
        (files.length - bad) +
        (bad ? " · " + t("Failed") + " " + bad : ""),
    );
  } finally {
    loading = false;
    e.target.value = "";
    e.target.disabled = false;
  }
};
$("interval").oninput = () => {
  editingInterval = true;
};
$("schedule").onsubmit = async (event) => {
  event.preventDefault();
  $("apply").disabled = true;
  try {
    await sync({ op: "interval", value: $("interval").valueAsNumber });
    editingInterval = false;
    toast("Saved · applies on next wake");
  } finally {
    $("apply").disabled = false;
  }
};
document.querySelector(".upload").onkeydown = (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    $("files").click();
  }
};
window.addEventListener("localechange", () => {
  if (state) {
    draw();
    update(false);
  }
});
window.onunhandledrejection = (e) => toast(e.reason.message);
function followDisplay() {
  const find = (key) => state.photos.find((a) => a.id === key);
  select(find(state.last) || find(state.next) || state.photos[0], true);
}
$("follow").onclick = followDisplay;
sync().then(followDisplay);
setInterval(async () => {
  if (document.hidden || loading || dirty || points.size || !state) return;
  const previous = state;
  await sync();
  if (dirty || loading || points.size) return;
  if (!state.photos.some((a) => a.id === id) ||
      (following && (previous.refreshed_at !== state.refreshed_at ||
                     previous.last !== state.last))) {
    followDisplay();
  } else if (previous.style !== state.style) {
    update(false);
  }
}, 20000);
