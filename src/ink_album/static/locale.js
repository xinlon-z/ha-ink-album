const messages = {
  "Ink Album": "墨水相框",
  "System language": "系统语言",
  "System theme": "跟随系统",
  Light: "亮色",
  Dark: "暗色",
  Language: "语言",
  Appearance: "外观",
  "+ Add photos": "＋ 添加照片",
  "Temperature & humidity · every 5 min": "温湿度 · 每 5 分钟采集",
  "Display status": "屏幕状态",
  "Last refresh": "上次刷屏",
  "Photo interval": "照片刷新间隔",
  min: "分钟",
  Apply: "应用",
  "In 5-minute steps · applies on next wake": "以 5 分钟为单位 · 下次唤醒生效",
  "White footer": "白底信息栏",
  "Translucent overlay": "半透明信息栏",
  "Add a photo to start your album": "添加照片，开始创建相册",
  Crop: "裁剪",
  "Drag to move · Pinch to zoom": "拖动调整位置 · 双指缩放",
  Zoom: "缩放",
  "↻ Rotate": "↻ 旋转",
  Reset: "重置",
  "Edit preview": "编辑预览",
  "Follow display": "跟随实体屏",
  "Last confirmed image": "上次刷屏画面",
  Red: "红色强度",
  "Save crop": "保存裁剪",
  "← Earlier": "← 前移",
  "Later →": "后移 →",
  "Show next": "下次显示",
  Remove: "移除",
  "Photo files": "照片及缩略图",
  "Disk used": "磁盘已用",
  Available: "可用",
  "Disk space unavailable": "暂时无法读取磁盘空间",
  Photos: "相册",
  "In order": "顺序播放",
  Shuffle: "随机播放",
  "Local preview": "本地预览",
  Connected: "已连接",
  Connecting: "连接中",
  Sample: "示例",
  "Frame paused": "相框已暂停",
  "Pause frame": "暂停相框",
  "Enable frame": "启用相框",
  Next: "下一张",
  "Last shown": "上次显示",
  Saved: "已保存",
  "Rendering…": "正在生成…",
  "Crop saved": "已保存裁剪",
  "Queued for next wake": "已安排在下次唤醒时显示",
  "Saved · applies on next wake": "已保存，下次唤醒生效",
  Importing: "正在导入",
  Added: "已添加",
  Failed: "失败",
  "Discard unsaved changes?": "放弃尚未保存的修改？",
  "Remove this photo from the album?": "从相册中移除这张照片？",
  "File too large": "文件过大",
  "Invalid image or parameters": "图片或参数无效",
  "Request failed": "请求失败，请检查连接和配置",
  "Failed to fetch": "无法连接相框",
  "Waiting for device": "等待设备唤醒",
  "Climate mode": "温湿度模式",
  "Climate frame sent": "已发送温湿度画面",
  "Frame sent, awaiting refresh": "已发送，等待刷新",
  "Sample only": "仅采集 · 保留原画面",
  "Refresh complete": "刷新完成",
  Refreshing: "正在刷新",
  "Photo removed": "照片已移除",
  "Refresh timeout": "刷新超时",
  "No BUSY pulse": "屏幕无响应",
  "Power on timeout": "屏幕上电超时",
  "No frame or OTA": "未收到画面或正在升级",
  "Delivery failed. Retrying on next wake.": "发送失败，下次唤醒重试",
  "Imported. Frame paused": "已导入，相框已暂停",
};
let language, hostLanguage;
function translate(key) {
  return language === "zh" ? (messages[key] ?? key) : key;
}
const t = translate;
const controls = ["language", "theme"].map((key) =>
  document.getElementById(key),
);
const originals = [];
const walker = document.createTreeWalker(
  document.querySelector("main"),
  NodeFilter.SHOW_TEXT,
);
while (walker.nextNode()) {
  const node = walker.currentNode;
  if (Object.hasOwn(messages, node.data.trim()))
    originals.push([node, node.data]);
}
const labels = Array.from(document.querySelectorAll("[aria-label]"), (el) => [
  el,
  el.ariaLabel,
]);
function appearance() {
  const [locale, theme] = controls.map((el) => el.value);
  language =
    locale === "auto"
      ? (hostLanguage || navigator.language).toLowerCase().startsWith("zh")
        ? "zh"
        : "en"
      : locale;
  const root = document.documentElement;
  root.lang = language === "zh" ? "zh-CN" : "en";
  root.dataset.theme =
    theme === "auto"
      ? matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"
      : theme;
  document.title = t("Ink Album");
  for (const [node, original] of originals)
    node.data = original.replace(original.trim(), t(original.trim()));
  for (const [el, label] of labels) el.ariaLabel = t(label);
  window.dispatchEvent(new Event("localechange"));
}
for (const el of controls) {
  const key = "ink-album." + el.id;
  try {
    el.value = localStorage.getItem(key) || "auto";
  } catch {}
  el.onchange = () => {
    try {
      localStorage.setItem(key, el.value);
    } catch {}
    appearance();
  };
}
window.addEventListener("languagechange", appearance);
matchMedia("(prefers-color-scheme: dark)").addEventListener(
  "change",
  appearance,
);
appearance();
try {
  connectAlbumSidebar(window, (value) => {
    hostLanguage = value;
    if (controls[0].value === "auto" && language !== value) appearance();
  });
} catch {
  // A frontend change must never prevent the editor from loading.
}
