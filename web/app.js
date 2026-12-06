/* SevenKeep — interface */
(() => {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const ICON = {
    video: '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="5" width="14" height="14" rx="2"/><path d="M17 10l4-2v8l-4-2"/></svg>',
    audio: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
    close: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    check: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12l5 5 9-10"/></svg>',
  };
  const RES_NOTE = { 2160: "4K · arquivo grande", 1440: "Quad HD", 1080: "Full HD · recomendado", 720: "HD · mais leve", 480: "Comum", 360: "Baixa", 240: "Muito baixa", 144: "Mínima" };
  const AUDIO_OPTS = [
    ["mp3-320", "MP3 · 320 kbps", "Melhor qualidade"],
    ["mp3-192", "MP3 · 192 kbps", "Equilibrado"],
    ["mp3-128", "MP3 · 128 kbps", "Mais leve"],
    ["m4a", "M4A · original", "Sem conversão"],
  ];
  const KNOWN = /(youtube\.com|youtu\.be|instagram\.com|facebook\.com|fb\.watch|tiktok\.com|vimeo\.com|x\.com|twitter\.com|kwai\.com|dailymotion\.com)/i;

  const S = {
    api: null, settings: {}, history: [], jobs: [], engine: {},
    info: null, mode: "video", res: null, audio: null, folder: null,
    filter: "all", search: "", lastClip: "", dismissedClip: "", selecting: false, selected: new Set(), platform: "",
  };

  // ------------------------------------------------ navegação
  function go(view) {
    $$(".view").forEach((v) => (v.hidden = v.id !== "view-" + view));
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
    if (view === "biblioteca") refreshHistory();
    $(".content").scrollTop = 0;
  }
  $$(".nav-item").forEach((b) => b.addEventListener("click", () => go(b.dataset.view)));
  $$("[data-go]").forEach((b) => b.addEventListener("click", () => go(b.dataset.go)));

  // ------------------------------------------------ tema
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  function applyTheme() {
    const t = S.settings.theme || "system";
    const real = t === "system" ? (media.matches ? "dark" : "light") : t;
    document.documentElement.dataset.theme = real;
    $$("[data-theme-opt]").forEach((b) => b.classList.toggle("active", b.dataset.themeOpt === t));
  }
  media.addEventListener("change", applyTheme);

  // ------------------------------------------------ util
  let toastTimer;
  function toast(html, actionLabel, action) {
    const el = $("#toast");
    el.innerHTML = `<span>${html}</span>` + (actionLabel ? `<button type="button">${esc(actionLabel)}</button>` : "");
    if (actionLabel) el.querySelector("button").onclick = () => { el.hidden = true; action(); };
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (el.hidden = true), 7000);
  }
  function save(patch) {
    Object.assign(S.settings, patch);
    return S.api.save_settings(patch).then((s) => (S.settings = s));
  }
  function nearestRes(list, wanted) {
    if (!list.length) return null;
    if (wanted === "best") return list[0];
    const w = Number(wanted);
    return list.find((r) => r <= w) ?? list[list.length - 1];
  }

  // ------------------------------------------------ passo 1: link
  async function checkClipboard() {
    if (!S.api) return;
    const url = await S.api.read_clipboard();
    const current = $("#urlInput").value.trim();
    if (url && KNOWN.test(url) && url !== current && url !== S.dismissedClip && !$("#stepLink").hidden) {
      S.lastClip = url;
      $("#clipUrl").textContent = url.replace(/^https?:\/\/(www\.)?/, "").slice(0, 60) + (url.length > 70 ? "…" : "");
      $("#clipBanner").hidden = false;
    } else {
      $("#clipBanner").hidden = true;
    }
  }
  window.addEventListener("focus", checkClipboard);
  $("#useClip").onclick = () => { $("#urlInput").value = S.lastClip; S.dismissedClip = S.lastClip; $("#clipBanner").hidden = true; fetchInfo(); };
  $("#pasteBtn").onclick = async () => {
    const url = await S.api.read_clipboard();
    if (url) { $("#urlInput").value = url; S.dismissedClip = url; $("#clipBanner").hidden = true; $("#linkError").hidden = true; }
    else showLinkError("Não há um link copiado. Copie o endereço do vídeo e tente de novo.");
  };
  $("#linkForm").addEventListener("submit", (e) => { e.preventDefault(); fetchInfo(); });

  function showLinkError(msg) { $("#linkError").textContent = msg; $("#linkError").hidden = false; }

  async function fetchInfo(mode) {
    const url = (mode === "playlist" && S.info) ? S.info.url : $("#urlInput").value.trim();
    if (!url) return showLinkError("Cole um link primeiro.");
    $("#linkError").hidden = true;
    $("#continueBtn").disabled = true;
    $("#openPlaylist").disabled = true;
    $("#loadingText").textContent = mode === "playlist" ? "Lendo a playlist…" : "Lendo as informações do vídeo…";
    $("#loading").hidden = false;
    const info = await S.api.get_info(url, mode || "auto");
    $("#loading").hidden = true;
    $("#continueBtn").disabled = false;
    $("#openPlaylist").disabled = false;
    if (!info.ok) {
      if (mode === "playlist") return toast(esc(info.error));
      return showLinkError(info.error);
    }
    if (info.kind === "playlist") return showPlaylist(info);
    S.info = info;
    S.mode = "video";
    S.res = nearestRes(info.resolutions, S.settings.default_res);
    S.audio = S.settings.audio_format;
    S.folder = S.settings.download_dir;
    renderOptions();
    $("#stepLink").hidden = true;
    $("#stepOptions").hidden = false;
  }

  function shownFolder(base, mode, extra) {
    const sep = base.includes("\\") ? "\\" : "/";
    let p = base;
    if (S.settings.separate_folders !== false) p += sep + (mode === "audio" ? "Áudios" : "Vídeos");
    if (extra) p += sep + extra;
    return p;
  }

  // ------------------------------------------------ tamanhos
  const TYPICAL_KBPS = { 2160: 18000, 1440: 9000, 1080: 4500, 720: 2500, 480: 1200, 360: 700, 240: 400, 144: 200, best: 9000 };
  function fmtSize(bytes) {
    if (!bytes || bytes <= 0) return "";
    const mb = bytes / 1048576;
    if (mb >= 1024) return "~" + (mb / 1024).toFixed(1).replace(".", ",") + " GB";
    if (mb >= 10) return "~" + Math.round(mb) + " MB";
    return "~" + mb.toFixed(1).replace(".", ",") + " MB";
  }
  function audioBytes(id, seconds, m4aBytes) {
    if (id === "m4a") return m4aBytes || (seconds * 130 * 1000) / 8;
    return (seconds * Number(id.split("-")[1]) * 1000) / 8;
  }

  // ------------------------------------------------ passo 2: opções
  function renderOptions() {
    const i = S.info;
    $("#optThumb").style.backgroundImage = i.thumbnail ? `url("${i.thumbnail.replace(/"/g, "%22")}")` : "";
    $("#optSite").textContent = i.site;
    $("#optTitle").textContent = i.title;
    $("#optMeta").textContent = [i.uploader, i.duration].filter(Boolean).join(" · ");
    $("#optFolder").textContent = shownFolder(S.folder, S.mode);
    $$(".seg[data-mode]").forEach((b) => b.classList.toggle("active", b.dataset.mode === S.mode));
    const hasVideo = i.resolutions.length > 0;
    $(".seg[data-mode=video]").disabled = !hasVideo;
    if (!hasVideo) S.mode = "audio";
    $("#videoOpts").hidden = S.mode !== "video";
    $("#audioOpts").hidden = S.mode !== "audio";
    const sizes = i.sizes || {};
    $("#resOptions").innerHTML = i.resolutions.map((r) =>
      `<button type="button" class="opt ${r === S.res ? "active" : ""}" data-res="${r}"><b>${r}p</b><span>${RES_NOTE[r] || ""}</span><span class="size">${fmtSize(sizes[r]) || "tamanho não informado"}</span></button>`).join("");
    $("#audioOptions").innerHTML = AUDIO_OPTS.map(([id, label, note]) => {
      const sz = i.duration_s ? fmtSize(audioBytes(id, i.duration_s, i.audio_bytes)) : "";
      return `<button type="button" class="opt ${id === S.audio ? "active" : ""}" data-audio="${id}"><b>${label}</b><span>${note}</span><span class="size">${sz || "tamanho não informado"}</span></button>`;
    }).join("");
    $("#listBanner").hidden = !i.has_list;
    $("#listBannerText").textContent = i.is_mix ? "Este vídeo veio de um Mix do YouTube (uma lista automática)." : "Este vídeo faz parte de uma playlist.";
    $$("#resOptions .opt").forEach((b) => (b.onclick = () => { S.res = Number(b.dataset.res); renderOptions(); }));
    $$("#audioOptions .opt").forEach((b) => (b.onclick = () => { S.audio = b.dataset.audio; renderOptions(); }));
  }
  $$(".seg[data-mode]").forEach((b) => (b.onclick = () => { S.mode = b.dataset.mode; renderOptions(); }));
  $("#changeFolder").onclick = async () => { const f = await S.api.choose_folder(); if (f) { S.folder = f; renderOptions(); } };

  // ------------------------------------------------ playlist
  const PL_RES = ["best", 2160, 1440, 1080, 720, 480, 360];
  function showPlaylist(pl) {
    S.pl = pl;
    S.plSel = new Set(pl.entries.map((_, k) => k));
    S.plMode = "video";
    S.plRes = PL_RES.includes(Number(S.settings.default_res)) ? Number(S.settings.default_res) : S.settings.default_res;
    S.plAudio = S.settings.audio_format;
    S.plFolder = S.settings.download_dir;
    $("#plTitle").textContent = pl.title;
    $("#plSite").textContent = (pl.site || "") + " · Playlist";
    $("#plMeta").textContent = [pl.uploader, pl.entries.length + " vídeos"].filter(Boolean).join(" · ");
    $("#plLimited").hidden = !pl.limited;
    $("#plList").innerHTML = pl.entries.map((e, k) =>
      `<label class="pl-item"><input type="checkbox" data-k="${k}" checked><span class="n">${k + 1}</span><span class="t" title="${esc(e.title)}">${esc(e.title)}</span><span class="muted small">${esc(e.duration)}</span></label>`).join("");
    $$("#plList input").forEach((c) => (c.onchange = () => { c.checked ? S.plSel.add(Number(c.dataset.k)) : S.plSel.delete(Number(c.dataset.k)); renderPlaylist(); }));
    renderPlaylist();
    $("#stepLink").hidden = true;
    $("#stepOptions").hidden = true;
    $("#stepPlaylist").hidden = false;
    $(".content").scrollTop = 0;
  }
  function renderPlaylist() {
    const sel = [...S.plSel].map((k) => S.pl.entries[k]);
    const secs = sel.reduce((t, e) => t + (e.duration_s || 0), 0);
    const missing = sel.some((e) => !e.duration_s);
    $("#plCount").textContent = `${sel.length} de ${S.pl.entries.length} selecionados`;
    $$("[data-plmode]").forEach((b) => b.classList.toggle("active", b.dataset.plmode === S.plMode));
    $("#plVideoOpts").hidden = S.plMode !== "video";
    $("#plAudioOpts").hidden = S.plMode !== "audio";
    $("#plFolder").textContent = shownFolder(S.plFolder, S.plMode, $("#plSubfolder").checked ? S.pl.title : "");
    $("#plResOptions").innerHTML = PL_RES.map((r) => {
      const label = r === "best" ? "Melhor" : r + "p";
      const note = r === "best" ? "Maior disponível" : (RES_NOTE[r] || "");
      return `<button type="button" class="opt ${String(r) === String(S.plRes) ? "active" : ""}" data-plres="${r}"><b>${label}</b><span>${note}</span></button>`;
    }).join("");
    $("#plAudioOptions").innerHTML = AUDIO_OPTS.map(([id, label, note]) =>
      `<button type="button" class="opt ${id === S.plAudio ? "active" : ""}" data-plaudio="${id}"><b>${label}</b><span>${note}</span></button>`).join("");
    $$("[data-plres]").forEach((b) => (b.onclick = () => { S.plRes = b.dataset.plres === "best" ? "best" : Number(b.dataset.plres); renderPlaylist(); }));
    $$("[data-plaudio]").forEach((b) => (b.onclick = () => { S.plAudio = b.dataset.plaudio; renderPlaylist(); }));
    const bytes = S.plMode === "audio" ? audioBytes(S.plAudio, secs) : (secs * ((TYPICAL_KBPS[S.plRes] || 4500) + 130) * 1000) / 8;
    $("#plEstimate").textContent = sel.length && secs
      ? `Total estimado: ${fmtSize(bytes)}${missing ? " (alguns vídeos sem duração informada)" : ""}` : "";
    $("#plDownload").textContent = sel.length === 1 ? "Baixar 1 item" : `Baixar ${sel.length} itens`;
    $("#plDownload").disabled = sel.length === 0;
  }
  $$("[data-plmode]").forEach((b) => (b.onclick = () => { S.plMode = b.dataset.plmode; renderPlaylist(); }));
  $("#plAll").onclick = () => { S.plSel = new Set(S.pl.entries.map((_, k) => k)); $$("#plList input").forEach((c) => (c.checked = true)); renderPlaylist(); };
  $("#plNone").onclick = () => { S.plSel.clear(); $$("#plList input").forEach((c) => (c.checked = false)); renderPlaylist(); };
  $("#plSubfolder").onchange = () => renderPlaylist();
  $("#plChangeFolder").onclick = async () => { const f = await S.api.choose_folder(); if (f) { S.plFolder = f; renderPlaylist(); } };
  $("#openPlaylist").onclick = () => fetchInfo("playlist");
  $("#plBack").onclick = () => { if (S.info) { $("#stepPlaylist").hidden = true; $("#stepOptions").hidden = false; } else resetLink(); };
  $("#plCancel").onclick = () => resetLink();
  $("#plDownload").onclick = async () => {
    const items = [...S.plSel].sort((a, b) => a - b).map((k) => S.pl.entries[k]);
    const r = await S.api.start_playlist(items, {
      mode: S.plMode, res: S.plMode === "video" ? String(S.plRes) : null, audio: S.plMode === "audio" ? S.plAudio : null,
      folder: S.plFolder, subfolder: $("#plSubfolder").checked, playlist_title: S.pl.title, site: S.pl.site,
    });
    toast(`${r.count} ${r.count === 1 ? "item entrou" : "itens entraram"} na fila.`);
    resetLink();
    go("fila");
  };

  function resetLink() {
    $("#stepPlaylist").hidden = true;
    S.pl = null;
    $("#stepOptions").hidden = true;
    $("#stepLink").hidden = false;
    $("#urlInput").value = "";
    S.info = null;
    $("#urlInput").focus();
  }
  $("#backBtn").onclick = resetLink;
  $("#cancelOpts").onclick = resetLink;

  $("#downloadBtn").onclick = async () => {
    const i = S.info;
    await S.api.start_download({
      url: i.url, title: i.title, site: i.site, mode: S.mode,
      res: S.mode === "video" ? String(S.res) : null,
      audio: S.mode === "audio" ? S.audio : null, folder: S.folder,
    });
    resetLink();
    go("fila");
  };

  // ------------------------------------------------ fila
  function jobQuality(j) {
    if (j.mode === "convert" && j.fmt) return "Conversão → " + j.fmt.toUpperCase();
    if (j.mode === "audio" || j.mode === "convert") {
      const a = j.audio || S.settings.audio_format;
      const q = a === "m4a" ? "M4A" : "MP3 · " + a.split("-")[1] + " kbps";
      return j.mode === "convert" ? "Vídeo do computador → " + q : q;
    }
    return "MP4 · " + (j.res || S.settings.default_res) + "p";
  }
  function renderJobs() {
    const active = S.jobs.filter((j) => j.status === "queued" || j.status === "running").length;
    $("#queueBadge").hidden = active === 0;
    $("#queueBadge").textContent = active;
    if (!S.jobs.length) {
      $("#jobsList").innerHTML = `<div class="card empty">Nada sendo baixado agora. Vá em <b>Baixar</b> e cole um link.</div>`;
      return;
    }
    $("#jobsList").innerHTML = S.jobs.map((j) => {
      const p = j.progress || {};
      const pct = p.percent;
      const running = j.status === "running";
      const tag = { queued: ["", "Aguardando"], running: ["run", j.stage], done: ["ok", ICON.check + "Pronto"], error: ["err", "Erro"], canceled: ["", "Cancelado"] }[j.status];
      const bar = running ? `<div class="bar ${pct == null ? "indeterminate" : ""}" role="progressbar" aria-label="Progresso" aria-valuenow="${pct ?? 0}" aria-valuemin="0" aria-valuemax="100"><div style="width:${pct ?? 0}%"></div></div>
        <div class="job-meta"><span>${pct != null ? `<b>${Math.floor(pct)}%</b> · ${esc(p.done)}${p.total ? " de " + esc(p.total) : ""}` : esc(j.stage)}</span><span>${esc(p.speed)}${p.eta ? " · faltam " + esc(p.eta) : ""}</span></div>` : "";
      const actions = (j.status === "queued" || running)
        ? `<button class="btn" data-cancel="${j.id}">Cancelar</button>`
        : j.status === "done" ? `<button class="btn primary" data-open="${esc(j.file)}">Abrir</button><button class="btn" data-reveal="${esc(j.file)}">Pasta</button>` : "";
      return `<div class="card job">
        <div class="row wrap">
          <div class="item-icon">${j.mode === "video" ? ICON.video : ICON.audio}</div>
          <div class="item-text"><span class="item-title">${esc(j.title)}</span><span class="muted small">${esc(jobQuality(j))}</span></div>
          <span class="tag ${tag[0]}">${tag[1]}</span>${actions}
        </div>${bar}
        ${j.status === "error" ? `<div class="error">${esc(j.error)}</div>` : ""}
      </div>`;
    }).join("");
    bindFileButtons($("#jobsList"));
    $$("#jobsList [data-cancel]").forEach((b) => (b.onclick = () => S.api.cancel(b.dataset.cancel)));
  }
  $("#clearDone").onclick = () => S.api.clear_finished();

  function audioName() { return S.settings.audio_format === "m4a" ? "M4A" : "MP3"; }

  // ------------------------------------------------ conversor de formatos
  const CONV_VIDEO = [["mp4", "MP4", "Abre em tudo"], ["mov", "MOV", "Mac, iPhone, edição"], ["mkv", "MKV", "Rápido, mantém tudo"],
    ["avi", "AVI", "Programas antigos"], ["wmv", "WMV", "Windows antigo, PowerPoint"]];
  const CONV_AUDIO = [["mp3", "MP3", "Toca em qualquer lugar"], ["m4a", "M4A", "Boa qualidade, leve"], ["wav", "WAV", "Sem perda, arquivo grande"],
    ["wma", "WMA", "Windows antigo"], ["ogg", "OGG", "Aberto, leve"], ["flac", "FLAC", "Sem perda, comprimido"]];
  const AUDIO_EXT = ["mp3", "m4a", "aac", "wav", "wma", "ogg", "oga", "opus", "flac", "aif", "aiff"];
  const extOf = (p) => (p.split(".").pop() || "").toLowerCase();
  const isAudioFile = (p) => AUDIO_EXT.includes(extOf(p));
  function openConvert(items) {
    // items: [{path, title}]
    items = items.filter((i) => i.path);
    if (!items.length) return toast("Nenhum arquivo disponível para converter.");
    S.conv = { items, fmt: null };
    const allAudio = items.every((i) => isAudioFile(i.path));
    const exts = new Set(items.map((i) => extOf(i.path)));
    $("#convTitle").textContent = items.length === 1 ? "Converter arquivo" : `Converter ${items.length} arquivos`;
    $("#convWhat").textContent = items.length === 1 ? items[0].title || items[0].path : items.slice(0, 3).map((i) => i.title).join(", ") + (items.length > 3 ? ` e mais ${items.length - 3}` : "");
    $("#convVideoBox").hidden = allAudio;
    const btn = ([id, label, note]) => `<button type="button" class="opt" data-fmt="${id}" ${exts.size === 1 && exts.has(id) ? "disabled" : ""}><b>${label}</b><span>${note}</span></button>`;
    $("#convVideo").innerHTML = CONV_VIDEO.map(btn).join("");
    $("#convAudio").innerHTML = CONV_AUDIO.map(btn).join("");
    $$("#convModal .options").forEach((o) => o.classList.add("compact"));
    $$("#convModal [data-fmt]").forEach((b) => (b.onclick = () => {
      S.conv.fmt = b.dataset.fmt;
      $$("#convModal [data-fmt]").forEach((x) => x.classList.toggle("active", x === b));
      $("#convGo").disabled = false;
      const video = CONV_VIDEO.some(([id]) => id === S.conv.fmt);
      $("#convNote").textContent = video
        ? "Vídeo para vídeo pode demorar alguns minutos em arquivos longos ou em 4K. MKV, e às vezes MP4 e MOV, é quase instantâneo."
        : "Áudio converte em poucos segundos." + (S.conv.fmt === "mp3" ? ` Qualidade do MP3: a mesma das Configurações.` : "");
    }));
    $("#convNote").textContent = allAudio ? "Arquivos só de áudio podem virar outros formatos de áudio." : "Escolha o formato do arquivo novo. O original não é alterado.";
    $("#convGo").disabled = true;
    $("#convModal").hidden = false;
  }
  function closeConvert() { $("#convModal").hidden = true; S.conv = null; }
  $("#convCancel").onclick = closeConvert;
  $("#convModal").addEventListener("click", (e) => { if (e.target.id === "convModal") closeConvert(); });
  $("#convGo").onclick = async () => {
    const { items, fmt } = S.conv;
    closeConvert();
    const r = await S.api.convert_files(items, fmt);
    if (!r.ok) return toast(esc(r.error));
    const label = fmt.toUpperCase();
    toast(`${r.count === 1 ? "Convertendo 1 arquivo" : `Convertendo ${r.count} arquivos`} para ${label}…${r.skipped.length ? ` (${r.skipped.length} ignorado${r.skipped.length > 1 ? "s" : ""})` : ""}`,
      "Ver andamento", () => go("fila"));
    if (S.selecting) setSelecting(false);
  };
  $$("[data-convert-file]").forEach((b) => (b.onclick = async () => {
    const f = await S.api.choose_video_file();
    if (f) openConvert([{ path: f, title: f.split(/[\\/]/).pop() }]);
  }));

  // ------------------------------------------------ organizar pastas
  $("#organizeBtn").onclick = () => ($("#orgModal").hidden = false);
  $("#orgCancel").onclick = () => ($("#orgModal").hidden = true);
  $("#orgGo").onclick = async () => {
    $("#orgModal").hidden = true;
    const r = await S.api.organize_files();
    toast(r.moved ? `${r.moved} ${r.moved === 1 ? "arquivo organizado" : "arquivos organizados"} em Vídeos e Áudios.${r.skipped ? ` ${r.skipped} não puderam ser movidos.` : ""}`
      : "Tudo já estava organizado.");
    refreshHistory();
  };

  function bindFileButtons(root) {
    root.querySelectorAll("[data-convert]").forEach((b) => (b.onclick = () => openConvert([{ path: b.dataset.convert, title: b.dataset.title }])));
    root.querySelectorAll("[data-open]").forEach((b) => (b.onclick = async () => { if (!(await S.api.open_file(b.dataset.open))) toast("O arquivo não foi encontrado. Ele pode ter sido movido ou apagado."); }));
    root.querySelectorAll("[data-reveal]").forEach((b) => (b.onclick = async () => { if (!(await S.api.show_in_folder(b.dataset.reveal))) toast("A pasta não foi encontrada."); }));
  }

  // ------------------------------------------------ biblioteca
  function itemRow(h, removable) {
    const selecting = removable && S.selecting;
    const checked = selecting && S.selected.has(h.id);
    return `<div class="item ${checked ? "selected" : ""}" data-id="${esc(h.id)}">
      ${selecting ? `<input type="checkbox" class="item-check" data-sel="${esc(h.id)}" ${checked ? "checked" : ""} aria-label="Selecionar ${esc(h.title)}">` : ""}
      <div class="item-icon">${h.mode === "audio" ? ICON.audio : ICON.video}</div>
      <div class="item-text"><span class="item-title" title="${esc(h.title)}">${esc(h.title)}</span>
        <span class="muted small">${h.mode === "audio" ? "Só áudio" : "Vídeo"} · ${esc(h.quality)}${h.size ? " · " + fmtSize(h.size).replace("~", "") : ""}${h.site ? " · " + esc(h.site) : ""}${h.exists === false ? " · arquivo não encontrado" : ""}</span></div>
      ${!selecting && h.exists !== false ? `<button class="btn" data-convert="${esc(h.file)}" data-title="${esc(h.title)}">Converter…</button>` : ""}
      ${selecting ? "" : `<button class="btn primary" data-open="${esc(h.file)}">Abrir</button>
      <button class="btn" data-reveal="${esc(h.file)}">Pasta</button>`}
      ${removable && !selecting ? `<button class="icon-btn" data-remove="${esc(h.id)}" aria-label="Excluir">${ICON.close}</button>` : ""}
    </div>`;
  }
  function renderRecent() {
    const list = S.history.slice(0, 3);
    $("#recentList").innerHTML = list.length ? list.map((h) => itemRow(h, false)).join("") : `<div class="empty">Os arquivos baixados aparecem aqui.</div>`;
    bindFileButtons($("#recentList"));
  }
  function renderLibrary() {
    const q = S.search.toLowerCase();
    const items = S.history.filter((h) => (S.filter === "all" || h.mode === S.filter) && (!q || h.title.toLowerCase().includes(q)));
    if (!items.length) {
      $("#libraryList").innerHTML = `<div class="card empty">${S.history.length ? "Nada encontrado com esse filtro." : "Ainda não há nada baixado."}</div>`;
      return;
    }
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const week = new Date(today); week.setDate(week.getDate() - 7);
    const groups = [["Hoje", []], ["Últimos 7 dias", []], ["Mais antigos", []]];
    items.forEach((h) => { const d = new Date(h.date); groups[d >= today ? 0 : d >= week ? 1 : 2][1].push(h); });
    $("#libraryList").innerHTML = groups.filter((g) => g[1].length).map(([name, list]) =>
      `<h2 class="group-title">${name}</h2><div class="card list">${list.map((h) => itemRow(h, true)).join("")}</div>`).join("");
    bindFileButtons($("#libraryList"));
    $$("#libraryList [data-remove]").forEach((b) => (b.onclick = () => openDelete([b.dataset.remove])));
    $$("#libraryList [data-sel]").forEach((c) => (c.onchange = () => { c.checked ? S.selected.add(c.dataset.sel) : S.selected.delete(c.dataset.sel); renderLibrary(); }));
    if (S.selecting) $$("#libraryList .item").forEach((row) => (row.onclick = (e) => {
      if (e.target.closest("input")) return;
      const id = row.dataset.id; S.selected.has(id) ? S.selected.delete(id) : S.selected.add(id); renderLibrary();
    }));
    renderSelectBar(items);
  }
  function renderLibStats() {
    const present = S.history.filter((h) => h.exists !== false);
    const total = present.reduce((t, h) => t + (h.size || 0), 0);
    $("#libStats").textContent = S.history.length ? `${present.length} ${present.length === 1 ? "arquivo" : "arquivos"} · ${fmtSize(total).replace("~", "") || "0 MB"} ocupados.` : "";
  }
  function renderSelectBar(visible) {
    $("#selectToggle").textContent = S.selecting ? "Concluir" : "Selecionar";
    $("#selectBar").hidden = !S.selecting;
    if (!S.selecting) return;
    const sel = S.history.filter((h) => S.selected.has(h.id));
    const size = sel.reduce((t, h) => t + (h.size || 0), 0);
    $("#selectInfo").textContent = sel.length ? `${sel.length} ${sel.length === 1 ? "selecionado" : "selecionados"}${size ? " · " + fmtSize(size).replace("~", "") : ""}` : "Nenhum selecionado";
    $("#selectDelete").disabled = sel.length === 0;
    $("#selectConvert").disabled = !sel.some((h) => h.exists !== false);
    const allVisible = (visible || []).length && visible.every((h) => S.selected.has(h.id));
    $("#selectAll").textContent = allVisible ? "Desmarcar todos" : "Selecionar todos";
    S.visibleItems = visible || [];
  }
  function setSelecting(on) { S.selecting = on; S.selected = new Set(); renderLibrary(); }
  $("#selectToggle").onclick = () => setSelecting(!S.selecting);
  $("#selectCancel").onclick = () => setSelecting(false);
  $("#selectAll").onclick = () => {
    const vis = S.visibleItems || [];
    const all = vis.length && vis.every((h) => S.selected.has(h.id));
    vis.forEach((h) => (all ? S.selected.delete(h.id) : S.selected.add(h.id)));
    renderLibrary();
  };
  $("#selectDelete").onclick = () => openDelete([...S.selected]);
  $("#selectConvert").onclick = () => openConvert(S.history.filter((h) => S.selected.has(h.id) && h.exists !== false).map((h) => ({ path: h.file, title: h.title })));

  // ------------------------------------------------ excluir
  function trashName() { return S.platform === "Darwin" ? "Lixo" : "Lixeira"; }
  function openDelete(ids) {
    const items = S.history.filter((h) => ids.includes(h.id));
    if (!items.length) return;
    S.delIds = ids;
    const n = items.length;
    $("#delTitle").textContent = n === 1 ? "Excluir este item?" : `Excluir ${n} itens?`;
    $("#delList").innerHTML = items.slice(0, 6).map((h) =>
      `<li><span>${esc(h.title)}</span><span class="muted">${h.exists === false ? "arquivo não encontrado" : fmtSize(h.size).replace("~", "")}</span></li>`).join("")
      + (n > 6 ? `<li class="muted">e mais ${n - 6}…</li>` : "");
    const onDisk = items.filter((h) => h.exists !== false);
    const total = onDisk.reduce((t, h) => t + (h.size || 0), 0);
    $("#delNote").innerHTML = `<b>Só tirar da lista:</b> os arquivos continuam no computador.<br><b>Apagar do computador:</b> ${onDisk.length ? `libera ${fmtSize(total).replace("~", "")} e os arquivos vão para a ${trashName()} (dá para recuperar).` : "nenhum desses arquivos está mais no computador."}`;
    $("#delFiles").disabled = onDisk.length === 0;
    $("#delModal").hidden = false;
    $("#delCancel").focus();
  }
  function closeDelete() { $("#delModal").hidden = true; S.delIds = null; }
  async function doDelete(files) {
    const ids = S.delIds || [];
    closeDelete();
    const r = await S.api.remove_items(ids, files);
    if (files && r.trashed) toast(`${r.trashed} ${r.trashed === 1 ? "arquivo foi" : "arquivos foram"} para a ${trashName()}.`);
    else if (!files) toast(`${r.removed} ${r.removed === 1 ? "item saiu" : "itens saíram"} da lista.`);
    if (r.errors && r.errors.length) toast(`Não consegui apagar: ${esc(r.errors.slice(0, 3).join(", "))}. Ele pode estar aberto em outro programa.`);
    S.selecting = false; S.selected = new Set();
    refreshHistory();
  }
  $("#delCancel").onclick = closeDelete;
  $("#delListOnly").onclick = () => doDelete(false);
  $("#delFiles").onclick = () => doDelete(true);
  $("#delModal").addEventListener("click", (e) => { if (e.target.id === "delModal") closeDelete(); });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (!$("#delModal").hidden) closeDelete();
    if (!$("#convModal").hidden) closeConvert();
    if (!$("#orgModal").hidden) $("#orgModal").hidden = true;
    if (!$("#docModal").hidden) $("#docModal").hidden = true;
  });
  async function refreshHistory() { S.history = await S.api.history(); renderRecent(); renderLibrary(); renderLibStats(); }
  $$("[data-filter]").forEach((b) => (b.onclick = () => { S.filter = b.dataset.filter; $$("[data-filter]").forEach((x) => x.classList.toggle("active", x === b)); renderLibrary(); }));
  $("#searchInput").addEventListener("input", (e) => { S.search = e.target.value; renderLibrary(); });
  $("#openDir").onclick = () => S.api.open_download_dir();

  // ------------------------------------------------ configurações
  function renderSettings() {
    const s = S.settings;
    $("#churchName").textContent = s.church_name || "Nome da igreja";
    $("#setChurch").value = s.church_name || "";
    $("#setFolder").textContent = s.download_dir;
    $("#setRes").value = s.default_res;
    $("#setAudio").value = s.audio_format;
    $("#setCookies").value = s.cookies_browser;
    $("#setAutoUpdate").checked = !!s.auto_update;
    $("#setSeparate").checked = s.separate_folders !== false;
    $("#organizeBtn").disabled = s.separate_folders === false;
    applyTheme();
  }
  let nameTimer;
  $("#setChurch").addEventListener("input", (e) => {
    $("#churchName").textContent = e.target.value || "Nome da igreja";
    clearTimeout(nameTimer);
    nameTimer = setTimeout(() => save({ church_name: e.target.value.trim() }), 400);
  });
  $$("[data-theme-opt]").forEach((b) => (b.onclick = () => { save({ theme: b.dataset.themeOpt }); applyTheme(); }));
  $("#setFolderBtn").onclick = async () => { const f = await S.api.choose_folder(); if (f) { await save({ download_dir: f }); renderSettings(); } };
  $("#setRes").onchange = (e) => save({ default_res: e.target.value });
  $("#setAudio").onchange = (e) => save({ audio_format: e.target.value });
  $("#setCookies").onchange = (e) => save({ cookies_browser: e.target.value });
  $("#setAutoUpdate").onchange = (e) => save({ auto_update: e.target.checked });
  $("#setSeparate").onchange = (e) => { save({ separate_folders: e.target.checked }); $("#organizeBtn").disabled = !e.target.checked; };
  $("#updateNow").onclick = () => S.api.check_engine(true);
  const DOC_TITLES = { LICENSE: "Licença do SevenKeep (GNU GPL 3)", THIRD_PARTY_LICENSES: "Licenças de terceiros",
                       TERMS_OF_USE: "Termos de uso", PRIVACY_POLICY: "Política de privacidade" };
  document.querySelectorAll("[data-doc]").forEach((b) => (b.onclick = async () => {
    const name = b.dataset.doc;
    const r = await S.api.read_legal(name);
    if (!r || !r.ok) { toast("Documento não encontrado."); return; }
    $("#docTitle").textContent = DOC_TITLES[name] || name;
    $("#docText").textContent = r.text;
    $("#docText").scrollTop = 0;
    $("#docFile").onclick = () => S.api.open_legal(name);
    $("#docModal").hidden = false;
  }));
  $("#docClose").onclick = () => ($("#docModal").hidden = true);
  $("#docModal").addEventListener("click", (e) => { if (e.target.id === "docModal") $("#docModal").hidden = true; });
  $("#sendMail").onclick = () => S.api.open_url("mailto:sevenkeep.app@gmail.com?subject=" + encodeURIComponent("SevenKeep – sugestão ou problema"));

  function renderEngine() {
    const e = S.engine;
    const txt = { checking: "Verificando o motor de download…", updating: "Atualizando o motor de download…",
      ok: "Motor de download pronto", missing: "Motor de download não encontrado" }[e.status] || "";
    $("#engineStatus").textContent = txt;
    $("#engineInfo").textContent = e.status === "ok" ? `Versão ${e.version}. Os sites mudam com frequência; manter atualizado evita erros.` : txt;
    $("#updateNow").disabled = e.status === "updating" || e.status === "checking";
  }

  // ------------------------------------------------ eventos do Python
  window.onAppEvent = (kind, data) => {
    if (kind === "jobs") { S.jobs = data; renderJobs(); }
    else if (kind === "engine") { S.engine = data; renderEngine(); }
    else if (kind === "done") {
      refreshHistory();
      toast(`<b>“${esc(data.title)}”</b> está pronto.`, "Abrir", () => S.api.open_file(data.file));
    }
  };

  // ------------------------------------------------ início
  window.addEventListener("pywebviewready", async () => {
    S.api = window.pywebview.api;
    const d = await S.api.init();
    S.settings = d.settings; S.history = d.history; S.jobs = d.jobs; S.engine = d.engine;
    S.platform = d.platform;
    if (d.platform === "Windows") $("#systemThemeBtn").textContent = "Igual ao Windows";
    if (d.platform === "Darwin") $("#systemThemeBtn").textContent = "Igual ao Mac";
    renderSettings(); renderJobs(); renderRecent(); renderLibrary(); renderEngine();
    refreshHistory();
    S.api.app_info().then((a) => ($("#appVersion").textContent = "versão " + a.version));
    checkClipboard();
  });
})();
