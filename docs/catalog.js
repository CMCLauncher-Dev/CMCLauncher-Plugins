const $ = (selector) => document.querySelector(selector);
let chinese = false;
try { chinese = localStorage.getItem("cmc-language") === "zh"; } catch {}
const t = (en, zh) => chinese ? zh : en;

function translate() {
  document.documentElement.lang = t("en", "zh-CN");

  const button = $("#language");
  button.textContent = t("中文", "English");
  button.lang = t("zh-CN", "en");
  for (const attr of ["text", "aria-label", "placeholder", "title"]) {
    const key = attr === "text" ? "data-zh" : "data-zh-" + attr;
    for (const el of document.querySelectorAll("[" + key + "]")) {
      const original = key.replace("data-zh", "data-en");
      if (!el.hasAttribute(original))
        el.setAttribute(original, attr === "text" ? el.textContent : el.getAttribute(attr));
      const value = el.getAttribute(t(original, key));
      if (attr === "text") el.textContent = value;
      else el.setAttribute(attr, value);
    }
  }
  document.title = $("h1").textContent;
  const guide = $('nav a[href*="guide."]');
  guide.href = guide.href.replace(/guide\.(en|zh)\.md/, t("guide.en.md", "guide.zh.md"));
  $(".policy a").href = github + "/wiki/Incident-and-Delisting" + t("-EN", "");
}

const repo = "CMCLauncher-Dev/CMCLauncher-Plugins";
const raw = "https://raw.githubusercontent.com/" + repo + "/";
let plugins = [],
  framework = "",
  revision;

async function read(url) {
  const response = await fetch(url, { cache: "no-cache", signal: AbortSignal.timeout(12000) });
  if (!response.ok) throw Error(response.status);
  return response;
}
async function json(url) {
  return (await read(url)).json();
}
function element(tag, text, cls = "") {
  const node = document.createElement(tag);
  node.className = cls;
  node.textContent = text;
  return node;
}
function path(value) {
  if (typeof value !== "string" || value.split("/").some((s) => !s || s === "." || s === ".."))
    throw Error("Invalid path");
  return value.split("/").map(encodeURIComponent).join("/");
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  const use = document.createElementNS(ns, "use");
  svg.classList.add("icon");
  svg.setAttribute("aria-hidden", "true");
  use.setAttribute("href", "#" + name);
  svg.append(use);
  return svg;
}

const systemTheme = matchMedia("(prefers-color-scheme: dark)");
let preference;
try {
  preference = localStorage.getItem("cmc-theme");
} catch {}

function applyTheme() {
  const dark = preference ? preference === "dark" : systemTheme.matches;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  const toggle = $("#theme");
  toggle.title = dark ? t("Switch to light mode", "切换到浅色模式") : t("Switch to dark mode", "切换到深色模式");
  toggle.setAttribute("aria-label", toggle.title);
  toggle.replaceChildren(icon(dark ? "sun" : "moon"));
}
$("#theme").onclick = () => {
  preference = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  try {
    localStorage.setItem("cmc-theme", preference);
  } catch {}
  applyTheme();
};
systemTheme.addEventListener("change", applyTheme);

const names = {
  winui: "WinUI",
  avalonia: "Avalonia",
  windows: "Windows",
  linux: "Linux",
  macos: "macOS",
};
const displayName = (key) => names[key] || key;
const github = "https://github.com/" + repo;
const illustrations = {
  "ai-log-analysis": "log",
  "example-plugin": "code",
  "nbt-editor": "tree",
};

function validId(id) {
  return typeof id === "string" && id.length <= 200 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id);
}

async function isOfficial(info, url, hashes) {
  if (info?.author !== "CMCLauncher-Dev" || !validId(info.id)) return false;
  const expected = hashes?.[info.id];
  const file = info.download;
  if (typeof expected !== "string" || !/^[a-f0-9]{128}$/i.test(expected) ||
      file?.kind !== "dll" || !/^[a-z0-9_.-]+\.dll$/i.test(file.path) ||
      file.path !== info.entryPoints[0]?.assembly) return false;
  const data = await (await read(new URL(path(file.path), url))).arrayBuffer();
  if (data.byteLength !== file.size) return false;
  const hash = new Uint8Array(await crypto.subtle.digest("SHA-512", data));
  return Array.from(hash, b => b.toString(16).padStart(2, "0")).join("") === expected.toLowerCase();
}

const label = p => p.official ? t("Official Plugin", "官方插件") : t("Community Plugin", "社区插件");

async function getPlugin(p, base, hashes) {
  const url = base + path(p.metadata);
  const meta = await json(url).catch(() => null);
  const info =
    meta?.id === p.id && meta.version === p.version && Array.isArray(meta.entryPoints)
      ? meta
      : null;
  const zh = p.localizations?.["zh-CN"];
  const entries = info?.entryPoints || [];
  return {
    ...p,
    official: await isOfficial(info, url, hashes).catch(() => false),
    info,
    url,
    get title() { return (chinese && zh?.name) || p.name; },
    get summary() { return (chinese && zh?.description) || p.description; },
    frameworks: entries.map((e) => e.uiFramework.toLowerCase()),
    platforms: [...new Set(entries.flatMap((e) => e.platforms))],
  };
}

async function load() {
  $("#refresh").disabled = true;
  $("#status").textContent = t("Loading plugins from GitHub…", "正在读取 GitHub 插件目录…");
  $("table").hidden = $("#reset").hidden = $("footer").hidden = true;
  plugins = null;
  try {
    const commit = await json("https://api.github.com/repos/" + repo + "/commits/main").catch(
      () => null,
    );
    revision = /^[a-f0-9]{40}$/.test(commit?.sha) ? commit.sha : "main";
    const base = raw + revision + "/plugins/";
    const index = await json(base + "index.json");
    const hashes = revision === "main" ? null : await json(base + "official-sha512.json").catch(() => null);
    const records = await Promise.all(
      index.plugins.filter((p) => !p.delisted).map((p) => getPlugin(p, base, hashes)),
    );
    plugins = records.filter((p) => !p.info?.delisted);
    $("#commit").href = github + (revision === "main" ? "/tree/main" : "/commit/" + revision);
    $("#commit").textContent = "GitHub · " + revision.slice(0, 7);
  } catch {
    $("#status").textContent = t("Could not load the GitHub catalog. Check your connection and refresh.", "无法读取 GitHub 插件目录。请检查网络后刷新。");
  } finally {
    $("#refresh").disabled = false;
    render();
  }
}

function pluginRow(p) {
  const row = element("tr");
  const cell = element("td");
  const plugin = element("div", "", "plugin");
  const name = p.title.replace(/\s*[(（](Avalonia|WinUI)[)）]$/i, "");
  const button = element("button", name);
  button.setAttribute("aria-label", p.title + t(", view details", "，查看详情"));
  button.setAttribute("aria-haspopup", "dialog");
  button.onclick = () => details(p);
  row.onclick = (event) => {
    if (event.target === button || !window.getSelection().isCollapsed) return;
    button.focus({ preventScroll: true });
    button.click();
  };
  const kind = illustrations[p.id.replace(/-winui$/, "")] || "package";
  plugin.append(icon(kind), button, element("p", label(p) + " · " + p.summary));
  cell.append(plugin);
  const version = element("td");
  const value = element("div", p.version, "version");
  value.append(icon("next"));
  version.append(value);
  row.append(
    cell,
    element("td", p.frameworks.map(displayName).join(" / ") || t("Unknown", "未知")),
    element("td", p.platforms.map(displayName).join(t(", ", "、")) || t("Unknown", "未知")),
    version,
  );
  return row;
}

function render() {
  if (!plugins) return;
  const query = $("input").value.trim().toLowerCase();
  const list = plugins.filter((p) => {
    const fields = [
      p.title,
      p.summary,
      p.id,
      p.name,
      p.description,
      p.info?.author,
      p.localizations?.["zh-CN"]?.name,
      p.localizations?.["zh-CN"]?.description,
      ...p.frameworks,
      ...p.platforms,
    ];
    return (
      (!framework || p.frameworks.includes(framework)) &&
      fields.join(" ").toLowerCase().includes(query)
    );
  });
  const warnings = [];
  if (revision === "main") warnings.push(t("Could not verify the GitHub revision. Browsing only.", "无法确认 GitHub 提交版本，暂时只能浏览。"));
  if (plugins.some((p) => !p.info)) warnings.push(t("Some compatibility details are unavailable. Refresh to retry.", "部分插件的兼容信息不可用，请刷新重试。"));
  if (!list.length) warnings.push(plugins.length ? t("No matching plugins.", "没有符合条件的插件。") : t("No plugins available.", "目录中暂无插件。"));
  $("#status").textContent = warnings.join(" ");
  $("table").hidden = !list.length;
  $("tbody").replaceChildren(...list.map(pluginRow));
  $("#reset").hidden = list.length > 0 || !(framework || query);
  $("footer").hidden = false;
  $("#count").textContent = list.length + t(list.length === 1 ? " plugin" : " plugins", " 个插件");
}

$("#reset").onclick = () => {
  $("input").value = "";
  $("#tabs button").click();
  $("input").focus();
};
function details(p) {
  const info = p.info,
    btn = $("#download");
  $("#title").textContent = p.title;
  $("#desc").textContent = p.summary;
  $("#source").href =
    github + "/tree/" + revision + "/plugins/" + path(p.metadata).split("/").slice(0, -1).join("/");
  $("dl").replaceChildren();
  if (info) {
    const entries = info.entryPoints.map((e) =>
      [
        displayName(e.uiFramework),
        e.platforms.map(displayName).join(t(", ", "、")),
        e.architectures.join(" / "),
      ].join(" · "),
    );
    for (const [key, value] of Object.entries({
      [t("Version", "版本")]: p.version,
      [t("Source", "来源")]: label(p),
      [t("Author", "作者")]: info.author,
      [t("Platform", "运行环境")]: entries.join(t("; ", "；")),
      [t("Launcher", "启动器要求")]: "≥ " + info.minLauncherVersion,
      [t("Plugin API", "插件 API")]: info.apiVersion,
      [t("License", "许可证")]: info.license,
      "SHA-256": info.download?.sha256,
    })) {
      $("dl").append(element("dt", key), element("dd", value || "—"));
    }
  }
  btn.disabled = info?.download?.kind !== "dll" || revision === "main";
  const install = $("#install");
  install.hidden = btn.disabled || !validId(p.id);
  install.removeAttribute("href");
  if (!install.hidden) install.href = "cmclauncher://plugin/install/" + p.id;
  $("#hint").hidden = install.hidden;
  const notice = element(
    "span",
    btn.disabled
      ? t("Could not verify this version. Refresh to retry.", "无法确认插件版本，请刷新后重试。")
      : t("File size and SHA-256 are checked before saving.", "保存前会校验文件大小和 SHA-256。"),
  );
  $("#notice").replaceChildren(notice);
  btn.onclick = async () => {
    btn.disabled = true;
    notice.textContent = t("Downloading and verifying…", "正在下载并校验…");
    try {
      const file = info.download;
      const data = await (await read(new URL(path(file.path), p.url))).arrayBuffer();
      const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", data));
      const hash = Array.from(digest, (n) => n.toString(16).padStart(2, "0")).join("");
      if (data.byteLength !== file.size || hash !== file.sha256.toLowerCase()) throw Error();
      const link = element("a", "");
      link.href = URL.createObjectURL(new Blob([data]));
      link.download = file.path.split("/").pop();
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
      notice.textContent = t("Verified. Your browser will save the file.", "校验通过，已提交给浏览器保存。");
    } catch {
      notice.textContent = t("Download or verification failed. No file was saved. Refresh and try again.", "下载或校验失败，未保存文件。请刷新后重试。");
    } finally {
      if (notice.isConnected) btn.disabled = false;
    }
  };
  $("dialog").showModal();
}
$("#tabs").onclick = (e) => {
  const selected = e.target.closest("button");
  if (!selected) return;
  framework = selected.value;
  for (const tab of $("#tabs").children) tab.setAttribute("aria-pressed", tab === selected);
  render();
};
$("input").oninput = render;
$("#language").onclick = () => {
  chinese = !chinese;
  try { localStorage.setItem("cmc-language", t("en", "zh")); } catch {}
  translate();
  applyTheme();
  if (plugins) render();
  else $("#status").textContent = $("#refresh").disabled
    ? t("Loading plugins from GitHub…", "正在读取 GitHub 插件目录…")
    : t("Could not load the GitHub catalog. Check your connection and refresh.", "无法读取 GitHub 插件目录。请检查网络后刷新。");
};
translate();
applyTheme();
$("#refresh").onclick = load;
load();
