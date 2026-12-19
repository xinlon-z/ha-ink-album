// Ingress has no per-user title setting. Only touch this app's visible label.
function connectAlbumSidebar(host, onLanguage) {
  const parent = host.parent;
  if (parent === host) return;
  let app, path;
  try {
    path = parent.location.pathname.split("/")[1];
    app = parent.document.querySelector("home-assistant");
  } catch {
    // Cross-origin and sandboxed embeds retain the browser locale.
    return;
  }
  if (!app || !/^[a-z0-9_-]+_ink_album$/.test(path)) return;

  const main = app.shadowRoot?.querySelector("home-assistant-main");
  const sidebar = main?.shadowRoot?.querySelector("ha-sidebar");
  const id = "sidebar-panel-" + path;
  const names = { en: "Ink Album", zh: "墨水相框" };
  let previous;
  function update() {
    const locale =
      app.hass?.locale?.language ||
      app.hass?.language ||
      parent.document.documentElement.lang ||
      host.navigator.language;
    const key = locale.toLowerCase().startsWith("zh") ? "zh" : "en";
    if (previous !== key) {
      previous = key;
      onLanguage(key);
    }

    const item = sidebar?.shadowRoot?.getElementById(id);
    if (!item) return;
    const label = item.querySelector(".item-text, [slot=headline]");
    const tip = item.nextElementSibling;
    const title = names[key];
    function rename(element) {
      for (const node of element?.childNodes || []) {
        if (node.nodeType !== 3) continue;
        const text = node.data.trim();
        if ((text === names.en || text === names.zh) && text !== title) {
          node.data = title;
        }
      }
    }
    rename(label);
    if (tip?.matches("ha-tooltip") && tip.getAttribute("for") === id)
      rename(tip);
  }

  const observer = new host.MutationObserver(update);
  const controller = { hostUpdated: update };
  function start() {
    update();
    observer.observe(parent.document.documentElement, {
      attributes: true,
      attributeFilter: ["lang"],
    });
    if (!sidebar?.shadowRoot) return;
    observer.observe(sidebar.shadowRoot, {
      subtree: true,
      childList: true,
      characterData: true,
    });
    if (sidebar.removeController) sidebar.addController?.(controller);
  }
  host.addEventListener("pagehide", () => {
    observer.disconnect();
    sidebar?.removeController?.(controller);
  });
  host.addEventListener("pageshow", (event) => {
    if (event.persisted) start();
  });
  start();
}
