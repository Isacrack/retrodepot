/* ============================================================
   RetroDepot — Frontend SPA Logic (Spanish · Vanilla JS)
   Solo usa URLs relativas (/api/...) para funcionar con el proxy.
   ============================================================ */

(() => {
  "use strict";

  const VIEW_TITLES = {
    explore: "Explorar y Depots",
    library: "Mi Biblioteca Steam",
    catalog: "Catálogo y Códigos Beta",
    queue: "Cola y Scripts",
    profiles: "Mis Perfiles",
    acf: "Protección ACF",
    guides: "No en Steam / Guías",
    desktop: "App de Escritorio",
  };

  const DIAGNOSTICS = [
    {
      id: "request_code",
      label: "No manifest request code / Access Denied",
      title: "Error: 'no manifest request code' o 'Access Denied'",
      summary:
        "Desde 2021 Steam exige códigos de solicitud de manifiesto por cuenta y, desde enero de 2025, algunos editores restringen ciertos manifiestos antiguos en los servidores de Valve.",
      steps: [
        "Comprueba que iniciaste sesión con la cuenta de Steam que realmente posee el juego (el modo anónimo o cuentas con Préstamo Familiar a veces fallan).",
        "Usa DepotDownloader en lugar del comando integrado download_depot de la consola de Steam (DepotDownloader sí negocia manifest request codes).",
        "Si incluso DepotDownloader devuelve 'no manifest request code', la versión fue restringida por Valve o el editor. Comprueba primero si el juego tiene una rama beta oficial en la pestaña Explorar y Depots.",
        "Para juegos con mods populares (Skyrim, Fallout 4, Cyberpunk), consulta PCGamingWiki para parches oficiales o herramientas de downgrade diferencial (parches binarios legales que requieren tus archivos originales).",
      ],
    },
    {
      id: "manifest_unavail",
      label: "Manifest not available (consola)",
      title: "Error en consola de Steam: 'Manifest not available'",
      summary:
        "La consola interna (download_depot) suele fallar o descargar en silencio la versión más reciente al pedir manifiestos antiguos.",
      steps: [
        "Cambia al método DepotDownloader en la pestaña Cola y Scripts (descarga el archivo .ps1, .bat o .sh).",
        "Verifica que el DepotID y el ManifestID pertenecen exactamente al mismo depot (sin espacios ni dígitos recortados).",
        "Asegúrate de que el juego no requiera una clave de rama privada (-branchpassword) si proviene de una beta cerrada.",
      ],
    },
    {
      id: "auth_guard",
      label: "InvalidPassword / Steam Guard",
      title: "Problemas de inicio de sesión o Steam Guard",
      summary:
        "Muchos fallos de autenticación ocurren por usar el correo electrónico o el apodo público en lugar del nombre de cuenta de Steam.",
      steps: [
        "Usa el modo Código QR (-qr): es el más rápido, seguro y evita por completo escribir contraseñas.",
        "Si usas -username, escribe tu nombre de inicio de sesión (el que aparece en Steam → Detalles de la cuenta), no tu correo ni tu nombre de perfil.",
        "Si tu móvil no recibe la notificación de confirmación, activa la casilla 'Código 2FA manual (-no-mobile)' para introducir el código de 5 caracteres.",
      ],
    },
    {
      id: "auto_update",
      label: "Steam volvió a actualizar el juego",
      title: "Steam sobreescribió mi versión antigua al darle a Jugar",
      summary:
        "Cuando Steam detecta que los archivos o el buildid no coinciden con la última rama pública, intenta actualizar antes de abrir el juego.",
      steps: [
        "En Steam → clic derecho en el juego → Propiedades → Actualizaciones → 'Actualizar solo cuando lo ejecute'.",
        "Antes de abrir el juego, ve a la pestaña Protección ACF y pon appmanifest_<AppID>.acf en modo solo lectura (attrib +R en Windows, chmod 444 en Linux/Deck).",
        "Comprueba que StateFlags está en \"4\" dentro del .acf (si está en 6 o 1026 Steam creerá que hay una actualización pendiente).",
        "Si el juego usa lanzador de mods (SKSE, F4SE, SMAPI), ábrelo siempre desde el lanzador con Steam ya iniciado en segundo plano.",
      ],
    },
    {
      id: "crash_after",
      label: "No abre o crashea tras downgrade",
      title: "El juego se cierra o da error al iniciar tras copiar los archivos",
      summary:
        "Suele pasar al mezclar archivos nuevos con antiguos o al faltar uno de los depots (ejecutable, datos base o idioma).",
      steps: [
        "No mezcles encima de la versión nueva sin limpiar: renombra primero tu carpeta actual como copia de seguridad y copia la versión antigua en una carpeta limpia.",
        "Algunos juegos dividen el ejecutable y los datos en varios depots (por ejemplo Skyrim SE usa 489831, 489832 y 489833 más el depot de idioma español 489837). Descarga todos los del mismo día/parche.",
        "Las partidas guardadas creadas en una versión más nueva pueden ser incompatibles con una más antigua: haz copia de tus saves antes.",
        "Verifica que tengas instalados los redistribuibles (Visual C++ / DirectX) o ejecuta el juego una vez en versión actual antes de hacer el downgrade.",
      ],
    },
    {
      id: "delisted",
      label: "Juego retirado de Steam (Delisted)",
      title: "El juego ya no aparece en la tienda de Steam",
      summary:
        "Cuando un editor retira un juego de la venta por licencias expiradas, desaparece del buscador de la tienda pero sigue disponible para quienes ya lo compraron.",
      steps: [
        "Si YA lo tienes en tu biblioteca: busca su AppID en SteamDB y escríbelo directamente en el buscador de RetroDepot (prueba con 50300 para Spec Ops: The Line).",
        "RetroDepot consulta los metadatos públicos de Valve PICS, así que cargará sus depots y tamaños aunque no tenga página de tienda.",
        "Si NO lo posees en tu cuenta: ni Steam Console ni DepotDownloader te permitirán descargarlo. Comprueba en el buscador inferior si se vende legalmente en GOG.com o si existe demo/shareware oficial.",
      ],
    },
  ];

  const SAMPLE_ACF = `"AppState"
{
\t"appid"\t\t"367520"
\t"Universe"\t\t"1"
\t"name"\t\t"Hollow Knight"
\t"StateFlags"\t\t"6"
\t"installdir"\t\t"Hollow Knight"
\t"LastUpdated"\t\t"1633997449"
\t"SizeOnDisk"\t\t"9569012393"
\t"buildid"\t\t"2272443"
\t"AutoUpdateBehavior"\t\t"0"
\t"AllowOtherDownloadsWhileRunning"\t\t"0"
\t"ScheduledAutoUpdate"\t\t"0"
\t"InstalledDepots"
\t{
\t\t"367521"
\t\t{
\t\t\t"manifest"\t\t"648876203478229944"
\t\t\t"size"\t\t"9569012393"
\t\t}
\t}
\t"MountedDepots"
\t{
\t\t"367521"\t\t"648876203478229944"
\t}
\t"UserConfig"
\t{
\t\t"language"\t\t"spanish"
\t\t"betakey"\t\t"1.2.2.1"
\t}
}`;

  const state = {
    view: "explore",
    currentApp: null,
    currentBranch: "public",
    activeHistoricalId: null,
    osFilter: "all",
    showRedist: false,
    spanishOnly: false,
    selectedDepots: new Set(),
    customManifests: {}, // { depot_id: manifest_id }
    queue: loadStoredQueue(),
    profiles: [],
    catalog: null,
    catalogTab: "verified",
    catalogFilter: "all",
    catalogGenre: "all",
    catalogSort: "featured",
    catalogLimit: 48,
    dirPage: 1,
    dirLetter: "",
    dirSort: "verified",
    dirLayout: "list",
    dirTotalPages: 1,
    dirLoadedOnce: false,
    library: null,
    ownedMap: new Map(),
    libMethod: "local",
    libFilter: "all",
    libSort: "versions",
    libAutoScanned: false,
    activeScriptTab: "ps1",
    generated: null,
    lastAcfResult: null,
    ddRelease: null,
    activeDiag: "request_code",
  };

  // ---------------- HELPERS ----------------
  const $ = (id) => document.getElementById(id);

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtBytes(bytes) {
    const n = Number(bytes || 0);
    if (!Number.isFinite(n) || n <= 0) return "—";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let v = n;
    let i = 0;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i++;
    }
    return i >= 3 ? `${v.toFixed(2)} ${units[i]}` : i === 2 ? `${v.toFixed(1)} ${units[i]}` : `${Math.round(v)} ${units[i]}`;
  }

  function fmtDate(ts) {
    if (!ts) return "—";
    try {
      const d = new Date(Number(ts) * 1000);
      if (Number.isNaN(d.getTime())) return "—";
      return d.toLocaleDateString("es-ES", { day: "2-digit", month: "short", year: "numeric" });
    } catch {
      return "—";
    }
  }

  function toast(msg, type = "info") {
    const stack = $("toastStack");
    const el = document.createElement("div");
    el.className = `toast ${type}`;
    el.textContent = msg;
    stack.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(6px)";
      el.style.transition = "all .2s ease";
      setTimeout(() => el.remove(), 220);
    }, 2900);
  }

  async function copyText(text, okMsg = "Copiado al portapapeles") {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      toast(okMsg, "ok");
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      toast(okMsg, "ok");
    }
  }

  function loadStoredQueue() {
    try {
      const raw = localStorage.getItem("retrodepot_queue_v1");
      const arr = JSON.parse(raw || "[]");
      return Array.isArray(arr) ? arr : [];
    } catch {
      return [];
    }
  }

  function persistQueue() {
    try {
      localStorage.setItem("retrodepot_queue_v1", JSON.stringify(state.queue));
    } catch {
      // ignore storage quota errors
    }
  }

  async function api(url, opts = {}) {
    const resp = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(opts.headers || {}) },
      ...opts,
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      throw new Error(data.error || `Error HTTP ${resp.status}`);
    }
    return data;
  }

  function triggerBlobDownload(content, filename, mime = "text/plain;charset=utf-8") {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ---------------- NAVEGACIÓN ----------------
  function setView(view) {
    if (!VIEW_TITLES[view]) return;
    state.view = view;
    document.querySelectorAll(".view").forEach((el) => el.classList.toggle("active", el.id === `view-${view}`));
    document.querySelectorAll(".nav-item").forEach((btn) => btn.classList.toggle("active", btn.dataset.view === view));
    $("topbarTitle").textContent = VIEW_TITLES[view];
    closeMobileSidebar();

    if (view === "queue") {
      renderQueue();
      refreshScripts();
    } else if (view === "catalog") {
      loadCatalog();
    } else if (view === "profiles") {
      loadProfiles();
    } else if (view === "desktop" && !state.ddRelease) {
      loadDepotDownloaderLatest();
    }
    updateSelectionBar();
  }

  function openMobileSidebar() {
    $("sidebar").classList.add("open");
    $("sidebarOverlay").hidden = false;
  }
  function closeMobileSidebar() {
    $("sidebar").classList.remove("open");
    $("sidebarOverlay").hidden = true;
  }

  // ---------------- BÚSQUEDA Y CARGA DE JUEGO ----------------
  let searchTimer = null;

  async function runSearchDropdown(q) {
    const dd = $("searchDropdown");
    const trimmed = q.trim();
    if (!trimmed) {
      dd.hidden = true;
      return;
    }
    if (/^\d{1,10}$/.test(trimmed)) {
      dd.innerHTML = `<button class="sd-item" data-load-app="${esc(trimmed)}">
        <div class="sd-info">
          <span class="sd-name">Cargar AppID ${esc(trimmed)} directamente</span>
          <span class="sd-meta">Funciona incluso con juegos retirados de la tienda (delisted)</span>
        </div>
      </button>`;
      dd.hidden = false;
      return;
    }
    if (/\/app\/(\d+)/i.test(trimmed)) {
      const m = trimmed.match(/\/app\/(\d+)/i);
      dd.innerHTML = `<button class="sd-item" data-load-app="${esc(m[1])}">
        <div class="sd-info">
          <span class="sd-name">Abrir AppID ${esc(m[1])} desde la URL</span>
          <span class="sd-meta">${esc(trimmed.slice(0, 70))}</span>
        </div>
      </button>`;
      dd.hidden = false;
      return;
    }
    if (trimmed.length < 2) {
      dd.hidden = true;
      return;
    }
    dd.innerHTML = `<div class="sd-empty">Buscando "${esc(trimmed)}" en Steam...</div>`;
    dd.hidden = false;

    try {
      const data = await api(`/api/search?q=${encodeURIComponent(trimmed)}`);
      if ($("searchInput").value.trim() !== trimmed) return;
      if (data.error) {
        dd.innerHTML = `<div class="sd-empty">${esc(data.error)}</div>`;
        return;
      }
      if (!data.items || data.items.length === 0) {
        dd.innerHTML = `<div class="sd-empty">Sin resultados en la tienda de Steam.<br/><small>Si el juego fue retirado, escribe su <strong>AppID numérico</strong> (ej. <code>50300</code>).</small></div>`;
        return;
      }
      dd.innerHTML = data.items
        .map((it) => {
          const plats = [
            it.platforms?.windows ? "WIN" : "",
            it.platforms?.linux ? "LIN" : "",
            it.platforms?.mac ? "MAC" : "",
          ]
            .filter(Boolean)
            .join(" · ");
          return `<button class="sd-item" data-load-app="${esc(it.app_id)}">
            <img src="${esc(it.image)}" alt="" loading="lazy" />
            <div class="sd-info">
              <span class="sd-name">${esc(it.name)}</span>
              <span class="sd-meta">AppID ${esc(it.app_id)}${plats ? " · " + esc(plats) : ""}</span>
            </div>
          </button>`;
        })
        .join("");
    } catch (err) {
      dd.innerHTML = `<div class="sd-empty">Error: ${esc(err.message)}</div>`;
    }
  }

  async function submitSearch() {
    const q = $("searchInput").value.trim();
    if (!q) return;
    const m = q.match(/\/app\/(\d{1,10})/i);
    if (m) {
      $("searchDropdown").hidden = true;
      return loadApp(m[1]);
    }
    if (/^\d{1,10}$/.test(q)) {
      $("searchDropdown").hidden = true;
      return loadApp(q);
    }
    await runSearchDropdown(q);
  }

  async function loadApp(appId) {
    const clean = String(appId || "").trim();
    if (!/^\d{1,10}$/.test(clean)) return;

    $("searchDropdown").hidden = true;
    $("appError").hidden = true;
    $("appContent").hidden = true;
    $("appLoader").hidden = false;

    document.querySelectorAll(".quick-chips .chip").forEach((c) => {
      c.classList.toggle("active-chip", c.dataset.appid === clean);
    });

    try {
      const app = await api(`/api/app/${clean}`);
      state.currentApp = app;
      state.currentBranch = app.branches?.[0]?.name || "public";
      state.activeHistoricalId = null;
      state.selectedDepots.clear();
      state.customManifests = {};
      $("branchFilterInput").value = "";
      $("histFilterInput").value = "";
      renderApp();
      $("appLoader").hidden = true;
      $("appContent").hidden = false;
    } catch (err) {
      $("appLoader").hidden = true;
      $("appError").innerHTML = `<strong>No se pudo cargar el AppID ${esc(clean)}</strong><br/>${esc(err.message)}`;
      $("appError").hidden = false;
    }
  }

  function renderApp() {
    const app = state.currentApp;
    if (!app) return;

    $("gameCover").src = app.image;
    $("gameCover").alt = `Portada de ${app.name}`;
    $("gameHeroBg").style.backgroundImage = `url('${app.image}')`;
    $("gameTitle").textContent = app.name;
    $("gameAppId").textContent = app.app_id;

    const badge = $("gameStoreBadge");
    if (app.delisted_guess) {
      badge.textContent = "Retirado · Solo propietarios";
      badge.className = "store-badge delisted";
    } else {
      badge.textContent = app.is_free ? "En Steam · Gratuito" : "En tienda Steam";
      badge.className = "store-badge listed";
    }

    const subParts = [];
    if (app.developers?.length) subParts.push(app.developers.join(", "));
    if (app.release_date) subParts.push(app.release_date);
    subParts.push(`Carpeta: steamapps/common/${app.installdir}`);
    $("gameSubline").textContent = subParts.join("  ·  ");

    $("gameDesc").textContent =
      app.short_description ||
      (app.delisted_guess
        ? "Este título no tiene ficha activa en la tienda de Steam, pero sus metadatos de depots siguen accesibles para usuarios que ya poseen la licencia."
        : "");
    $("gameDesc").hidden = !$("gameDesc").textContent;

    const tags = [...(app.genres || []), ...(app.platforms || []).map((p) => p.toUpperCase())];
    $("gameTags").innerHTML = tags.map((t) => `<span class="mini-tag">${esc(t)}</span>`).join("");

    const links = app.links || {};
    $("gameLinks").innerHTML = [
      { label: "SteamDB Depots ↗", url: links.steamdb_depots },
      { label: "Historial de parches ↗", url: links.steamdb_patchnotes },
      app.in_store ? { label: "Tienda Steam ↗", url: links.steam_store } : null,
      { label: "PCGamingWiki ↗", url: links.pcgamingwiki },
      { label: "Buscar en GOG ↗", url: links.gog },
    ]
      .filter(Boolean)
      .map((l) => `<a class="ext-link" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label)}</a>`)
      .join("");

    const realDepots = (app.depots || []).filter((d) => !d.is_shared).length;
    const histCount = (app.historical_versions || []).length;
    $("statBranches").textContent = String(app.branches?.length || 0);
    $("statLegacy").textContent = String((app.legacy_branch_count || 0) + histCount);
    $("statDepots").textContent = String(realDepots);
    syncOwnedHeroButton();

    // Ramas
    $("branchFilterInput").hidden = (app.branches?.length || 0) <= 6;
    renderBranches();
    renderInlineBetaCodes();

    // Callout si solo tiene public y no tiene catálogo histórico
    const onlyPublic = (app.legacy_branch_count || 0) === 0 && histCount === 0;
    $("noLegacyCallout").hidden = !onlyPublic;
    $("noLegacySteamDbLink").href = links.steamdb_depots || "#";

    // Versiones históricas + barra de búsqueda web dinámica
    const mainDep = (app.depots || []).find((d) => !d.is_shared && (!d.os || d.os === "windows")) || (app.depots || []).find((d) => !d.is_shared);
    const sdbManifestUrl = mainDep ? mainDep.steamdb_manifests_url : (links.steamdb_depots || "#");
    $("histSteamDbLink").href = sdbManifestUrl;
    $("wsbSteamDb").href = links.steamdb_depots || "#";
    $("wsbPatchnotes").href = links.steamdb_patchnotes || "#";
    $("wsbGuides").href = links.steam_guides || `https://steamcommunity.com/app/${app.app_id}/guides/?searchText=manifest`;
    $("wsbGoogle").href = links.google_manifests || `https://www.google.com/search?q=download_depot+${app.app_id}+manifest`;
    if ($("wsbGithub")) {
      $("wsbGithub").href = links.github_manifests || `https://github.com/search?q=download_depot+${app.app_id}+OR+%22${app.app_id}%22+manifest&type=code`;
    }
    $("wsbSpeedrun").href = links.speedrun || `https://www.speedrun.com/search?q=${encodeURIComponent(app.name || app.app_id)}`;
    $("histFilterInput").hidden = histCount <= 4;
    if ($("mfAppInput")) {
      $("mfAppInput").value = app.app_id;
      renderManifestFinderLinks();
    }
    renderHistoricalVersions();
    renderVersionSteamHelper(false);

    renderDepots();
  }

  function queueBranchWithCode(appId, appName, branch, code) {
    const cleanId = String(appId || "").replace(/\D/g, "");
    const cleanBranch = String(branch || "").trim();
    const cleanCode = String(code || "").trim();
    if (!cleanId || !cleanBranch) {
      toast("Indica AppID y nombre de rama válidos.", "err");
      return;
    }
    if (cleanCode && $("optBranchPwd")) {
      $("optBranchPwd").value = cleanCode;
    }
    addItemToQueue({
      app_id: cleanId,
      app_name: appName || `App ${cleanId}`,
      installdir: appName || `app_${cleanId}`,
      depot_id: "",
      manifest_id: "",
      branch: cleanBranch,
      branch_password: cleanCode,
      label: cleanCode ? `Beta oficial '${cleanBranch}' (con código)` : `Rama '${cleanBranch}'`,
      mode: "branch",
      os: "",
      language: "",
      download_bytes: 0,
      size_bytes: 0,
    });
    toast(`Añadida rama '${cleanBranch}' (${appName || cleanId}) con -branchpassword`, "ok");
    setView("queue");
  }

  function renderInlineBetaCodes() {
    const box = $("betaCodesBanner");
    if (!box) return;
    const codes = state.currentApp?.official_beta_codes || [];
    if (!codes.length) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    box.hidden = false;
    box.innerHTML = codes
      .map((c, idx) => {
        const st = c.status || "active";
        if (st === "active") {
          return `<div class="beta-inline-row">
            <div class="beta-inline-info">
              <strong>Código oficial del desarrollador disponible · Rama <code>${esc(c.branch)}</code></strong>
              <span class="muted">${esc(c.description || c.notes || "")}</span>
            </div>
            <div class="beta-inline-actions">
              <span class="code-pill-mono">${esc(c.code)}</span>
              <button class="btn ghost sm" data-inline-copy="${esc(c.code)}">Copiar</button>
              <button class="btn emerald sm" data-inline-use="${idx}">Usar (-branchpassword) →</button>
            </div>
          </div>`;
        }
        if (st === "portal") {
          return `<div class="beta-inline-row portal">
            <div class="beta-inline-info">
              <strong>Portal oficial de códigos legados (${esc(c.branch)})</strong>
              <span class="muted">${esc(c.description || c.notes || "")}</span>
            </div>
            <div class="beta-inline-actions">
              <a class="btn ghost sm" href="${esc(c.source_url)}" target="_blank" rel="noopener noreferrer">Abrir portal oficial ↗</a>
            </div>
          </div>`;
        }
        return `<div class="beta-inline-row retired">
          <div class="beta-inline-info">
            <strong>Código beta retirado por el desarrollador · <code>${esc(c.branch)}</code></strong>
            <span class="muted">${esc(c.description || c.notes || "")}</span>
          </div>
          <div class="beta-inline-actions">
            <span class="code-pill-mono retired">${esc(c.code || "")}</span>
            ${c.source_url ? `<a class="btn ghost sm" href="${esc(c.source_url)}" target="_blank" rel="noopener noreferrer">Ver aviso ↗</a>` : ""}
          </div>
        </div>`;
      })
      .join("");
  }

  function renderHistoricalVersions() {
    const app = state.currentApp;
    if (!app) return;
    const all = app.historical_versions || [];
    $("histCountPill").textContent = String(all.length);
    const q = ($("histFilterInput").value || "").trim().toLowerCase();
    const list = all.filter(
      (v) =>
        !q ||
        (v.version || "").toLowerCase().includes(q) ||
        (v.label || "").toLowerCase().includes(q) ||
        (v.date || "").toLowerCase().includes(q)
    );
    const grid = $("histGrid");
    const mainDep = (app.depots || []).find((d) => !d.is_shared && (!d.os || d.os === "windows")) || (app.depots || []).find((d) => !d.is_shared);
    const sdbUrl = mainDep ? mainDep.steamdb_manifests_url : (app.links?.steamdb_depots || `https://steamdb.info/app/${app.app_id}/depots/`);
    if (!all.length) {
      const gUrl = `https://www.google.com/search?q=download_depot+${encodeURIComponent(app.app_id)}+manifest`;
      grid.innerHTML = `<div class="hist-empty">
        <div>
          <strong>Aún no hay versiones históricas precargadas para ${esc(app.name)} (AppID ${esc(app.app_id)}).</strong><br/>
          <span>Steam no ofrece una API pública de manifiestos antiguos, pero puedes sacar <strong>todas</strong> sus versiones desde SteamDB (iniciando sesión gratis con Steam para ver más de 10) e importarlas de golpe aquí.</span>
          <div class="hist-empty-actions">
            <button type="button" class="btn guide-pill sm" data-open-find-guide="">? Ver guía paso a paso</button>
            <a class="btn primary sm" href="${esc(sdbUrl)}" target="_blank" rel="noopener noreferrer">Abrir SteamDB Manifests ↗</a>
            <a class="btn ghost sm" href="${esc(gUrl)}" target="_blank" rel="noopener noreferrer">Buscar en Google ↗</a>
            <button type="button" class="btn emerald sm" data-open-bulk-ver="">Importar lista / tabla</button>
          </div>
        </div>
      </div>`;
      return;
    }
    if (!list.length) {
      const gqUrl = `https://www.google.com/search?q=${encodeURIComponent(`download_depot ${app.app_id} ${q}`)}`;
      const ghUrl = `https://github.com/search?q=${encodeURIComponent(`"${app.app_id}" "${q}" manifest`)}&type=code`;
      grid.innerHTML = `<div class="hist-empty">
        <div>
          <span>Ninguna versión precargada coincide con <strong>"${esc(q)}"</strong> en ${esc(app.name)}.</span>
          <div class="hist-empty-actions">
            <button type="button" class="btn guide-pill sm" data-open-find-guide="">? Cómo encontrar "${esc(q)}"</button>
            <a class="btn primary sm" href="${esc(sdbUrl)}" target="_blank" rel="noopener noreferrer">Ver historial en SteamDB ↗</a>
            <a class="btn ghost sm" href="${esc(gqUrl)}" target="_blank" rel="noopener noreferrer">Google: ${esc(q)} ↗</a>
            <a class="btn ghost sm" href="${esc(ghUrl)}" target="_blank" rel="noopener noreferrer">GitHub: ${esc(q)} ↗</a>
            <button type="button" class="btn ghost sm" data-open-add-ver="${esc(q)}">+ Añadir "${esc(q)}"</button>
          </div>
        </div>
      </div>`;
      return;
    }
    const depCountText = (n) => (n === 1 ? "depot" : "depots");
    grid.innerHTML = list
      .map((v) => {
        const isActive = state.activeHistoricalId === v.id;
        const depEntries = Object.entries(v.depots || {});
        const depText = depEntries.length === 1 ? `Depot ${depEntries[0][0]}` : `${depEntries.length} ${depCountText(depEntries.length)}`;
        const osTag = v.os === "multi" ? "MULTI" : (v.os || "win").slice(0, 3).toUpperCase();
        const tagRaw = String(v.tag || "");
        const tagCls = tagRaw === "Mods" ? "mods" : tagRaw === "Speedrun" ? "speedrun" : "clasica";
        const srcBadge = v.is_custom ? "Tuya" : (v.source === "Valve Steam PICS" ? "Steam PICS" : "SteamDB");
        return `<div class="hist-card ${isActive ? "active" : ""}" data-hist-apply="${esc(v.id)}" role="button" tabindex="0">
          <div class="hc-top">
            <span class="hc-ver">${esc(v.version)}</span>
            <span class="hc-badges">
              ${!v.is_custom && tagRaw ? `<span class="hc-tag ${tagCls}">${esc(tagRaw)}</span>` : ""}
              <span class="hc-os">${esc(osTag)}</span>
              <span class="hc-src ${v.is_custom ? "custom" : ""}">${srcBadge}</span>
            </span>
          </div>
          <div class="hc-meta">${esc(v.date || "—")} · ${esc(depText)}</div>
          <div class="hc-label" title="${esc(v.label || v.source)}">${esc(v.label || v.source)}</div>
          <div class="hc-foot">
            <button class="btn ghost sm" data-hist-apply="${esc(v.id)}">${isActive ? "✓ Aplicada" : "Rellenar ID"}</button>
            <div style="display:flex;gap:4px;">
              ${v.is_custom ? `<button class="btn danger-ghost sm" data-hist-del="${esc(v.custom_id)}" title="Borrar">✕</button>` : ""}
              <button class="btn primary sm" data-hist-download="${esc(v.id)}">Descargar →</button>
            </div>
          </div>
        </div>`;
      })
      .join("");
  }

  function _userBetaKeyStorageKey(appId, branch) {
    return `retrodepot_beta_code:${appId}:${branch}`;
  }

  function renderVersionSteamHelper(scrollIntoView = false) {
    const box = $("versionSteamHelper");
    const app = state.currentApp;
    if (!box || !app) {
      if (box) box.hidden = true;
      return;
    }

    const aid = String(app.app_id);
    const name = app.name || `App ${aid}`;
    const steamDetailsUrl = `steam://nav/games/details/${aid}`;
    const steamConsoleUrl = "steam://open/console";
    const codes = app.official_beta_codes || [];

    const findOfficialCode = (branchName) => {
      const bn = String(branchName || "").trim().toLowerCase();
      if (!bn) return null;
      return (
        codes.find((c) => String(c.branch || "").trim().toLowerCase() === bn) ||
        codes.find((c) => c.status === "portal" && bn !== "public") ||
        null
      );
    };

    // Caso A: Versión histórica seleccionada (tarjeta en panel 2)
    if (state.activeHistoricalId) {
      const v = (app.historical_versions || []).find((x) => x.id === state.activeHistoricalId);
      if (!v) {
        box.hidden = true;
        return;
      }
      const depEntries = Object.entries(v.depots || {});
      const cmds = depEntries.map(([did, mid]) => `download_depot ${aid} ${did} ${mid}`);
      const cmdText = cmds.join("\n");

      // Comprobar si esta versión coincide exactamente con una rama oficial viva en Steam
      const cleanVer = String(v.version || "").trim();
      const matchedBranch = (app.branches || []).find(
        (b) =>
          b.name &&
          b.name !== "public" &&
          (b.name.toLowerCase() === cleanVer.toLowerCase() ||
            `v${b.name.toLowerCase()}` === cleanVer.toLowerCase() ||
            (v.label && v.label.toLowerCase().includes(`rama ${b.name.toLowerCase()}`)))
      );
      const offCode = matchedBranch ? findOfficialCode(matchedBranch.name) : findOfficialCode(cleanVer);
      const otherActiveCodes = codes.filter((c) => c.status === "active" && (!offCode || c.code !== offCode.code));

      box.hidden = false;
      if (offCode && offCode.status === "active") {
        box.className = "panel-card vsh-panel vsh-emerald";
        box.innerHTML = `
          <div class="vsh-head">
            <div class="vsh-title-wrap">
              <span class="vsh-badge ok">🔑 Código beta oficial de Steam</span>
              <h3 class="vsh-title">${esc(name)} · ${esc(cleanVer)} (rama <code>${esc(offCode.branch)}</code>)</h3>
              <p class="vsh-sub">${esc(offCode.description || "Código oficial publicado por el desarrollador para desbloquear esta versión dentro de Steam.")}</p>
            </div>
            <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
          </div>
          <div class="vsh-code-box">
            <div>
              <div class="muted" style="font-size:11px;margin-bottom:2px;">Código de acceso privado (Steam → Propiedades → Betas):</div>
              <div class="vsh-key-big">${esc(offCode.code)}</div>
            </div>
            <button type="button" class="btn emerald sm" data-vsh-copy="${esc(offCode.code)}" data-vsh-copy-msg="Código beta oficial copiado">Copiar código</button>
          </div>
          <ol class="vsh-steps">
            <li>En Steam, haz clic derecho en <strong>${esc(name)}</strong> → <strong>Propiedades</strong> → pestaña <strong>Betas</strong>.</li>
            <li>Pega <code>${esc(offCode.code)}</code> en <strong>Betas privadas</strong> y pulsa <strong>Comprobar código</strong>.</li>
            <li>Elige la rama <code>${esc(offCode.branch)}</code> y Steam la descargará automáticamente.</li>
          </ol>
          <div class="vsh-actions">
            <a class="btn ghost sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
            <button type="button" class="btn primary sm" data-vsh-queue-code="${esc(offCode.branch)}" data-vsh-code-val="${esc(offCode.code)}">Descargar con DepotDownloader (-branchpassword) →</button>
          </div>`;
      } else if (matchedBranch && !matchedBranch.pwdrequired) {
        box.className = "panel-card vsh-panel vsh-emerald";
        box.innerHTML = `
          <div class="vsh-head">
            <div class="vsh-title-wrap">
              <span class="vsh-badge ok">✓ Directo en Steam (sin código privado)</span>
              <h3 class="vsh-title">${esc(name)} · ${esc(cleanVer)} — rama oficial <code>${esc(matchedBranch.name)}</code></h3>
              <p class="vsh-sub">Esta versión está publicada abiertamente por el desarrollador en Steam: <strong>no necesita contraseña ni clave privada</strong>.</p>
            </div>
            <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
          </div>
          <ol class="vsh-steps">
            <li>En Steam, clic derecho en <strong>${esc(name)}</strong> → <strong>Propiedades → Betas</strong>.</li>
            <li>En <strong>Participación en betas</strong>, selecciona <code>${esc(matchedBranch.name)}</code> (deja el código vacío).</li>
            <li>Steam cambiará a esa versión al instante.</li>
          </ol>
          <div class="vsh-actions">
            <a class="btn emerald sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
            <button type="button" class="btn ghost sm" data-vsh-copy="${esc(matchedBranch.name)}" data-vsh-copy-msg="Nombre de rama copiado">Copiar rama</button>
            <button type="button" class="btn primary sm" data-vsh-dl-hist="${esc(v.id)}">O descargar copia aparte (DepotDownloader) →</button>
          </div>`;
      } else {
        const extraCodeHtml = otherActiveCodes.length
          ? `<div class="vsh-note-small">ℹ Este juego sí tiene otro código beta oficial publicado: ${otherActiveCodes
              .map(
                (c) =>
                  `rama <code>${esc(c.branch)}</code> → <code>${esc(c.code)}</code> <button type="button" class="inline-link-btn" data-vsh-copy="${esc(c.code)}" data-vsh-copy-msg="Código copiado">copiar</button>`
              )
              .join(" · ")}.</div>`
          : "";
        box.className = "panel-card vsh-panel";
        box.innerHTML = `
          <div class="vsh-head">
            <div class="vsh-title-wrap">
              <span class="vsh-badge info">⬇ Descarga desde Steam (sin clave beta privada)</span>
              <h3 class="vsh-title">${esc(name)} · ${esc(cleanVer)}${v.date ? ` <span class="muted" style="font-weight:400;font-size:12.5px;">(${esc(v.date)})</span>` : ""}</h3>
              <p class="vsh-sub">Esta versión es un <strong>parche histórico por ManifestID</strong>: <strong>no existe código/key privada</strong> en <em>«Propiedades → Betas»</em> porque el desarrollador no la publicó como rama beta (Steam nunca genera claves privadas para manifiestos antiguos). La forma más rápida directo en Steam es la <strong>Consola oficial</strong>:</p>
            </div>
            <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
          </div>
          <div class="vsh-code-box">
            <pre class="vsh-cmd-pre">${esc(cmdText)}</pre>
            <button type="button" class="btn primary sm" data-vsh-copy="${esc(cmdText)}" data-vsh-copy-msg="Comando(s) download_depot copiados">Copiar comando${cmds.length > 1 ? "s" : ""}</button>
          </div>
          <div class="vsh-actions">
            <a class="btn emerald sm" href="${esc(steamConsoleUrl)}">1. Abrir Consola de Steam ↗</a>
            <button type="button" class="btn ghost sm" data-vsh-copy="${esc(cmdText)}" data-vsh-copy-msg="Comando(s) download_depot copiados">2. Copiar download_depot</button>
            <button type="button" class="btn primary sm" data-vsh-dl-hist="${esc(v.id)}">3. Descargar con DepotDownloader (recomendado) →</button>
            <a class="btn ghost sm" href="${esc(steamDetailsUrl)}">Ver juego en Steam ↗</a>
          </div>
          <div class="vsh-note-small">
            💡 Pega el comando en la pestaña <strong>Console</strong> de Steam y pulsa Enter. Si Steam muestra <em>«Manifest not available»</em> (pasa con parches antiguos), usa el botón <strong>DepotDownloader</strong> (con tu sesión guardada en <code>C:\\Games\\RetroDepot\\cuenta_steam.cfg</code> sin repetir QR).
          </div>
          ${extraCodeHtml}`;
      }
      if (scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "nearest" });
      return;
    }

    // Caso B: Rama seleccionada en panel 1 (ocultar si es 'public' por defecto para no saturar, salvo que pidan scroll)
    const br = (app.branches || []).find((b) => b.name === state.currentBranch);
    if (!br || (br.name === "public" && !scrollIntoView)) {
      // Si el juego tiene un código oficial activo visible, dejarlo al banner; si no, ocultar hasta elegir versión
      box.hidden = true;
      return;
    }

    const offCode = findOfficialCode(br.name);
    box.hidden = false;

    if (offCode && offCode.status === "active") {
      box.className = "panel-card vsh-panel vsh-emerald";
      box.innerHTML = `
        <div class="vsh-head">
          <div class="vsh-title-wrap">
            <span class="vsh-badge ok">🔑 Código beta oficial de Steam disponible</span>
            <h3 class="vsh-title">${esc(name)} · Rama <code>${esc(br.name)}</code></h3>
            <p class="vsh-sub">${esc(offCode.description || "Código oficial publicado por el desarrollador.")}</p>
          </div>
          <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
        </div>
        <div class="vsh-code-box">
          <div>
            <div class="muted" style="font-size:11px;margin-bottom:2px;">Código de acceso privado oficial (Steam → Propiedades → Betas):</div>
            <div class="vsh-key-big">${esc(offCode.code)}</div>
          </div>
          <button type="button" class="btn emerald sm" data-vsh-copy="${esc(offCode.code)}" data-vsh-copy-msg="Código beta oficial copiado">Copiar código</button>
        </div>
        <ol class="vsh-steps">
          <li>Abre Steam → clic derecho en <strong>${esc(name)}</strong> → <strong>Propiedades → Betas</strong>.</li>
          <li>Pega <code>${esc(offCode.code)}</code> en <strong>Betas privadas</strong> y pulsa <strong>Comprobar código</strong>.</li>
          <li>Selecciona la rama <code>${esc(offCode.branch)}</code>.</li>
        </ol>
        <div class="vsh-actions">
          <a class="btn ghost sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
          <button type="button" class="btn primary sm" data-vsh-queue-code="${esc(br.name)}" data-vsh-code-val="${esc(offCode.code)}">Usar con DepotDownloader (-branchpassword) →</button>
        </div>`;
    } else if (offCode && offCode.status === "portal") {
      box.className = "panel-card vsh-panel vsh-amber";
      box.innerHTML = `
        <div class="vsh-head">
          <div class="vsh-title-wrap">
            <span class="vsh-badge warn">🔑 Clave en portal oficial del desarrollador</span>
            <h3 class="vsh-title">${esc(name)} · Rama <code>${esc(br.name)}</code></h3>
            <p class="vsh-sub">${esc(offCode.description || "El desarrollador entrega las claves de versiones legadas desde su portal oficial tras vincular tu cuenta Steam.")}</p>
          </div>
          <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
        </div>
        <div class="vsh-actions">
          <a class="btn primary sm" href="${esc(offCode.source_url)}" target="_blank" rel="noopener noreferrer">Obtener código en portal oficial ↗</a>
          <a class="btn ghost sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
        </div>`;
    } else if (br.pwdrequired) {
      let savedOwn = "";
      try {
        savedOwn = localStorage.getItem(_userBetaKeyStorageKey(aid, br.name)) || "";
      } catch {}
      box.className = "panel-card vsh-panel vsh-amber";
      box.innerHTML = `
        <div class="vsh-head">
          <div class="vsh-title-wrap">
            <span class="vsh-badge warn">🔒 Rama privada (sin código público)</span>
            <h3 class="vsh-title">${esc(name)} · Rama <code>${esc(br.name)}</code></h3>
            <p class="vsh-sub">Esta rama está protegida con contraseña por el desarrollador y <strong>no existe ningún código público verificado</strong>. Valve comprueba las contraseñas en sus servidores, por lo que ninguna app puede verla ni generarla si el estudio no la publicó.</p>
          </div>
          <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
        </div>
        <div class="vsh-own-row">
          <input id="vshOwnCodeInput" class="input-sm" type="text" value="${esc(savedOwn)}" placeholder="Si tienes el código oficial del estudio (Discord/Patreon), pégalo aquí..." autocomplete="off" />
          <button type="button" class="btn ghost sm" data-vsh-save-own="${esc(br.name)}">Guardar en este navegador</button>
          <button type="button" class="btn primary sm" data-vsh-use-own="${esc(br.name)}">Usar (-branchpassword) →</button>
        </div>
        <div class="vsh-actions">
          <a class="btn ghost sm" href="${esc(`https://www.google.com/search?q=${encodeURIComponent(`${name} steam beta code "${br.name}"`)}`)}" target="_blank" rel="noopener noreferrer">Buscar si el dev publicó el código ↗</a>
          <a class="btn ghost sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
        </div>`;
    } else {
      box.className = "panel-card vsh-panel vsh-emerald";
      box.innerHTML = `
        <div class="vsh-head">
          <div class="vsh-title-wrap">
            <span class="vsh-badge ok">✓ Rama pública en Steam (no necesita código privado)</span>
            <h3 class="vsh-title">${esc(name)} · Rama <code>${esc(br.name)}</code>${br.buildid ? ` <span class="muted" style="font-weight:400;font-size:12px;">Build ${esc(br.buildid)}</span>` : ""}</h3>
            <p class="vsh-sub">${br.name === "public" ? "Es la versión actual por defecto en Steam (Participación en betas → Ninguna)." : "Puedes cambiar a esta versión directamente dentro de Steam sin contraseña ni consola:"}</p>
          </div>
          <button type="button" class="icon-btn" data-vsh-close="" aria-label="Ocultar">✕</button>
        </div>
        ${br.name !== "public" ? `<ol class="vsh-steps">
          <li>En Steam, clic derecho en <strong>${esc(name)}</strong> → <strong>Propiedades → Betas</strong>.</li>
          <li>En <strong>Participación en betas</strong>, elige <code>${esc(br.name)}</code> (no pide código).</li>
        </ol>` : ""}
        <div class="vsh-actions">
          <a class="btn emerald sm" href="${esc(steamDetailsUrl)}">Abrir juego en Steam ↗</a>
          <button type="button" class="btn ghost sm" data-vsh-copy="${esc(br.name)}" data-vsh-copy-msg="Nombre de rama copiado">Copiar rama</button>
          <button type="button" class="btn primary sm" data-vsh-queue-code="${esc(br.name)}" data-vsh-code-val="">Descargar copia aparte (DepotDownloader) →</button>
        </div>`;
    }
    if (scrollIntoView) box.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  function applyHistoricalVersion(histId, queueAndGo = false) {
    const app = state.currentApp;
    if (!app) return;
    const v = (app.historical_versions || []).find((x) => x.id === histId);
    if (!v) return;
    state.activeHistoricalId = v.id;
    state.customManifests = {};
    state.selectedDepots.clear();
    const depEntries = Object.entries(v.depots || {});
    for (const [did, mid] of depEntries) {
      state.customManifests[did] = String(mid);
      state.selectedDepots.add(did);
    }
    renderHistoricalVersions();
    renderVersionSteamHelper(!queueAndGo);
    renderDepots();
    if (queueAndGo) {
      let added = 0;
      for (const [did, mid] of depEntries) {
        const dMeta = (app.depots || []).find((x) => x.depot_id === did);
        const ok = addItemToQueue(
          {
            app_id: app.app_id,
            app_name: app.name,
            installdir: app.installdir,
            depot_id: did,
            manifest_id: String(mid),
            branch: v.version,
            label: `${v.version}${dMeta ? " · " + dMeta.name : ""}`,
            mode: "manifest",
            os: v.os || dMeta?.os || "windows",
            language: dMeta?.language || "",
            download_bytes: 0,
            size_bytes: 0,
          },
          true
        );
        if (ok) added++;
      }
      state.selectedDepots.clear();
      renderDepots();
      toast(`${app.name} ${v.version} lista en Cola y Scripts${added ? "" : " (ya estaba)"}`, "ok");
      setView("queue");
    } else {
      toast(`ManifestID de ${v.version} rellenado en la tabla de depots`, "ok");
    }
  }

  function renderBranches() {
    const app = state.currentApp;
    if (!app) return;
    const q = ($("branchFilterInput").value || "").trim().toLowerCase();
    const list = (app.branches || []).filter(
      (b) => !q || b.name.toLowerCase().includes(q) || (b.description || "").toLowerCase().includes(q) || (b.buildid || "").includes(q)
    );
    $("activeBranchLabel").textContent = state.currentBranch;

    if (!list.length) {
      $("branchesGrid").innerHTML = `<div class="muted" style="grid-column:1/-1;padding:10px;">No hay ramas que coincidan con "${esc(q)}".</div>`;
      return;
    }

    $("branchesGrid").innerHTML = list
      .map((b) => {
        const active = b.name === state.currentBranch;
        const offMatch = (app.official_beta_codes || []).find(
          (c) => c.status === "active" && String(c.branch || "").trim().toLowerCase() === String(b.name || "").trim().toLowerCase()
        );
        const badgeHtml = b.is_public
          ? `<span class="bc-badge pub">Actual</span>`
          : offMatch
          ? `<span class="bc-badge pub" title="Código oficial verificado: ${esc(offMatch.code)}">🔑 Código oficial</span>`
          : b.pwdrequired
          ? `<span class="bc-badge locked">Privada</span>`
          : `<span class="bc-badge legacy">Sin clave</span>`;
        return `<button class="branch-card ${active ? "active" : ""}" data-branch="${esc(b.name)}">
          <div class="bc-top">
            <span class="bc-name" title="${esc(b.name)}">${esc(b.name)}</span>
            ${badgeHtml}
          </div>
          <div class="bc-meta">Build ${esc(b.buildid || "—")} · ${esc(fmtDate(b.timeupdated))}</div>
          ${b.description ? `<div class="bc-desc" title="${esc(b.description)}">${esc(b.description)}</div>` : ""}
        </button>`;
      })
      .join("");
  }

  function getVisibleDepots() {
    const app = state.currentApp;
    if (!app) return [];
    return (app.depots || []).filter((d) => {
      if (d.is_shared && !state.showRedist) return false;
      if (state.spanishOnly && d.language && !["spanish", "latam", "english"].includes(d.language)) return false;
      const os = d.os || "";
      if (state.osFilter === "windows" && os && !os.includes("windows")) return false;
      if (state.osFilter === "linux" && os && !os.includes("linux")) return false;
      if (state.osFilter === "macos" && os && !os.includes("macos")) return false;
      if (state.osFilter === "common" && os) return false;
      return true;
    });
  }

  function getDepotManifest(depot) {
    const br = state.currentBranch;
    const m = depot.manifests?.[br] || depot.manifests?.public || null;
    const defaultGid = m?.gid || "";
    const hasCustom = Object.prototype.hasOwnProperty.call(state.customManifests, depot.depot_id);
    const gid = hasCustom ? state.customManifests[depot.depot_id] : defaultGid;
    return {
      gid,
      defaultGid,
      edited: hasCustom && gid !== defaultGid,
      download: m?.download || 0,
      size: m?.size || 0,
      fromFallback: !depot.manifests?.[br] && Boolean(depot.manifests?.public) && br !== "public",
    };
  }

  function isDepotInQueue(appId, depotId, manifestId) {
    return state.queue.some(
      (q) => q.app_id === appId && q.depot_id === depotId && (q.manifest_id || "") === (manifestId || "") && q.mode !== "branch"
    );
  }

  function renderDepots() {
    const app = state.currentApp;
    if (!app) return;
    const rows = getVisibleDepots();
    $("depotCountPill").textContent = String(rows.length);

    const tbody = $("depotsTbody");
    if (!rows.length) {
      tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;padding:24px;color:var(--text-sub);">No hay depots visibles con los filtros actuales.</td></tr>`;
      $("selectAllDepots").checked = false;
      updateSelectionBar();
      return;
    }

    tbody.innerHTML = rows
      .map((d) => {
        const mi = getDepotManifest(d);
        const checked = state.selectedDepots.has(d.depot_id);
        const queued = isDepotInQueue(app.app_id, d.depot_id, mi.gid);
        const isEs = d.language === "spanish" || d.language === "latam";
        const roleCls = isEs ? "spanish" : d.role;
        const osLabel = d.os ? `${d.os.toUpperCase()}${d.arch ? " " + d.arch + "b" : ""}` : "Común";
        return `<tr class="${checked ? "row-selected" : ""}" data-depot-row="${esc(d.depot_id)}">
          <td class="col-check">
            <input type="checkbox" class="depot-check" data-depot-id="${esc(d.depot_id)}" ${checked ? "checked" : ""} />
          </td>
          <td>
            <button class="depot-id-btn" data-copy="${esc(d.depot_id)}" title="Copiar DepotID">${esc(d.depot_id)}</button>
          </td>
          <td>
            <span class="role-badge ${esc(roleCls)}">${esc(d.name)}</span>
            ${mi.fromFallback ? `<small class="muted" style="display:block;font-size:10.5px;margin-top:2px;">usa manifest de public</small>` : ""}
          </td>
          <td><span class="os-pill">${esc(osLabel)}</span></td>
          <td class="num">${esc(fmtBytes(mi.download))}</td>
          <td class="num">${esc(fmtBytes(mi.size))}</td>
          <td>
            <div class="manifest-cell">
              <input
                type="text"
                class="manifest-input ${mi.edited ? "edited" : ""}"
                data-manifest-input="${esc(d.depot_id)}"
                value="${esc(mi.gid)}"
                placeholder="Pega ManifestID de SteamDB"
                title="${mi.edited ? "Manifest personalizado" : "Manifest de la rama " + state.currentBranch}"
              />
              <a class="hist-link" href="${esc(d.steamdb_manifests_url)}" target="_blank" rel="noopener noreferrer" title="Ver fechas y ManifestIDs históricos en SteamDB">Historial ↗</a>
            </div>
          </td>
          <td class="col-act">
            <button class="btn sm ${queued ? "in-queue" : "ghost"}" data-add-depot="${esc(d.depot_id)}">
              ${queued ? "✓ En cola" : "+ Cola"}
            </button>
          </td>
        </tr>`;
      })
      .join("");

    const allVisChecked = rows.length > 0 && rows.every((d) => state.selectedDepots.has(d.depot_id));
    $("selectAllDepots").checked = allVisChecked;
    updateSelectionBar();
  }

  function updateSelectionBar() {
    const bar = $("selectionBar");
    if (state.view !== "explore" || !state.currentApp || state.selectedDepots.size === 0) {
      bar.hidden = true;
      return;
    }
    let dl = 0;
    let sz = 0;
    for (const did of state.selectedDepots) {
      const d = (state.currentApp.depots || []).find((x) => x.depot_id === did);
      if (d) {
        const mi = getDepotManifest(d);
        dl += mi.download;
        sz += mi.size;
      }
    }
    const n = state.selectedDepots.size;
    $("selCountText").textContent = `${n} ${n === 1 ? "depot seleccionado" : "depots seleccionados"}`;
    $("selSizeText").textContent = dl > 0 ? `≈ ${fmtBytes(dl)} descarga · ${fmtBytes(sz)} en disco` : "";
    bar.hidden = false;
  }

  function makeQueueItemFromDepot(depot) {
    const app = state.currentApp;
    const mi = getDepotManifest(depot);
    return {
      app_id: app.app_id,
      app_name: app.name,
      installdir: app.installdir,
      depot_id: depot.depot_id,
      manifest_id: mi.gid.trim(),
      branch: mi.edited ? "custom" : state.currentBranch,
      label: depot.name,
      mode: "manifest",
      os: depot.os,
      language: depot.language,
      download_bytes: mi.edited ? 0 : mi.download,
      size_bytes: mi.edited ? 0 : mi.size,
    };
  }

  function addItemToQueue(item, silent = false) {
    const dup = state.queue.find(
      (q) =>
        q.app_id === item.app_id &&
        q.mode === item.mode &&
        (item.mode === "branch"
          ? q.branch === item.branch
          : q.depot_id === item.depot_id && (q.manifest_id || "") === (item.manifest_id || ""))
    );
    if (dup) {
      if (!silent) toast("Ese elemento ya estaba en la cola.");
      return false;
    }
    state.queue.push(item);
    persistQueue();
    updateQueueBadges();
    if (!silent) toast(`Añadido: ${item.app_name} (${item.mode === "branch" ? "rama " + item.branch : "depot " + item.depot_id})`, "ok");
    return true;
  }

  function updateQueueBadges() {
    const n = state.queue.length;
    $("topbarQueueCount").textContent = String(n);
    const nb = $("navQueueBadge");
    nb.textContent = String(n);
    nb.hidden = n === 0;
    $("queueCountPill").textContent = String(n);
    $("openSaveProfileBtn").disabled = n === 0;
    $("clearQueueBtn").disabled = n === 0;
    $("copyScriptBtn").disabled = n === 0;
    $("downloadScriptBtn").disabled = n === 0;
  }

  // ---------------- COLA Y SCRIPTS ----------------
  function getOptions() {
    const authMode = document.querySelector('input[name="authMode"]:checked')?.value || "saved";
    return {
      auth_mode: authMode,
      username: $("optUsername").value.trim(),
      output_dir_win: $("optOutWin").value.trim() || "C:\\Games\\RetroDepot",
      output_dir_unix: $("optOutUnix").value.trim() || "~/Games/RetroDepot",
      steam_dir_win: $("optSteamWin").value.trim() || "C:\\Program Files (x86)\\Steam",
      steam_dir_unix: $("optSteamUnix").value.trim() || "~/.local/share/Steam",
      max_downloads: Number($("optMaxDl").value || 8),
      branch_os: $("optBranchOs").value,
      branch_arch: $("optBranchArch").value,
      branch_lang: $("optBranchLang").value,
      branch_password: $("optBranchPwd").value.trim(),
      all_archs: $("optAllArchs").checked,
      all_languages: $("optAllLangs").checked,
      all_platforms: $("optAllPlats").checked,
      combine_depots: $("optCombine").checked,
      validate: $("optValidate").checked,
      remember_password: authMode === "saved" ? true : $("optRemember").checked,
      auto_install_dd: $("optAutoDd").checked,
      create_backup: $("optBackup").checked,
      lock_acf: $("optLockAcf").checked,
      no_mobile: $("optNoMobile").checked,
      manifest_only: $("optManifestOnly").checked,
      filelist: $("optFilelist").value,
    };
  }

  function updateSavedCfgPreview() {
    const outWin = ($("optOutWin")?.value || "C:\\Games\\RetroDepot").trim().replace(/\\+$/, "") || "C:\\Games\\RetroDepot";
    if ($("savedCfgPathPreview")) {
      $("savedCfgPathPreview").textContent = `${outWin}\\cuenta_steam.cfg`;
    }
    if ($("downloadAccountSetupBtn")) {
      $("downloadAccountSetupBtn").href = `/api/download/account-setup-bat?dir=${encodeURIComponent(outWin)}`;
    }
  }

  function syncAuthVisibility() {
    const mode = document.querySelector('input[name="authMode"]:checked')?.value || "saved";
    document.querySelectorAll("#authModeGroup .radio-card").forEach((lbl) => {
      const inp = lbl.querySelector("input");
      lbl.classList.toggle("active", inp.value === mode);
    });
    if ($("savedAccountCallout")) $("savedAccountCallout").hidden = mode !== "saved";
    $("usernameFieldWrap").hidden = mode !== "username" && mode !== "saved";
    if ($("optUsernameLabel")) {
      $("optUsernameLabel").innerHTML =
        mode === "saved"
          ? "Usuario de Steam (opcional aquí — si lo dejas vacío, el script te lo pide 1 vez y lo guarda en <code>cuenta_steam.cfg</code>)"
          : "Nombre de usuario de Steam (no el correo ni el apodo)";
    }
    $("optNoMobileWrap").hidden = mode !== "username";
    if (mode === "saved") {
      $("optRemember").checked = true;
      $("optRemember").disabled = true;
    } else if (mode === "anonymous") {
      $("optRemember").checked = false;
      $("optRemember").disabled = true;
    } else {
      $("optRemember").disabled = false;
    }
    updateSavedCfgPreview();
  }

  function openFindVersionGuideModal(searchHint = "") {
    const app = state.currentApp;
    const aid = app?.app_id || "945360";
    const name = app?.name || "Among Us";
    const mainDep =
      (app?.depots || []).find((d) => !d.is_shared && (!d.os || d.os === "windows")) ||
      (app?.depots || []).find((d) => !d.is_shared);
    const did = mainDep?.depot_id || (aid === "945360" ? "945361" : "");
    const extraQ = searchHint ? ` ${searchHint}` : "";

    $("fgGameName").textContent = name;
    $("fgAppId").textContent = aid;
    $("fgDepotPill").hidden = !did;
    if (did) $("fgDepotId").textContent = did;

    $("fgLinkPatchnotes").href = `https://steamdb.info/app/${aid}/patchnotes/`;
    $("fgLinkDepots").href = `https://steamdb.info/app/${aid}/depots/`;
    $("fgLinkManifests").href = did
      ? `https://steamdb.info/depot/${did}/manifests/`
      : `https://steamdb.info/app/${aid}/depots/`;
    $("fgLinkGuides").href = `https://steamcommunity.com/app/${aid}/guides/?searchText=${encodeURIComponent(searchHint || "manifest")}`;
    $("fgLinkGoogle").href = `https://www.google.com/search?q=${encodeURIComponent(`download_depot ${aid}${did ? " " + did : ""}${extraQ} manifest`)}`;
    $("fgLinkGithub").href = `https://github.com/search?q=${encodeURIComponent(`"${did || aid}"${extraQ ? ` "${searchHint}"` : ""} manifest`)}&type=code`;
    $("fgLinkSpeedrun").href = `https://www.speedrun.com/search?q=${encodeURIComponent(name)}`;
    $("fgLinkPcgw").href = `https://www.pcgamingwiki.com/wiki/Special:Search?search=${encodeURIComponent(name)}`;

    const hasApp = Boolean(state.currentApp);
    $("fgActionAddOne").disabled = !hasApp;
    $("fgActionImportBulk").disabled = !hasApp;
    $("findVersionModal").hidden = false;
  }

  function renderManifestFinderLinks() {
    const box = $("mfLinksRow");
    if (!box) return;
    const rawApp = ($("mfAppInput")?.value || "").trim() || "945360";
    const rawVer = ($("mfVerInput")?.value || "").trim();
    const isId = /^\d{1,10}$/.test(rawApp);
    const vPart = rawVer ? ` ${rawVer}` : "";
    const links = [
      isId
        ? { label: `SteamDB Depots (${rawApp}) ↗`, url: `https://steamdb.info/app/${rawApp}/depots/`, cls: "btn primary sm" }
        : { label: `Buscar en SteamDB ↗`, url: `https://steamdb.info/search/?a=all&q=${encodeURIComponent(rawApp)}`, cls: "btn primary sm" },
      isId
        ? { label: "Notas de parche SteamDB ↗", url: `https://steamdb.info/app/${rawApp}/patchnotes/`, cls: "btn ghost sm" }
        : null,
      { label: "Google: download_depot ↗", url: `https://www.google.com/search?q=${encodeURIComponent(`download_depot ${rawApp}${vPart} manifest`)}`, cls: "btn ghost sm" },
      { label: "GitHub (listas mods / JSON) ↗", url: `https://github.com/search?q=${encodeURIComponent(`"${rawApp}"${rawVer ? ` "${rawVer}"` : ""} manifest`)}&type=code`, cls: "btn ghost sm" },
      isId
        ? { label: "Guías de Steam ↗", url: `https://steamcommunity.com/app/${rawApp}/guides/?searchText=${encodeURIComponent(rawVer || "manifest")}`, cls: "btn ghost sm" }
        : { label: "Guías de Steam ↗", url: `https://www.google.com/search?q=${encodeURIComponent(`site:steamcommunity.com/sharedfiles ${rawApp}${vPart} download_depot`)}`, cls: "btn ghost sm" },
      { label: "Speedrun.com ↗", url: `https://www.speedrun.com/search?q=${encodeURIComponent(rawApp)}`, cls: "btn ghost sm" },
    ].filter(Boolean);
    box.innerHTML = links
      .map((l) => `<a class="${l.cls}" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label)}</a>`)
      .join("");
  }

  function renderQueue() {
    updateQueueBadges();
    const box = $("queueList");
    if (!state.queue.length) {
      $("queueSummarySub").textContent = "Sin elementos añadidos todavía.";
      box.innerHTML = `<div class="empty-state">
        <strong>Tu cola está vacía</strong>
        <p class="sm-p">Selecciona depots desde <em>Explorar y Depots</em>, carga un perfil guardado o añade una entrada manual.</p>
        <div style="display:flex;gap:8px;justify-content:center;margin-top:10px;">
          <button class="btn primary sm" id="goExploreEmptyBtn">Ir a Explorar</button>
          <button class="btn ghost sm" id="goProfilesEmptyBtn">Ver perfiles de ejemplo</button>
        </div>
      </div>`;
      $("goExploreEmptyBtn")?.addEventListener("click", () => setView("explore"));
      $("goProfilesEmptyBtn")?.addEventListener("click", () => setView("profiles"));
      return;
    }

    const totalDl = state.queue.reduce((acc, x) => acc + (Number(x.download_bytes) || 0), 0);
    const totalSz = state.queue.reduce((acc, x) => acc + (Number(x.size_bytes) || 0), 0);
    $("queueSummarySub").textContent =
      totalDl > 0
        ? `${state.queue.length} elemento(s) · ≈ ${fmtBytes(totalDl)} descarga · ${fmtBytes(totalSz)} en disco`
        : `${state.queue.length} elemento(s) en cola`;

    box.innerHTML = state.queue
      .map((it, idx) => {
        const isBranch = it.mode === "branch" || !it.depot_id;
        return `<div class="q-item">
          <img src="/api/image/${esc(it.app_id)}" alt="" loading="lazy" />
          <div>
            <div class="q-title">
              <span>${esc(it.app_name)}</span>
              <span class="mini-tag">${isBranch ? "RAMA" : "DEPOT"}</span>
              <span class="muted" style="font-weight:400;font-size:11.6px;">${esc(it.label || "")}</span>
            </div>
            <div class="q-sub">
              <span>App ${esc(it.app_id)}</span>
              ${
                isBranch
                  ? `<span>· -branch <strong>${esc(it.branch)}</strong></span>`
                  : `<span>· Depot <strong>${esc(it.depot_id)}</strong></span>
                     <span>· Manifest:</span>
                     <input type="text" class="q-manifest-edit" data-q-manifest="${idx}" value="${esc(it.manifest_id || "")}" placeholder="(último)" />`
              }
              ${it.download_bytes > 0 ? `<span>· ${esc(fmtBytes(it.download_bytes))}</span>` : ""}
            </div>
          </div>
          <button class="icon-btn" data-q-remove="${idx}" title="Quitar de la cola" aria-label="Quitar">
            <svg viewBox="0 0 24 24" width="16" height="16" stroke="currentColor" stroke-width="2" fill="none"><path d="M18 6L6 18M6 6l12 12"/></svg>
          </button>
        </div>`;
      })
      .join("");
  }

  let genTimer = null;
  function scheduleScriptsRefresh() {
    clearTimeout(genTimer);
    genTimer = setTimeout(refreshScripts, 140);
  }

  async function refreshScripts() {
    if (!state.queue.length) {
      state.generated = null;
      renderScriptPreview();
      return;
    }
    try {
      state.generated = await api("/api/generate", {
        method: "POST",
        body: JSON.stringify({ items: state.queue, options: getOptions() }),
      });
      renderScriptPreview();
    } catch (err) {
      toast(`Error generando script: ${err.message}`, "err");
    }
  }

  function getActiveScriptPayload() {
    const g = state.generated;
    const baseApp = state.queue[0]?.app_id || "steam";
    const map = {
      ps1: { content: g?.ps1 || "", filename: `retrodepot_${baseApp}.ps1`, dlFmt: "ps1" },
      bat: { content: g?.bat || "", filename: `retrodepot_${baseApp}.bat`, dlFmt: "bat" },
      sh: { content: g?.sh || "", filename: `retrodepot_${baseApp}.sh`, dlFmt: "sh" },
      quick: { content: g?.quick_cli || "", filename: `retrodepot_${baseApp}_cli.txt`, dlFmt: null },
      console: { content: g?.steam_console?.text || "", filename: `steam_console_${baseApp}.txt`, dlFmt: "console" },
      undo_bat: { content: g?.undo_bat || "", filename: `desbloquear_acf_${baseApp}.bat`, dlFmt: "undo_bat" },
      undo_sh: { content: g?.undo_sh || "", filename: `desbloquear_acf_${baseApp}.sh`, dlFmt: "undo_sh" },
    };
    return map[state.activeScriptTab] || map.ps1;
  }

  function renderScriptPreview() {
    const tab = state.activeScriptTab;
    document.querySelectorAll("#scriptTabs .stab").forEach((b) => b.classList.toggle("active", b.dataset.fmt === tab));
    $("consoleCallout").hidden = tab !== "console";

    const g = state.generated;
    if (!g || g.empty) {
      $("scriptWarnings").hidden = true;
      $("codeFilename").textContent = "sin_datos";
      $("codeLines").textContent = "0 líneas";
      $("scriptMetaSub").textContent = "Añade elementos a la cola para generar los scripts.";
      $("scriptPreview").textContent = '# Añade al menos un depot o rama desde "Explorar y Depots" para generar tus scripts.';
      return;
    }

    const warns = [...(g.warnings || []), ...(tab === "console" ? g.steam_console?.warnings || [] : [])];
    const wBox = $("scriptWarnings");
    if (warns.length) {
      wBox.innerHTML = warns.map((w) => `<div>⚠ ${esc(w)}</div>`).join("");
      wBox.hidden = false;
    } else {
      wBox.hidden = true;
    }

    const payload = getActiveScriptPayload();
    const txt = payload.content || (tab === "console" ? "# Ningún comando download_depot aplicable (revisa los avisos arriba)." : "");
    $("codeFilename").textContent = payload.filename;
    const lines = txt ? txt.split(/\r?\n/).length : 0;
    $("codeLines").textContent = `${lines} ${lines === 1 ? "línea" : "líneas"}`;
    const tot = g.totals || {};
    $("scriptMetaSub").textContent = `${tot.apps || 1} juego(s) · ${tot.count || 0} entrada(s)${
      tot.download_bytes > 0 ? " · ≈ " + fmtBytes(tot.download_bytes) : ""
    }`;
    $("scriptPreview").textContent = txt;
  }

  async function downloadScriptFormat(fmt) {
    if (!state.queue.length) return;
    const baseApp = state.queue[0]?.app_id || "steam";
    if (fmt === "quick") {
      const txt = state.generated?.quick_cli || "";
      triggerBlobDownload(txt + "\n", `retrodepot_${baseApp}_cli.txt`);
      toast("Archivo descargado", "ok");
      return;
    }
    const names = {
      ps1: `retrodepot_${baseApp}.ps1`,
      bat: `retrodepot_${baseApp}.bat`,
      sh: `retrodepot_${baseApp}.sh`,
      console: `steam_console_${baseApp}.txt`,
      undo_bat: `desbloquear_acf_${baseApp}.bat`,
      undo_sh: `desbloquear_acf_${baseApp}.sh`,
    };
    const filename = names[fmt] || `retrodepot_${baseApp}.txt`;
    try {
      const resp = await fetch("/api/download-script", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ format: fmt, filename, items: state.queue, options: getOptions() }),
      });
      if (!resp.ok) throw new Error("Fallo al descargar");
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast(`Descargado ${filename}`, "ok");
    } catch {
      const fallback = state.generated?.[fmt] || state.generated?.steam_console?.text || "";
      if (fallback) {
        triggerBlobDownload(fallback, filename);
        toast(`Descargado ${filename}`, "ok");
      }
    }
  }

  // ---------------- IMPORTADOR STEAMDB ----------------
  async function handlePasteImport() {
    const raw = $("pasteInput").value.trim();
    if (!raw) return;
    try {
      const res = await api("/api/parse-paste", {
        method: "POST",
        body: JSON.stringify({ text: raw, current_app: state.currentApp }),
      });
      if (res.items && res.items.length > 0) {
        let added = 0;
        for (const it of res.items) {
          if (addItemToQueue(it, true)) added++;
        }
        $("pasteInput").value = "";
        toast(`Importado(s) ${added} depot(s) a la cola`, "ok");
        setView("queue");
        return;
      }
      if (res.app_id) {
        $("pasteInput").value = "";
        await loadApp(res.app_id);
        toast(`Cargado AppID ${res.app_id} desde el enlace`, "ok");
        return;
      }
      if (res.depot_id) {
        const row = document.querySelector(`[data-depot-row="${CSS.escape(res.depot_id)}"]`);
        if (row) {
          row.scrollIntoView({ behavior: "smooth", block: "center" });
          row.querySelector("input.manifest-input")?.focus();
          toast(`Depot ${res.depot_id} localizado en la tabla`, "ok");
        } else {
          toast(`Detectado Depot ${res.depot_id}. Carga primero el juego o añádelo como entrada manual.`, "info");
        }
        return;
      }
      if (res.single_manifest) {
        toast("Has pegado un ManifestID suelto. Pégalo en la casilla del depot correspondiente en la tabla.", "info");
        return;
      }
      toast("No se reconoció ningún AppID, comando download_depot ni enlace de SteamDB.", "err");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  // ---------------- CATÁLOGO Y CÓDIGOS OFICIALES ----------------
  async function loadCatalog(silent = false) {
    try {
      const data = await api("/api/catalog");
      state.catalog = data;
      const st = data.stats || {};
      const idxTotal = Number(st.total_steam_index || 204134);
      if ($("navCatalogBadge")) {
        $("navCatalogBadge").textContent = idxTotal >= 10000 ? `${Math.floor(idxTotal / 1000)}k` : String(st.total_games || 0);
        $("navCatalogBadge").title = `${idxTotal.toLocaleString("es-ES")} juegos de Steam indexados · ${Number(st.total_games || 0).toLocaleString("es-ES")} con versiones precargadas`;
      }
      if ($("catStatIndex")) $("catStatIndex").textContent = idxTotal.toLocaleString("es-ES");
      if ($("catStatGames")) $("catStatGames").textContent = Number(st.total_games || 0).toLocaleString("es-ES");
      if ($("catStatVersions")) $("catStatVersions").textContent = Number(st.total_versions || 0).toLocaleString("es-ES");
      if ($("catStatManifests")) $("catStatManifests").textContent = Number(st.total_manifests || 0).toLocaleString("es-ES");
      if ($("catStatCodes")) $("catStatCodes").textContent = String(st.active_beta_codes || 0);
      if ($("tabVerifiedCount")) $("tabVerifiedCount").textContent = Number(st.total_games || 0).toLocaleString("es-ES");
      if ($("tabDirectoryCount")) $("tabDirectoryCount").textContent = idxTotal.toLocaleString("es-ES");
      if ($("openCatalogFromChipsBtn")) {
        $("openCatalogFromChipsBtn").textContent = `Ver catálogo (${idxTotal.toLocaleString("es-ES")} juegos) →`;
      }
      renderCatalogGames();
      renderCatalogBetaCodes();
    } catch (err) {
      if (!silent) toast(`Error cargando catálogo: ${err.message}`, "err");
    }
  }

  function renderCatalogGames() {
    const grid = $("catalogGamesGrid");
    if (!grid || !state.catalog) return;
    const qRaw = ($("catalogSearchInput")?.value || "").trim();
    const q = qRaw.toLowerCase();
    const flt = state.catalogFilter || "all";
    const gnr = state.catalogGenre || "all";
    const srt = state.catalogSort || "featured";
    const games = (state.catalog.games || []).filter((g) => {
      if (flt === "owned" && !state.ownedMap.has(String(g.app_id))) return false;
      else if (flt === "steamdb" && !g.has_steamdb) return false;
      else if (flt === "pics" && !g.has_pics) return false;
      else if (flt === "multi" && !g.multi_os) return false;
      else if (flt === "code" && !g.has_active_code) return false;
      else if (["Mods", "Speedrun", "Clásica"].includes(flt) && !(g.tags || []).includes(flt)) return false;
      if (gnr !== "all" && !(g.genre || "").toLowerCase().includes(gnr.toLowerCase())) return false;
      if (!q) return true;
      return (
        g.name.toLowerCase().includes(q) ||
        g.app_id.includes(q) ||
        (g.genre || "").toLowerCase().includes(q) ||
        (g.search_versions || "").includes(q)
      );
    });
    if (srt === "versions") {
      games.sort((a, b) => b.version_count - a.version_count || a.name.localeCompare(b.name));
    } else if (srt === "az") {
      games.sort((a, b) => a.name.localeCompare(b.name));
    }
    if ($("catalogShowingCount")) $("catalogShowingCount").textContent = Number(games.length).toLocaleString("es-ES");
    const pager = $("catalogPager");
    if (!games.length) {
      if (pager) pager.hidden = true;
      grid.innerHTML = `<div class="hist-empty">
        <span>No está entre los ${Number(state.catalog.stats?.total_games || 1126).toLocaleString("es-ES")} juegos con versiones precargadas para "<strong>${esc(qRaw)}</strong>". Búscalo en el índice completo de <strong>${Number(state.catalog.stats?.total_steam_index || 204134).toLocaleString("es-ES")} juegos reales de Steam</strong>:</span>
        ${qRaw ? `<span style="display:flex;gap:6px;flex-wrap:wrap;"><button type="button" class="btn primary sm" id="catalogDirJumpBtn" data-dir-q="${esc(qRaw)}">Buscar en los ${Number(state.catalog.stats?.total_steam_index || 204134).toLocaleString("es-ES")} juegos →</button><button type="button" class="btn ghost sm" id="catalogLiveSteamBtn" data-live-q="${esc(qRaw)}">Buscar en Tienda Steam →</button></span>` : ""}
      </div>`;
      return;
    }
    const visible = games.slice(0, state.catalogLimit || 48);
    if (pager) {
      const rem = games.length - visible.length;
      pager.hidden = rem <= 0;
      if (rem > 0) {
        const step = rem > 200 ? 96 : Math.min(48, rem);
        $("catalogPagerInfo").textContent = `Mostrando ${visible.length} de ${games.length} juegos`;
        $("catalogLoadMoreBtn").textContent = `Cargar ${step} más`;
        $("catalogLoadMoreBtn").dataset.step = String(step);
        $("catalogShowAllBtn").textContent = `Mostrar los ${games.length}`;
      }
    }
    grid.innerHTML = visible
      .map((g) => {
        const preview = (g.preview_versions || [])
          .slice(0, 4)
          .map((v) => `<span class="cat-ver-chip">${esc(v)}</span>`)
          .join("");
        const more = g.version_count > 4 ? `<span class="cat-ver-chip">+${g.version_count - 4}</span>` : "";
        const tagPills = (g.tags || [])
          .slice(0, 2)
          .map((t) => {
            const cls = t === "Mods" ? "mods" : t === "Speedrun" ? "speedrun" : "clasica";
            return `<span class="hc-tag ${cls}">${esc(t)}</span>`;
          })
          .join("");
        const srcPill = g.has_steamdb
          ? `<span class="cat-src-badge sdb">SteamDB</span>`
          : `<span class="cat-src-badge">Steam PICS</span>`;
        const ownedInfo = state.ownedMap.get(String(g.app_id));
        const ownedPill = ownedInfo
          ? `<span class="cat-owned-badge">${ownedInfo.installed ? "✓ Instalado" : "✓ Mío"}</span>`
          : "";
        return `<button type="button" class="cat-card" data-cat-appid="${esc(g.app_id)}">
          <div class="cat-thumb-wrap">
            <img src="${esc(g.image)}" alt="${esc(g.name)}" loading="lazy" />
            ${g.has_active_code ? `<span class="cat-code-badge">Código beta</span>` : ""}
            ${srcPill}
            ${ownedPill}
            <span class="cat-count-badge">${g.version_count} ver.</span>
          </div>
          <div class="cat-body">
            <div class="cat-title-row">
              <span class="cat-title" title="${esc(g.name)}">${esc(g.name)}</span>
              <span class="cat-appid">#${esc(g.app_id)}</span>
            </div>
            <div class="cat-genre">${esc(g.genre)}${g.multi_os ? " · Multi-OS" : ""}${g.custom_count ? ` · +${g.custom_count} tuya(s)` : ""}</div>
            <div class="cat-versions">${preview}${more}</div>
            <div class="cat-foot">
              <span class="cat-tags-mini">${tagPills}</span>
              <span class="cat-open-lbl">Abrir →</span>
            </div>
          </div>
        </button>`;
      })
      .join("");
  }

  function renderCatalogBetaCodes() {
    const grid = $("catalogBetaCodesGrid");
    if (!grid || !state.catalog) return;
    const codes = state.catalog.official_beta_codes || [];
    grid.innerHTML = codes
      .map((c, idx) => {
        const st = c.status || "active";
        const stLabel = st === "active" ? "OFICIAL ACTIVO" : st === "portal" ? "PORTAL OFICIAL" : "RETIRADO";
        return `<article class="beta-code-card ${esc(st)}">
          <div class="bcc-top">
            <div>
              <div class="bcc-name">${esc(c.game)} <span class="cat-appid">#${esc(c.app_id)}</span></div>
              <div class="bcc-meta">${esc(c.developer || "")} · Rama <code>${esc(c.branch)}</code></div>
            </div>
            <span class="bcc-status ${esc(st)}">${stLabel}</span>
          </div>
          <p class="bcc-notes">${esc(c.description || c.notes || "")}</p>
          ${
            c.code
              ? `<div class="bcc-code-bar">
                  <span class="code-pill-mono ${st === "retired" ? "retired" : ""}">${esc(c.code)}</span>
                  ${st === "active" ? `<button class="btn ghost sm" data-bcc-copy="${esc(c.code)}">Copiar código</button>` : `<span class="muted" style="font-size:11px;">Sin validez</span>`}
                </div>`
              : ""
          }
          <div class="bcc-actions">
            ${
              st === "active"
                ? `<button class="btn emerald sm" data-bcc-use="${idx}">Usar en Cola (-branchpassword) →</button>`
                : st === "portal"
                ? `<a class="btn primary sm" href="${esc(c.source_url)}" target="_blank" rel="noopener noreferrer">Obtener en portal Paradox ↗</a>`
                : `<button class="btn ghost sm" data-bcc-open="${esc(c.app_id)}">Ver manifiestos de SteamDB</button>`
            }
            <span style="display:flex;gap:6px;align-items:center;">
              <button class="link-btn" data-bcc-open="${esc(c.app_id)}">Inspeccionar</button>
              ${c.source_url ? `<a class="link-btn" href="${esc(c.source_url)}" target="_blank" rel="noopener noreferrer">Fuente ↗</a>` : ""}
            </span>
          </div>
        </article>`;
      })
      .join("");
  }

  function renderDirLetterBar() {
    const bar = $("dirLetterBar");
    if (!bar) return;
    const letters = ["", "0-9", ..."ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("")];
    bar.innerHTML = letters
      .map((lt) => {
        const lbl = lt === "" ? "Todos" : lt;
        const active = state.dirLetter === lt ? "active" : "";
        return `<button type="button" class="letter-btn ${active}" data-dir-letter="${esc(lt)}">${esc(lbl)}</button>`;
      })
      .join("");
  }

  function setCatalogTab(tab) {
    state.catalogTab = tab === "directory" ? "directory" : "verified";
    document.querySelectorAll(".cat-mode-tab").forEach((b) => {
      const on = b.dataset.catTab === state.catalogTab;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    if ($("catTabVerified")) $("catTabVerified").hidden = state.catalogTab !== "verified";
    if ($("catTabDirectory")) $("catTabDirectory").hidden = state.catalogTab !== "directory";
    if (state.catalogTab === "directory" && !state.dirLoadedOnce) {
      renderDirLetterBar();
      loadSteamDirectory();
    }
  }

  let _dirSearchTimer = null;
  async function loadSteamDirectory() {
    const wrap = $("dirResultsWrap");
    if (!wrap) return;
    const q = ($("dirSearchInput")?.value || "").trim();
    const perPage = state.dirLayout === "cards" ? 36 : 72;
    const params = new URLSearchParams({
      q,
      page: String(state.dirPage || 1),
      per_page: String(perPage),
      letter: state.dirLetter || "",
      sort: state.dirSort || "verified",
    });
    try {
      const data = await api(`/api/directory?${params.toString()}`);
      state.dirLoadedOnce = true;
      state.dirPage = data.page || 1;
      state.dirTotalPages = data.total_pages || 1;
      const totMatch = Number(data.total_matching || 0);
      const totIdx = Number(data.total_index || 0);
      if ($("dirShowingCount")) $("dirShowingCount").textContent = totMatch.toLocaleString("es-ES");
      if ($("dirPageInput")) {
        $("dirPageInput").value = String(state.dirPage);
        $("dirPageInput").max = String(state.dirTotalPages);
      }
      if ($("dirTotalPages")) $("dirTotalPages").textContent = `/ ${state.dirTotalPages.toLocaleString("es-ES")}`;
      const startN = totMatch ? (state.dirPage - 1) * perPage + 1 : 0;
      const endN = Math.min(totMatch, state.dirPage * perPage);
      const infoTxt = totMatch
        ? `Mostrando ${startN.toLocaleString("es-ES")}–${endN.toLocaleString("es-ES")} de ${totMatch.toLocaleString("es-ES")} juegos${q || state.dirLetter ? ` (índice total: ${totIdx.toLocaleString("es-ES")})` : ""}`
        : `0 coincidencias en los ${totIdx.toLocaleString("es-ES")} juegos indexados`;
      if ($("dirPagerInfo")) $("dirPagerInfo").textContent = infoTxt;
      if ($("dirPagerInfoBot")) $("dirPagerInfoBot").textContent = `Página ${state.dirPage.toLocaleString("es-ES")} de ${state.dirTotalPages.toLocaleString("es-ES")}`;
      const prevDis = state.dirPage <= 1;
      const nextDis = state.dirPage >= state.dirTotalPages;
      if ($("dirPrevBtn")) $("dirPrevBtn").disabled = prevDis;
      if ($("dirPrevBtnBot")) $("dirPrevBtnBot").disabled = prevDis;
      if ($("dirNextBtn")) $("dirNextBtn").disabled = nextDis;
      if ($("dirNextBtnBot")) $("dirNextBtnBot").disabled = nextDis;

      const items = data.items || [];
      if (!items.length) {
        wrap.className = "dir-list";
        wrap.innerHTML = `<div class="hist-empty"><span>Ningún juego coincide con "${esc(q)}". Prueba con otro término o pega el <strong>AppID</strong> directamente en <em>Explorar y Depots</em>.</span></div>`;
        return;
      }
      if (state.dirLayout === "cards") {
        wrap.className = "catalog-grid";
        wrap.innerHTML = items
          .map((it) => {
            const badge = it.has_catalog
              ? `<span class="cat-count-badge">${it.version_count} ver.</span>`
              : `<span class="cat-count-badge" style="color:var(--text-sub);border-color:var(--border);">En vivo</span>`;
            const src = it.has_catalog
              ? (it.has_steamdb ? `<span class="cat-src-badge sdb">SteamDB</span>` : `<span class="cat-src-badge">Steam PICS</span>`)
              : "";
            const own = state.ownedMap.get(String(it.app_id));
            const ownPill = own ? `<span class="cat-owned-badge">${own.installed ? "✓ Instalado" : "✓ Mío"}</span>` : "";
            return `<button type="button" class="cat-card" data-dir-appid="${esc(it.app_id)}">
              <div class="cat-thumb-wrap">
                <img src="${esc(it.image)}" alt="${esc(it.name)}" loading="lazy" />
                ${src}${ownPill}${badge}
              </div>
              <div class="cat-body">
                <div class="cat-title-row">
                  <span class="cat-title" title="${esc(it.name)}">${esc(it.name)}</span>
                  <span class="cat-appid">#${esc(it.app_id)}</span>
                </div>
                <div class="cat-foot">
                  <span class="muted">${it.has_catalog ? `${it.version_count} ver. precargadas` : "Cargar ramas Steam"}</span>
                  <span class="cat-open-lbl">Abrir →</span>
                </div>
              </div>
            </button>`;
          })
          .join("");
      } else {
        wrap.className = "dir-list";
        wrap.innerHTML = items
          .map((it) => {
            const badge = it.has_catalog
              ? `<span class="dir-row-badge ${it.has_steamdb ? "sdb" : "ready"}">${it.version_count} ver. · ${it.has_steamdb ? "SteamDB" : "PICS"}</span>`
              : `<span class="dir-row-badge">En vivo →</span>`;
            const own = state.ownedMap.get(String(it.app_id));
            const ownTag = own ? `<span class="dir-owned-pill">${own.installed ? "✓ Instalado" : "✓ Mío"}</span>` : "";
            return `<button type="button" class="dir-row" data-dir-appid="${esc(it.app_id)}">
              <span class="dir-row-main">
                <span class="dir-row-name" title="${esc(it.name)}">${esc(it.name)}${ownTag}</span>
                <span class="dir-row-id">AppID ${esc(it.app_id)}${it.preview_versions?.length ? " · " + esc(it.preview_versions.join(", ")) : ""}</span>
              </span>
              ${badge}
            </button>`;
          })
          .join("");
      }
    } catch (err) {
      toast(`Error consultando directorio: ${err.message}`, "err");
    }
  }

  // ---------------- MI BIBLIOTECA STEAM ----------------
  function fmtHours(minutes) {
    const m = Number(minutes || 0);
    if (!Number.isFinite(m) || m <= 0) return "";
    if (m < 60) return `${m} min`;
    const h = m / 60;
    return h >= 100 ? `${Math.round(h).toLocaleString("es-ES")} h` : `${h.toFixed(1)} h`;
  }

  function setLibMethod(method) {
    state.libMethod = method;
    document.querySelectorAll("[data-lib-method]").forEach((btn) => {
      const active = btn.dataset.libMethod === method;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    if ($("libMethodLocal")) $("libMethodLocal").hidden = method !== "local";
    if ($("libMethodFiles")) $("libMethodFiles").hidden = method !== "files";
    if ($("libMethodApi")) $("libMethodApi").hidden = method !== "api";
  }

  function syncOwnedHeroButton() {
    const btn = $("toggleOwnedHeroBtn");
    if (!btn || !state.currentApp) return;
    const aid = String(state.currentApp.app_id);
    const info = state.ownedMap.get(aid);
    if (info) {
      btn.classList.add("owned");
      btn.textContent = info.installed ? "✓ Instalado en tu PC" : "✓ En tu biblioteca";
      btn.title = "Pulsa para quitar de Mi Biblioteca";
    } else {
      btn.classList.remove("owned");
      btn.textContent = "+ Lo tengo";
      btn.title = "Marcar como juego de tu biblioteca";
    }
  }

  function updateCatalogOwnedCount() {
    const el = $("catOwnedFilterCount");
    if (!el) return;
    if (!state.catalog?.games) {
      el.textContent = String(state.ownedMap.size);
      return;
    }
    let cnt = 0;
    for (const g of state.catalog.games) {
      if (state.ownedMap.has(String(g.app_id))) cnt++;
    }
    el.textContent = String(cnt);
  }

  function applyLibraryPayload(data) {
    state.library = data;
    state.ownedMap = new Map((data.games || []).map((g) => [String(g.app_id), g]));
    const st = data.stats || {};
    const total = Number(st.total || 0);
    const navB = $("navLibraryBadge");
    if (navB) {
      navB.textContent = total.toLocaleString("es-ES");
      navB.hidden = total <= 0;
    }
    if ($("libStatTotal")) $("libStatTotal").textContent = total.toLocaleString("es-ES");
    if ($("libStatInstalled")) $("libStatInstalled").textContent = Number(st.installed || 0).toLocaleString("es-ES");
    if ($("libStatVersions")) $("libStatVersions").textContent = Number(st.with_versions || 0).toLocaleString("es-ES");
    if ($("libStatLocked")) $("libStatLocked").textContent = Number(st.locked_acf || 0).toLocaleString("es-ES");
    if ($("libClearBtn")) $("libClearBtn").hidden = total <= 0;

    // Banner de entorno local
    const banner = $("libEnvBanner");
    if (banner) {
      const dirs = data.env?.detected_steam_dirs || [];
      if (dirs.length) {
        banner.className = "lib-env-banner ok";
        banner.innerHTML = `<strong>✓ Steam detectado automáticamente en este equipo (${dirs.length} biblioteca${dirs.length > 1 ? "s" : ""}):</strong><br/>${dirs.map((d) => `<code>${esc(d)}</code>`).join(" · ")}`;
      } else {
        banner.className = "lib-env-banner";
        banner.innerHTML = `<strong>No se encontró Steam instalado en el servidor actual (${esc(data.env?.os || "Linux")}).</strong> Si estás usando la <em>vista previa online</em>, el navegador no tiene acceso directo a tu disco: usa la pestaña <strong>«2. Subir archivos / carpeta Steam»</strong> (elige tu <code>steamapps</code> o <code>libraryfolders.vdf</code>) o <strong>«3. Cuenta Steam (Web API)»</strong>. Cuando ejecutes <code>Iniciar_Web_Windows.bat</code> en tu propio PC, RetroDepot detectará tu Steam <strong>automáticamente</strong>.`;
      }
    }

    syncOwnedHeroButton();
    updateCatalogOwnedCount();
    renderLibrary();
    if (state.catalog) renderCatalogGames();
  }

  async function loadLibrary(allowAutoScan = false) {
    try {
      const data = await api("/api/library");
      applyLibraryPayload(data);
      if (allowAutoScan && !state.libAutoScanned) {
        state.libAutoScanned = true;
        if (data.env?.has_local_steam && (data.games || []).length === 0) {
          await scanLocalSteamLibrary(true);
        } else if (!data.env?.has_local_steam && (data.games || []).length === 0) {
          setLibMethod("files");
        }
      }
    } catch {
      // Silencioso en arranque
    }
  }

  async function scanLocalSteamLibrary(silent = false) {
    const btn = $("libScanLocalBtn");
    const qbtn = $("libQuickScanBtn");
    const extraRaw = ($("libCustomDirsInput")?.value || "").trim();
    const extraDirs = extraRaw ? extraRaw.split(/[;\n]+/).map((s) => s.trim()).filter(Boolean) : [];
    const includeLc = $("libIncludeLocalConfig") ? $("libIncludeLocalConfig").checked : true;
    if (btn) btn.disabled = true;
    if (qbtn) qbtn.disabled = true;
    try {
      const data = await api("/api/library/scan-local", {
        method: "POST",
        body: JSON.stringify({ steam_dirs: extraDirs, include_localconfig: includeLc }),
      });
      applyLibraryPayload(data);
      const sc = data.scan || {};
      if (!silent) {
        if ((sc.libraries_scanned || []).length === 0) {
          toast("No se detectó Steam en este servidor. Usa «2. Subir archivos» o ejecuta RetroDepot en tu PC.", "err");
          setLibMethod("files");
        } else {
          toast(
            `Detectados ${sc.found_installed || 0} instalado(s) y ${sc.found_history || 0} del historial local`,
            "ok"
          );
        }
      } else if ((sc.saved || 0) > 0) {
        toast(`Biblioteca Steam detectada: ${sc.saved} juego(s)`, "ok");
      }
    } catch (err) {
      if (!silent) toast(err.message, "err");
    } finally {
      if (btn) btn.disabled = false;
      if (qbtn) qbtn.disabled = false;
    }
  }

  function renderLibrary() {
    const grid = $("libraryGamesGrid");
    if (!grid) return;
    const all = state.library?.games || [];
    const q = ($("libSearchInput")?.value || "").trim().toLowerCase();
    const flt = state.libFilter || "all";
    const srt = state.libSort || "versions";

    const list = all.filter((g) => {
      if (flt === "versions" && !(g.version_count > 0)) return false;
      if (flt === "installed" && !g.installed) return false;
      if (flt === "uninstalled" && g.installed) return false;
      if (flt === "code" && !g.has_active_code) return false;
      if (!q) return true;
      return (
        g.name.toLowerCase().includes(q) ||
        String(g.app_id).includes(q) ||
        (g.genre || "").toLowerCase().includes(q)
      );
    });

    if (srt === "versions") {
      list.sort((a, b) => b.version_count - a.version_count || Number(b.installed) - Number(a.installed) || b.playtime_min - a.playtime_min || a.name.localeCompare(b.name));
    } else if (srt === "installed") {
      list.sort((a, b) => Number(b.installed) - Number(a.installed) || b.version_count - a.version_count || a.name.localeCompare(b.name));
    } else if (srt === "playtime") {
      list.sort((a, b) => b.playtime_min - a.playtime_min || b.version_count - a.version_count || a.name.localeCompare(b.name));
    } else if (srt === "size") {
      list.sort((a, b) => b.size_bytes - a.size_bytes || a.name.localeCompare(b.name));
    } else if (srt === "az") {
      list.sort((a, b) => a.name.localeCompare(b.name));
    }

    if ($("libShowingCount")) $("libShowingCount").textContent = list.length.toLocaleString("es-ES");

    if (!all.length) {
      grid.innerHTML = `<div class="hist-empty">
        <div>
          <strong>Todavía no has detectado tu biblioteca de Steam.</strong><br/>
          <span>Usa cualquiera de los 3 métodos de arriba: <strong>Auto-detectar en tu PC</strong>, <strong>subir tu carpeta <code>steamapps</code> / <code>libraryfolders.vdf</code></strong> (funciona incluso online sin API key), o <strong>sincronizar tu cuenta con Steam Web API</strong>. También puedes pulsar <em>+ Lo tengo</em> en cualquier juego.</span>
        </div>
      </div>`;
      return;
    }
    if (!list.length) {
      grid.innerHTML = `<div class="hist-empty"><span>Ninguno de tus ${all.length} juegos coincide con este filtro${q ? ` («${esc(q)}»)` : ""}.</span></div>`;
      return;
    }

    grid.innerHTML = list
      .map((g) => {
        const verBadge = g.version_count > 0
          ? `<span class="cat-count-badge">${g.version_count} ver.</span>`
          : `<span class="cat-count-badge" style="color:var(--text-sub);border-color:var(--border);">En vivo</span>`;
        const srcBadge = g.version_count > 0
          ? (g.has_steamdb ? `<span class="cat-src-badge sdb">SteamDB</span>` : `<span class="cat-src-badge">Steam PICS</span>`)
          : "";
        const ownBadge = `<span class="cat-owned-badge">${g.installed ? "✓ Instalado" : "✓ En cuenta"}</span>`;
        const metaParts = [];
        if (g.size_bytes > 0) metaParts.push(fmtBytes(g.size_bytes));
        const hrs = fmtHours(g.playtime_min);
        if (hrs) metaParts.push(`${hrs} jugadas`);
        if (g.build_id) metaParts.push(`Build ${g.build_id}`);
        if (g.acf_locked) metaParts.push("🔒 ACF protegido");
        const previews = (g.preview_versions || [])
          .slice(0, 3)
          .map((v) => `<span class="cat-ver-chip">${esc(v)}</span>`)
          .join("");
        const more = g.version_count > 3 ? `<span class="cat-ver-chip">+${g.version_count - 3}</span>` : "";
        const lockBtn = g.can_toggle_acf
          ? `<button type="button" class="btn ghost xs lib-lock-btn ${g.acf_locked ? "locked" : ""}" data-lib-lock="${esc(g.app_id)}" title="${g.acf_locked ? "Desbloquear .acf (permitir actualizaciones)" : "Bloquear .acf en solo lectura (evita auto-actualización)"}">${g.acf_locked ? "🔒" : "🔓"}</button>`
          : "";
        return `<article class="lib-card">
          <div class="cat-thumb-wrap" data-lib-open="${esc(g.app_id)}">
            <img src="${esc(g.image)}" alt="${esc(g.name)}" loading="lazy" />
            ${g.has_active_code ? `<span class="cat-code-badge">Código beta</span>` : ""}
            ${srcBadge}${ownBadge}${verBadge}
          </div>
          <div class="cat-body">
            <div class="cat-title-row">
              <span class="cat-title" title="${esc(g.name)}">${esc(g.name)}</span>
              <span class="cat-appid">#${esc(g.app_id)}</span>
            </div>
            <div class="lib-meta-row">${metaParts.length ? esc(metaParts.join(" · ")) : (g.genre ? esc(g.genre) : "Detectado en Steam")}</div>
            ${previews ? `<div class="cat-versions">${previews}${more}</div>` : ""}
            <div class="lib-card-actions">
              <button type="button" class="btn primary xs lib-open-btn" data-lib-open="${esc(g.app_id)}">${g.version_count > 0 ? `Ver ${g.version_count} ver. →` : "Abrir ramas →"}</button>
              ${lockBtn}
              <button type="button" class="btn ghost xs" data-lib-del="${esc(g.app_id)}" title="Quitar de Mi Biblioteca">✕</button>
            </div>
          </div>
        </article>`;
      })
      .join("");
  }

  // Parser rápido en el propio navegador para .acf / libraryfolders.vdf / localconfig.vdf / JSON / XML
  function extractGamesFromTextClient(filename, text) {
    const fn = (filename || "").toLowerCase();
    const t = (text || "").trim();
    if (!t) return [];
    const results = [];

    // 1) appmanifest_*.acf
    if (fn.endsWith(".acf") || /"appstate"/i.test(t.slice(0, 220))) {
      const getK = (k) => {
        const m = t.match(new RegExp(`"${k}"\\s+"([^"]*)"`, "i"));
        return m ? m[1].trim() : "";
      };
      const aid = getK("appid");
      if (/^\d{1,10}$/.test(aid) && aid !== "228980") {
        results.push({
          app_id: aid,
          name: getK("name"),
          installdir: getK("installdir"),
          build_id: getK("buildid"),
          size_bytes: Number(getK("SizeOnDisk") || getK("BytesDownloaded") || 0) || 0,
          last_played: Number(getK("LastPlayed") || getK("LastUpdated") || 0) || 0,
          installed: 1,
          source: "vdf_upload",
        });
      }
      return results;
    }

    // 2) libraryfolders.vdf
    if (fn.includes("libraryfolders") || /"libraryfolders"/i.test(t.slice(0, 220))) {
      const appsRe = /"apps"\s*\{([^{}]*)\}/gi;
      let bm;
      while ((bm = appsRe.exec(t)) !== null) {
        const kvRe = /"(\d{1,10})"\s+"(\d*)"/g;
        let km;
        while ((km = kvRe.exec(bm[1])) !== null) {
          if (km[1] === "228980") continue;
          results.push({ app_id: km[1], size_bytes: Number(km[2] || 0) || 0, installed: 1, source: "vdf_upload" });
        }
      }
      return results;
    }

    // 3) localconfig.vdf (extrae SOLO IDs numéricos dentro de bloques "apps", nunca credenciales)
    if (fn.includes("localconfig") || /"userlocalconfigstore"/i.test(t.slice(0, 260))) {
      const re = /"apps"\s*\{/gi;
      let m;
      const seen = new Map();
      while ((m = re.exec(t)) !== null) {
        let depth = 1;
        let pos = m.index + m[0].length;
        let inQ = false;
        let escCh = false;
        const n = t.length;
        while (pos < n && depth > 0) {
          const ch = t[pos];
          if (escCh) escCh = false;
          else if (ch === "\\" && inQ) escCh = true;
          else if (ch === '"') inQ = !inQ;
          else if (!inQ) {
            if (ch === "{") depth++;
            else if (ch === "}") depth--;
          }
          pos++;
        }
        if (depth !== 0) continue;
        const block = t.slice(m.index + m[0].length, pos - 1);
        const appRe = /"(\d{1,10})"\s*\{/g;
        let am;
        while ((am = appRe.exec(block)) !== null) {
          const aid = am[1];
          if (aid === "228980") continue;
          const chunk = block.slice(am.index + am[0].length, am.index + am[0].length + 480);
          const lp = Number((chunk.match(/"LastPlayed"\s+"(\d+)"/i) || [])[1] || 0) || 0;
          const pt = Number((chunk.match(/"Playtime"\s+"(\d+)"/i) || [])[1] || 0) || 0;
          const prev = seen.get(aid);
          if (!prev || lp > prev.last_played || pt > prev.playtime_min) {
            seen.set(aid, { app_id: aid, installed: 0, last_played: lp, playtime_min: pt, source: "local_history" });
          }
        }
      }
      return Array.from(seen.values());
    }

    // 4) JSON
    if (t.startsWith("{") || t.startsWith("[")) {
      try {
        const d = JSON.parse(t);
        const arr = d?.response?.games || d?.games || (Array.isArray(d) ? d : []);
        for (const it of arr) {
          if (typeof it === "number" || typeof it === "string") {
            const aid = String(it).trim();
            if (/^\d{1,10}$/.test(aid)) results.push({ app_id: aid, source: "file_json" });
          } else if (it && typeof it === "object") {
            const aid = String(it.appid ?? it.app_id ?? it.id ?? "").trim();
            if (/^\d{1,10}$/.test(aid)) {
              results.push({
                app_id: aid,
                name: String(it.name || ""),
                playtime_min: Number(it.playtime_forever ?? it.playtime_min ?? 0) || 0,
                last_played: Number(it.rtime_last_played ?? it.last_played ?? 0) || 0,
                installed: it.installed ? 1 : 0,
                size_bytes: Number(it.size_bytes || 0) || 0,
                source: "file_json",
              });
            }
          }
        }
        return results;
      } catch {}
    }

    return null; // Delegar XML/CSV/texto al servidor para filtrar con el índice de 204.134 juegos
  }

  async function handleLibraryFiles(fileList) {
    const allFiles = Array.from(fileList || []);
    if (!allFiles.length) return;
    // Al elegir una carpeta steamapps entera, filtrar SOLO archivos pequeños de metadatos
    const wanted = allFiles.filter((f) => {
      const nm = (f.name || "").toLowerCase();
      const rel = (f.webkitRelativePath || nm).toLowerCase();
      if (/^appmanifest_\d+\.acf$/.test(nm)) return true;
      if (nm === "libraryfolders.vdf" || nm === "localconfig.vdf") return true;
      if (allFiles.length <= 25 && /\.(acf|vdf|json|xml|txt|csv)$/i.test(nm) && f.size <= 35 * 1024 * 1024) return true;
      if (rel.includes("/steamapps/") && nm.endsWith(".acf")) return true;
      return false;
    });
    if (!wanted.length) {
      toast("No se encontraron archivos libraryfolders.vdf, appmanifest_*.acf ni localconfig.vdf en la selección.", "err");
      return;
    }

    toast(`Analizando ${wanted.length} archivo(s) de Steam localmente...`);
    const parsedGames = [];
    const fallbackFiles = [];
    for (const f of wanted.slice(0, 600)) {
      if (f.size > 40 * 1024 * 1024) continue;
      try {
        const text = await f.text();
        const extracted = extractGamesFromTextClient(f.name, text);
        if (extracted === null) {
          if (text.length <= 2 * 1024 * 1024) fallbackFiles.push({ name: f.name, content: text });
        } else {
          parsedGames.push(...extracted);
        }
      } catch {}
    }

    if (!parsedGames.length && !fallbackFiles.length) {
      toast("No se detectaron juegos en los archivos seleccionados.", "err");
      return;
    }
    try {
      const data = await api("/api/library/import", {
        method: "POST",
        body: JSON.stringify({ games: parsedGames, files: fallbackFiles, source: "vdf_upload" }),
      });
      applyLibraryPayload(data);
      toast(`¡Listo! Importados ${data.imported || 0} juego(s) a Mi Biblioteca`, "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  // ---------------- PERFILES (SQLITE) ----------------
  async function loadProfiles() {
    try {
      const data = await api("/api/profiles");
      state.profiles = data.profiles || [];
      $("navProfilesBadge").textContent = String(state.profiles.length);
      renderProfiles();
    } catch (err) {
      toast(`Error cargando perfiles: ${err.message}`, "err");
    }
  }

  function renderProfiles() {
    const grid = $("profilesGrid");
    if (!state.profiles.length) {
      grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1;">
        <strong>No hay perfiles guardados</strong>
        <p class="sm-p">Crea una cola en <em>Cola y Scripts</em> y pulsa <strong>Guardar perfil</strong> para recordar tus versiones favoritas.</p>
      </div>`;
      return;
    }
    grid.innerHTML = state.profiles
      .map((p) => {
        const totalDl = (p.items || []).reduce((a, x) => a + (Number(x.download_bytes) || 0), 0);
        const depCount = (p.items || []).length;
        return `<article class="profile-card">
          <div class="pc-banner">
            <img src="/api/image/${esc(p.app_id)}" alt="${esc(p.app_name)}" loading="lazy" />
            ${p.version_label ? `<span class="pc-ver-pill">${esc(p.version_label)}</span>` : ""}
          </div>
          <div class="pc-body">
            <h4 class="pc-title">${esc(p.name)}</h4>
            <div class="pc-meta">AppID ${esc(p.app_id)} · ${depCount} ${depCount === 1 ? "depot" : "depots"}${totalDl > 0 ? " · ≈ " + esc(fmtBytes(totalDl)) : ""}</div>
            ${p.notes ? `<p class="pc-notes">${esc(p.notes)}</p>` : `<p class="pc-notes muted">Sin notas.</p>`}
            ${
              p.tags?.length
                ? `<div class="pc-tags">${p.tags.map((t) => `<span class="mini-tag">${esc(t)}</span>`).join("")}</div>`
                : ""
            }
            <div class="pc-actions">
              <button class="btn primary sm" data-prof-load="${p.id}">Cargar en cola</button>
              <button class="btn ghost sm" data-prof-inspect="${esc(p.app_id)}">Ver depots</button>
              <button class="btn ghost sm" data-prof-edit="${p.id}">Editar</button>
              <button class="btn danger-ghost sm" data-prof-del="${p.id}" style="margin-left:auto;">Borrar</button>
            </div>
          </div>
        </article>`;
      })
      .join("");
  }

  function openProfileModal(editProfile = null) {
    if (editProfile) {
      $("profileModalTitle").textContent = "Editar perfil";
      $("profEditId").value = String(editProfile.id);
      $("profName").value = editProfile.name || "";
      $("profVersion").value = editProfile.version_label || "";
      $("profTags").value = (editProfile.tags || []).join(", ");
      $("profNotes").value = editProfile.notes || "";
    } else {
      const first = state.queue[0] || {};
      $("profileModalTitle").textContent = "Guardar cola como perfil";
      $("profEditId").value = "";
      $("profName").value = first.app_name ? `${first.app_name} · ${first.branch || "custom"}` : "";
      $("profVersion").value = first.branch || "";
      $("profTags").value = first.os ? first.os.toUpperCase() : "Windows";
      $("profNotes").value = "";
    }
    $("profileModal").hidden = false;
    $("profName").focus();
  }

  async function saveProfileFromModal() {
    const editId = $("profEditId").value.trim();
    const name = $("profName").value.trim();
    if (!name) {
      toast("Escribe un nombre para el perfil.", "err");
      return;
    }
    const payload = {
      name,
      version_label: $("profVersion").value.trim(),
      tags: $("profTags")
        .value.split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      notes: $("profNotes").value.trim(),
    };
    try {
      if (editId) {
        await api(`/api/profiles/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
        toast("Perfil actualizado", "ok");
      } else {
        payload.items = state.queue;
        await api("/api/profiles", { method: "POST", body: JSON.stringify(payload) });
        toast("Perfil guardado en SQLite", "ok");
      }
      $("profileModal").hidden = true;
      await loadProfiles();
    } catch (err) {
      toast(err.message, "err");
    }
  }

  // ---------------- PROTECCIÓN ACF ----------------
  function renderLockCommands(appId, lockMap = null, unlockMap = null) {
    const id = /^\d+$/.test(String(appId || "").trim()) ? String(appId).trim() : "APPID";
    const lock = lockMap || {
      windows_cmd: `attrib +R "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_${id}.acf"`,
      windows_ps: `Set-ItemProperty -Path "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_${id}.acf" -Name IsReadOnly -Value $true`,
      linux_deck: `chmod 444 ~/.local/share/Steam/steamapps/appmanifest_${id}.acf`,
      linux_immutable: `sudo chattr +i ~/.local/share/Steam/steamapps/appmanifest_${id}.acf`,
      macos: `chmod 444 "$HOME/Library/Application Support/Steam/steamapps/appmanifest_${id}.acf" && chflags uchg "$HOME/Library/Application Support/Steam/steamapps/appmanifest_${id}.acf"`,
    };
    const unlock = unlockMap || {
      windows_cmd: `attrib -R "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_${id}.acf"`,
      windows_ps: `Set-ItemProperty -Path "C:\\Program Files (x86)\\Steam\\steamapps\\appmanifest_${id}.acf" -Name IsReadOnly -Value $false`,
      linux_deck: `chmod 644 ~/.local/share/Steam/steamapps/appmanifest_${id}.acf`,
      linux_immutable: `sudo chattr -i ~/.local/share/Steam/steamapps/appmanifest_${id}.acf`,
      macos: `chflags nouchg "$HOME/Library/Application Support/Steam/steamapps/appmanifest_${id}.acf" && chmod 644 "$HOME/Library/Application Support/Steam/steamapps/appmanifest_${id}.acf"`,
    };

    const rows = [
      { title: "🔒 Bloquear · Windows (CMD)", cmd: lock.windows_cmd },
      { title: "🔒 Bloquear · Windows (PowerShell)", cmd: lock.windows_ps },
      { title: "🔒 Bloquear · Linux / Steam Deck", cmd: lock.linux_deck },
      { title: "🔒 Bloquear (estricto) · Linux inmutable", cmd: lock.linux_immutable },
      { title: "🔒 Bloquear · macOS", cmd: lock.macos },
      { title: "🔓 Desbloquear · Windows (CMD)", cmd: unlock.windows_cmd },
      { title: "🔓 Desbloquear · Linux / Steam Deck", cmd: unlock.linux_deck },
      { title: "🔓 Desbloquear · macOS", cmd: unlock.macos },
    ];

    $("acfLockCommands").innerHTML = rows
      .map(
        (r) => `<div class="cmd-block">
          <div class="cmd-block-head">
            <span>${esc(r.title)}</span>
            <button class="link-btn" data-copy="${esc(r.cmd)}">Copiar</button>
          </div>
          <code>${esc(r.cmd)}</code>
        </div>`
      )
      .join("");
  }

  async function analyzeAcf() {
    const content = $("acfTextarea").value.trim();
    if (!content) {
      toast("Pega o sube primero un archivo appmanifest_*.acf.", "err");
      return;
    }
    try {
      const res = await api("/api/acf/parse", { method: "POST", body: JSON.stringify({ content }) });
      state.lastAcfResult = res;
      if (!res.valid) {
        $("acfResultBox").innerHTML = `<div class="audit-pill warn">No se detectaron claves válidas de Valve VDF (<code>AppState</code>, <code>appid</code> o <code>MountedDepots</code>).</div>`;
        $("acfResultBox").hidden = false;
        $("downloadPatchedAcfBtn").disabled = true;
        return;
      }
      if (res.appid) $("quickAcfId").value = res.appid;
      const mountedHtml = res.mounted_depots?.length
        ? `<div style="margin-top:8px;">
            <small class="muted" style="font-weight:600;">Depots montados (${res.mounted_depots.length}):</small>
            <div style="margin-top:4px;display:flex;flex-direction:column;gap:4px;">
              ${res.mounted_depots
                .map(
                  (m) => `<div class="mono" style="font-size:11.6px;background:var(--bg-input);padding:5px 8px;border-radius:4px;border:1px solid var(--border);">
                    Depot <strong>${esc(m.depot_id)}</strong> → Manifest <span style="color:var(--accent-bright);">${esc(m.manifest_id)}</span>
                  </div>`
                )
                .join("")}
            </div>
          </div>`
        : "";
      $("acfResultBox").innerHTML = `
        <div class="acf-kv-grid">
          <div class="acf-kv"><small>Juego</small><strong>${esc(res.name || "—")}</strong></div>
          <div class="acf-kv"><small>AppID / BuildID</small><strong>${esc(res.appid || "—")} · ${esc(res.buildid || "—")}</strong></div>
          <div class="acf-kv"><small>Carpeta</small><strong>${esc(res.installdir || "—")}</strong></div>
          <div class="acf-kv"><small>Tamaño / Fecha</small><strong>${esc(fmtBytes(res.size_on_disk))} · ${esc(fmtDate(res.last_updated))}</strong></div>
        </div>
        <div class="audit-pill ${esc(res.state_level)}"><strong>StateFlags "${esc(res.state_flags || "—")}":</strong> ${esc(res.state_desc)}</div>
        <div class="audit-pill ${esc(res.auto_level)}"><strong>AutoUpdateBehavior "${esc(res.auto_update)}":</strong> ${esc(res.auto_desc)}</div>
        ${mountedHtml}
      `;
      $("acfResultBox").hidden = false;
      $("downloadPatchedAcfBtn").disabled = false;
      renderLockCommands(res.appid, res.lock_commands, res.unlock_commands);
      toast("Manifiesto analizado correctamente", "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  // ---------------- GUÍAS Y ALTERNATIVAS LEGALES ----------------
  function renderDiagnostics() {
    $("diagChips").innerHTML = DIAGNOSTICS.map(
      (d) => `<button class="diag-chip ${d.id === state.activeDiag ? "active" : ""}" data-diag="${esc(d.id)}">${esc(d.label)}</button>`
    ).join("");
    const active = DIAGNOSTICS.find((d) => d.id === state.activeDiag) || DIAGNOSTICS[0];
    $("diagPanel").innerHTML = `
      <h4>${esc(active.title)}</h4>
      <p>${esc(active.summary)}</p>
      <ul>${active.steps.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>
    `;
  }

  function renderAltLinks() {
    const q = ($("altSearchInput").value || "").trim() || "Skyrim";
    const enc = encodeURIComponent(q);
    const cards = [
      {
        tag: "Metadatos e historial",
        title: `SteamDB · "${q}"`,
        desc: "Consulta fechas exactas de parches, AppIDs de juegos retirados (delisted) y ManifestIDs históricos para juegos de tu cuenta.",
        url: `https://steamdb.info/search/?a=all&q=${enc}`,
        cta: "Buscar en SteamDB ↗",
      },
      {
        tag: "Parches y guías oficiales",
        title: `PCGamingWiki · "${q}"`,
        desc: "Documentación comunitaria con guías legales de downgrade, parches oficiales y correcciones de compatibilidad para Windows/Linux.",
        url: `https://www.pcgamingwiki.com/wiki/Special:Search?search=${enc}`,
        cta: "Buscar en PCGamingWiki ↗",
      },
      {
        tag: "Instaladores offline · Sin DRM",
        title: `GOG.com · "${q}"`,
        desc: "Muchos clásicos y juegos retirados de Steam siguen a la venta en GOG con instaladores offline y rollback integrado en GOG Galaxy.",
        url: `https://www.gog.com/en/games?query=${enc}`,
        cta: "Comprobar en GOG ↗",
      },
      {
        tag: "Preservación shareware / demos",
        title: `Internet Archive (Shareware) · "${q}"`,
        desc: "Colección legal de versiones shareware, demos clásicas y software preservado de MS-DOS.",
        url: `https://archive.org/details/softwarelibrary_msdos_shareware?query=${enc}`,
        cta: "Explorar colección shareware ↗",
      },
    ];
    $("altLinksGrid").innerHTML = cards
      .map(
        (c) => `<a class="alt-card" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer">
          <span class="alt-tag">${esc(c.tag)}</span>
          <strong>${esc(c.title)}</strong>
          <p>${esc(c.desc)}</p>
          <span class="alt-cta">${esc(c.cta)}</span>
        </a>`
      )
      .join("");
  }

  // ---------------- DEPOTDOWNLOADER RELEASE ----------------
  async function loadDepotDownloaderLatest() {
    try {
      const rel = await api("/api/depotdownloader/latest");
      state.ddRelease = rel;
      const ver = (rel.tag_name || "DepotDownloader").replace("DepotDownloader_", "v");
      $("ddVersionChip").textContent = `DepotDownloader · ${ver}`;
      $("ddReleaseGithubLink").href = rel.html_url || "https://github.com/SteamRE/DepotDownloader/releases";
      const pub = rel.published_at ? new Date(rel.published_at).toLocaleDateString("es-ES") : "";
      $("ddReleaseSubtitle").textContent = `Última versión oficial: ${rel.tag_name}${pub ? " · Publicada el " + pub : ""}${rel.live ? " (en directo desde GitHub)" : ""}`;
      $("ddAssetsGrid").innerHTML = (rel.assets || [])
        .map(
          (a) => `<a class="asset-card ${a.recommended ? "rec" : ""}" href="${esc(a.url)}" target="_blank" rel="noopener noreferrer">
            <div>
              <strong>${esc(a.platform)}${a.recommended ? ' <em class="tag-rec">Popular</em>' : ""}</strong>
              <small>${esc(a.name)}${a.size ? " · " + esc(fmtBytes(a.size)) : ""}</small>
            </div>
            <span class="mono asset-dl">ZIP ↗</span>
          </a>`
        )
        .join("");
    } catch {
      $("ddReleaseSubtitle").textContent = "Visita GitHub oficial para descargar la última release.";
    }
  }

  // ---------------- EVENTOS ----------------
  function bindEvents() {
    // Sidebar & navegación
    document.querySelectorAll(".nav-item").forEach((btn) => {
      btn.addEventListener("click", () => setView(btn.dataset.view));
    });
    $("openSidebarBtn").addEventListener("click", openMobileSidebar);
    $("closeSidebarBtn").addEventListener("click", closeMobileSidebar);
    $("sidebarOverlay").addEventListener("click", closeMobileSidebar);
    $("topbarQueueBtn").addEventListener("click", () => setView("queue"));
    $("legalInfoBtn").addEventListener("click", () => ($("legalModal").hidden = false));

    // Notice dismiss
    if (localStorage.getItem("retrodepot_hide_notice") === "1") {
      $("introNotice").hidden = true;
    }
    $("dismissNoticeBtn").addEventListener("click", () => {
      $("introNotice").hidden = true;
      try {
        localStorage.setItem("retrodepot_hide_notice", "1");
      } catch {}
    });

    // Búsqueda
    const si = $("searchInput");
    si.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => runSearchDropdown(si.value), 260);
    });
    si.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        submitSearch();
      }
    });
    $("searchBtn").addEventListener("click", submitSearch);

    $("searchDropdown").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-load-app]");
      if (!btn) return;
      loadApp(btn.dataset.loadApp);
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest(".search-box-wrap")) {
        $("searchDropdown").hidden = true;
      }
    });

    // Chips rápidos
    document.querySelectorAll(".quick-chips .chip[data-appid]").forEach((chip) => {
      chip.addEventListener("click", () => {
        $("searchInput").value = chip.dataset.appid;
        loadApp(chip.dataset.appid);
      });
    });

    // Paste import & batch modal
    $("pasteParseBtn").addEventListener("click", handlePasteImport);
    $("pasteInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handlePasteImport();
      }
    });
    $("openBatchModalBtn").addEventListener("click", () => {
      $("batchModal").hidden = false;
      $("batchTextarea").focus();
    });
    $("confirmBatchBtn").addEventListener("click", async () => {
      const raw = $("batchTextarea").value.trim();
      if (!raw) return;
      try {
        const res = await api("/api/parse-paste", {
          method: "POST",
          body: JSON.stringify({ text: raw, current_app: state.currentApp }),
        });
        if (!res.items || !res.items.length) {
          toast("No se detectaron comandos válidos (download_depot, DepotDownloader o AppID DepotID ManifestID).", "err");
          return;
        }
        let added = 0;
        for (const it of res.items) {
          if (addItemToQueue(it, true)) added++;
        }
        $("batchTextarea").value = "";
        $("batchModal").hidden = true;
        toast(`Importados ${added} elemento(s) de ${res.items.length} detectados`, "ok");
        setView("queue");
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // Copiar AppID
    $("copyAppIdBtn").addEventListener("click", () => {
      if (state.currentApp) copyText(state.currentApp.app_id, `AppID ${state.currentApp.app_id} copiado`);
    });

    // Ramas
    $("branchFilterInput").addEventListener("input", renderBranches);
    $("branchesGrid").addEventListener("click", (e) => {
      const card = e.target.closest("[data-branch]");
      if (!card) return;
      state.currentBranch = card.dataset.branch;
      state.activeHistoricalId = null;
      state.customManifests = {};
      renderBranches();
      renderHistoricalVersions();
      renderVersionSteamHelper(true);
      renderDepots();
      toast(`Rama cambiada a '${state.currentBranch}'`);
    });

    // Eventos del asistente rápido de código beta / consola Steam
    $("versionSteamHelper")?.addEventListener("click", (e) => {
      if (e.target.closest("[data-vsh-close]")) {
        $("versionSteamHelper").hidden = true;
        return;
      }
      const cp = e.target.closest("[data-vsh-copy]");
      if (cp) {
        copyText(cp.dataset.vshCopy, cp.dataset.vshCopyMsg || "Copiado");
        return;
      }
      const dlh = e.target.closest("[data-vsh-dl-hist]");
      if (dlh) {
        applyHistoricalVersion(dlh.dataset.vshDlHist, true);
        return;
      }
      const qc = e.target.closest("[data-vsh-queue-code]");
      if (qc && state.currentApp) {
        queueBranchWithCode(
          state.currentApp.app_id,
          state.currentApp.name,
          qc.dataset.vshQueueCode,
          qc.dataset.vshCodeVal || ""
        );
        return;
      }
      const saveOwn = e.target.closest("[data-vsh-save-own]");
      if (saveOwn && state.currentApp) {
        const val = ($("vshOwnCodeInput")?.value || "").trim();
        try {
          const k = _userBetaKeyStorageKey(state.currentApp.app_id, saveOwn.dataset.vshSaveOwn);
          if (val) localStorage.setItem(k, val);
          else localStorage.removeItem(k);
          toast(val ? "Código guardado solo en tu navegador" : "Código borrado", "ok");
        } catch {}
        return;
      }
      const useOwn = e.target.closest("[data-vsh-use-own]");
      if (useOwn && state.currentApp) {
        const val = ($("vshOwnCodeInput")?.value || "").trim();
        if (!val) {
          toast("Pega primero el código oficial de la rama privada.", "err");
          $("vshOwnCodeInput")?.focus();
          return;
        }
        try {
          localStorage.setItem(_userBetaKeyStorageKey(state.currentApp.app_id, useOwn.dataset.vshUseOwn), val);
        } catch {}
        queueBranchWithCode(state.currentApp.app_id, state.currentApp.name, useOwn.dataset.vshUseOwn, val);
      }
    });

    // Versiones históricas
    $("histFilterInput").addEventListener("input", renderHistoricalVersions);
    $("histGrid").addEventListener("click", async (e) => {
      const fgBtn = e.target.closest("[data-open-find-guide]");
      if (fgBtn) {
        e.stopPropagation();
        openFindVersionGuideModal(($("histFilterInput")?.value || "").trim());
        return;
      }
      const blkBtn = e.target.closest("[data-open-bulk-ver]");
      if (blkBtn) {
        e.stopPropagation();
        $("openBulkVersionBtn")?.click();
        return;
      }
      const addVBtn = e.target.closest("[data-open-add-ver]");
      if (addVBtn) {
        e.stopPropagation();
        $("openAddVersionBtn")?.click();
        if (addVBtn.dataset.openAddVer && $("hvVersion")) {
          $("hvVersion").value = addVBtn.dataset.openAddVer.startsWith("v") ? addVBtn.dataset.openAddVer : `v${addVBtn.dataset.openAddVer}`;
        }
        return;
      }
      const delBtn = e.target.closest("[data-hist-del]");
      if (delBtn) {
        e.stopPropagation();
        const cid = delBtn.dataset.histDel;
        if (!confirm("¿Eliminar esta versión guardada del catálogo local?")) return;
        try {
          await api(`/api/versions/${cid}`, { method: "DELETE" });
          state.currentApp.historical_versions = (state.currentApp.historical_versions || []).filter(
            (x) => String(x.custom_id) !== String(cid)
          );
          renderHistoricalVersions();
          toast("Versión eliminada");
        } catch (err) {
          toast(err.message, "err");
        }
        return;
      }
      const dlBtn = e.target.closest("[data-hist-download]");
      if (dlBtn) {
        e.stopPropagation();
        applyHistoricalVersion(dlBtn.dataset.histDownload, true);
        return;
      }
      const appBtn = e.target.closest("[data-hist-apply]");
      if (appBtn) {
        applyHistoricalVersion(appBtn.dataset.histApply, false);
      }
    });
    // Abrir catálogo desde chip rápido
    $("openCatalogFromChipsBtn")?.addEventListener("click", () => setView("catalog"));

    // Eventos en banner inline de códigos beta oficiales
    $("betaCodesBanner")?.addEventListener("click", (e) => {
      const cp = e.target.closest("[data-inline-copy]");
      if (cp) {
        copyText(cp.dataset.inlineCopy, "Código oficial copiado");
        return;
      }
      const use = e.target.closest("[data-inline-use]");
      if (use && state.currentApp) {
        const c = (state.currentApp.official_beta_codes || [])[Number(use.dataset.inlineUse)];
        if (c) queueBranchWithCode(c.app_id, state.currentApp.name || c.game, c.branch, c.code);
      }
    });

    // Modal de importación masiva de versiones
    $("openBulkVersionBtn")?.addEventListener("click", () => {
      if (!state.currentApp) return;
      const realDep = (state.currentApp.depots || []).find((d) => !d.is_shared && (!d.os || d.os === "windows")) || (state.currentApp.depots || []).find((d) => !d.is_shared);
      $("bulkDefaultDepot").value = realDep ? realDep.depot_id : "";
      $("bulkVersionText").value = "";
      $("bulkVersionModal").hidden = false;
      $("bulkVersionText").focus();
    });
    $("confirmBulkVersionBtn")?.addEventListener("click", async () => {
      if (!state.currentApp) return;
      const text = $("bulkVersionText").value.trim();
      if (!text) {
        toast("Pega al menos una línea con comandos download_depot o ManifestIDs.", "err");
        return;
      }
      try {
        const res = await api(`/api/app/${state.currentApp.app_id}/versions/bulk`, {
          method: "POST",
          body: JSON.stringify({
            text,
            default_depot_id: $("bulkDefaultDepot").value.trim(),
            os: $("bulkDefaultOs").value,
          }),
        });
        state.currentApp.historical_versions = res.historical_versions || [];
        $("histFilterInput").hidden = state.currentApp.historical_versions.length <= 4;
        $("statLegacy").textContent = String((state.currentApp.legacy_branch_count || 0) + state.currentApp.historical_versions.length);
        $("noLegacyCallout").hidden = (state.currentApp.legacy_branch_count || 0) > 0 || state.currentApp.historical_versions.length > 0;
        renderHistoricalVersions();
        $("bulkVersionModal").hidden = true;
        loadCatalog(true);
        toast(`Importadas ${res.added} versión(es) a SQLite para ${state.currentApp.name}`, "ok");
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // Eventos de vista Catálogo y Códigos Beta
    $("catalogSearchInput")?.addEventListener("input", () => {
      state.catalogLimit = 48;
      renderCatalogGames();
    });
    $("catalogGenreSelect")?.addEventListener("change", (e) => {
      state.catalogGenre = e.target.value;
      state.catalogLimit = 48;
      renderCatalogGames();
    });
    $("catalogSortSelect")?.addEventListener("change", (e) => {
      state.catalogSort = e.target.value;
      state.catalogLimit = 48;
      renderCatalogGames();
    });
    $("catalogFilterGroup")?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-cat-filter]");
      if (!b) return;
      state.catalogFilter = b.dataset.catFilter;
      state.catalogLimit = 48;
      document.querySelectorAll("#catalogFilterGroup .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
      renderCatalogGames();
    });
    $("catalogLoadMoreBtn")?.addEventListener("click", (e) => {
      const step = Number(e.currentTarget.dataset.step || 48);
      state.catalogLimit = (state.catalogLimit || 48) + step;
      renderCatalogGames();
    });
    $("catalogShowAllBtn")?.addEventListener("click", () => {
      state.catalogLimit = 9999;
      renderCatalogGames();
    });
    $("catalogGamesGrid")?.addEventListener("click", (e) => {
      const dirJump = e.target.closest("[data-dir-q]");
      if (dirJump) {
        const q = dirJump.dataset.dirQ;
        if ($("dirSearchInput")) $("dirSearchInput").value = q;
        state.dirPage = 1;
        state.dirLetter = "";
        renderDirLetterBar();
        state.dirLoadedOnce = true;
        setCatalogTab("directory");
        loadSteamDirectory();
        return;
      }
      const liveBtn = e.target.closest("[data-live-q]");
      if (liveBtn) {
        const q = liveBtn.dataset.liveQ;
        setView("explore");
        $("searchInput").value = q;
        $("searchBtn").click();
        return;
      }
      const card = e.target.closest("[data-cat-appid]");
      if (!card) return;
      setView("explore");
      loadApp(card.dataset.catAppid);
    });

    // Sub-tabs y Directorio completo de 204.134 juegos de Steam
    document.querySelectorAll(".cat-mode-tab").forEach((btn) => {
      btn.addEventListener("click", () => setCatalogTab(btn.dataset.catTab));
    });
    $("dirSearchInput")?.addEventListener("input", () => {
      clearTimeout(_dirSearchTimer);
      _dirSearchTimer = setTimeout(() => {
        state.dirPage = 1;
        loadSteamDirectory();
      }, 140);
    });
    $("dirSortSelect")?.addEventListener("change", (e) => {
      state.dirSort = e.target.value;
      state.dirPage = 1;
      loadSteamDirectory();
    });
    $("dirLayoutGroup")?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-dir-layout]");
      if (!b) return;
      state.dirLayout = b.dataset.dirLayout;
      document.querySelectorAll("#dirLayoutGroup .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
      state.dirPage = 1;
      loadSteamDirectory();
    });
    $("dirLetterBar")?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-dir-letter]");
      if (!b) return;
      state.dirLetter = b.dataset.dirLetter;
      state.dirPage = 1;
      renderDirLetterBar();
      loadSteamDirectory();
    });
    const goDirPage = (p) => {
      const target = Math.max(1, Math.min(state.dirTotalPages || 1, Number(p) || 1));
      if (target === state.dirPage) return;
      state.dirPage = target;
      loadSteamDirectory();
      $("catTabDirectory")?.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    $("dirPrevBtn")?.addEventListener("click", () => goDirPage(state.dirPage - 1));
    $("dirPrevBtnBot")?.addEventListener("click", () => goDirPage(state.dirPage - 1));
    $("dirNextBtn")?.addEventListener("click", () => goDirPage(state.dirPage + 1));
    $("dirNextBtnBot")?.addEventListener("click", () => goDirPage(state.dirPage + 1));
    $("dirPageInput")?.addEventListener("change", (e) => goDirPage(e.target.value));
    $("dirResultsWrap")?.addEventListener("click", (e) => {
      const item = e.target.closest("[data-dir-appid]");
      if (!item) return;
      setView("explore");
      loadApp(item.dataset.dirAppid);
    });
    $("catalogBetaCodesGrid")?.addEventListener("click", (e) => {
      const cp = e.target.closest("[data-bcc-copy]");
      if (cp) {
        copyText(cp.dataset.bccCopy, "Código beta oficial copiado");
        return;
      }
      const use = e.target.closest("[data-bcc-use]");
      if (use && state.catalog) {
        const c = (state.catalog.official_beta_codes || [])[Number(use.dataset.bccUse)];
        if (c) queueBranchWithCode(c.app_id, c.game, c.branch, c.code);
        return;
      }
      const op = e.target.closest("[data-bcc-open]");
      if (op) {
        setView("explore");
        loadApp(op.dataset.bccOpen);
      }
    });
    $("ownCodeQueueBtn")?.addEventListener("click", () => {
      const aid = $("ownCodeAppId").value.replace(/\D/g, "");
      const br = $("ownCodeBranch").value.trim();
      const pw = $("ownCodePass").value.trim();
      if (!aid || !br || !pw) {
        toast("Rellena AppID, nombre de rama y tu código oficial del desarrollador.", "err");
        return;
      }
      queueBranchWithCode(aid, `App ${aid}`, br, pw);
    });

    $("openAddVersionBtn").addEventListener("click", () => {
      if (!state.currentApp) return;
      $("hvVersion").value = "";
      $("hvDate").value = "";
      $("hvLabel").value = "";
      $("hvCommand").value = "";
      $("addVersionModal").hidden = false;
      $("hvVersion").focus();
    });
    $("confirmAddVersionBtn").addEventListener("click", async () => {
      if (!state.currentApp) return;
      const version = $("hvVersion").value.trim();
      const command_text = $("hvCommand").value.trim();
      if (!version || !command_text) {
        toast("Indica el número de versión y al menos un comando o par DepotID ManifestID.", "err");
        return;
      }
      try {
        const res = await api(`/api/app/${state.currentApp.app_id}/versions`, {
          method: "POST",
          body: JSON.stringify({
            version,
            date: $("hvDate").value.trim(),
            os: $("hvOs").value,
            label: $("hvLabel").value.trim(),
            command_text,
          }),
        });
        state.currentApp.historical_versions = res.historical_versions || [];
        $("addVersionModal").hidden = true;
        $("histFilterInput").hidden = state.currentApp.historical_versions.length <= 4;
        $("statLegacy").textContent = String(
          (state.currentApp.legacy_branch_count || 0) + state.currentApp.historical_versions.length
        );
        renderHistoricalVersions();
        toast(`Versión ${version} guardada en el historial de ${state.currentApp.name}`, "ok");
      } catch (err) {
        toast(err.message, "err");
      }
    });
    $("addWholeBranchBtn").addEventListener("click", () => {
      if (!state.currentApp) return;
      addItemToQueue({
        app_id: state.currentApp.app_id,
        app_name: state.currentApp.name,
        installdir: state.currentApp.installdir,
        depot_id: "",
        manifest_id: "",
        branch: state.currentBranch,
        label: `Rama completa '${state.currentBranch}'`,
        mode: "branch",
        os: "",
        language: "",
        download_bytes: 0,
        size_bytes: 0,
      });
    });

    // Filtros de depots
    $("osFilterGroup").addEventListener("click", (e) => {
      const b = e.target.closest("[data-os]");
      if (!b) return;
      state.osFilter = b.dataset.os;
      document.querySelectorAll("#osFilterGroup .seg-btn").forEach((x) => x.classList.toggle("active", x === b));
      renderDepots();
    });
    $("toggleRedist").addEventListener("change", (e) => {
      state.showRedist = e.target.checked;
      renderDepots();
    });
    $("toggleSpanishOnly").addEventListener("change", (e) => {
      state.spanishOnly = e.target.checked;
      renderDepots();
    });
    $("selectAllDepots").addEventListener("change", (e) => {
      const vis = getVisibleDepots();
      if (e.target.checked) vis.forEach((d) => state.selectedDepots.add(d.depot_id));
      else vis.forEach((d) => state.selectedDepots.delete(d.depot_id));
      renderDepots();
    });

    // Eventos en tabla de depots
    $("depotsTbody").addEventListener("change", (e) => {
      if (e.target.classList.contains("depot-check")) {
        const did = e.target.dataset.depotId;
        if (e.target.checked) state.selectedDepots.add(did);
        else state.selectedDepots.delete(did);
        e.target.closest("tr")?.classList.toggle("row-selected", e.target.checked);
        updateSelectionBar();
      }
    });
    $("depotsTbody").addEventListener("input", (e) => {
      const inp = e.target.closest("[data-manifest-input]");
      if (!inp) return;
      const did = inp.dataset.manifestInput;
      const digits = inp.value.replace(/[^\d]/g, "");
      if (digits !== inp.value) inp.value = digits;
      state.customManifests[did] = digits;
      const d = (state.currentApp?.depots || []).find((x) => x.depot_id === did);
      if (d) {
        const mi = getDepotManifest(d);
        inp.classList.toggle("edited", mi.edited);
      }
    });
    $("depotsTbody").addEventListener("click", (e) => {
      const cp = e.target.closest("[data-copy]");
      if (cp) {
        copyText(cp.dataset.copy, `DepotID ${cp.dataset.copy} copiado`);
        return;
      }
      const addBtn = e.target.closest("[data-add-depot]");
      if (addBtn && state.currentApp) {
        const d = (state.currentApp.depots || []).find((x) => x.depot_id === addBtn.dataset.addDepot);
        if (d) {
          addItemToQueue(makeQueueItemFromDepot(d));
          renderDepots();
        }
      }
    });

    // Barra flotante selección
    $("clearSelectionBtn").addEventListener("click", () => {
      state.selectedDepots.clear();
      renderDepots();
    });
    const addSelected = (go) => {
      if (!state.currentApp) return;
      let added = 0;
      for (const did of state.selectedDepots) {
        const d = (state.currentApp.depots || []).find((x) => x.depot_id === did);
        if (d && addItemToQueue(makeQueueItemFromDepot(d), true)) added++;
      }
      state.selectedDepots.clear();
      renderDepots();
      toast(added ? `Añadidos ${added} depot(s) a la cola` : "Los depots ya estaban en la cola", added ? "ok" : "info");
      if (go) setView("queue");
    };
    $("addSelectedBtn").addEventListener("click", () => addSelected(false));
    $("addSelectedGoBtn").addEventListener("click", () => addSelected(true));

    // Cola
    $("queueList").addEventListener("click", (e) => {
      const rm = e.target.closest("[data-q-remove]");
      if (!rm) return;
      const idx = Number(rm.dataset.qRemove);
      if (idx >= 0 && idx < state.queue.length) {
        state.queue.splice(idx, 1);
        persistQueue();
        renderQueue();
        renderDepots();
        refreshScripts();
      }
    });
    $("queueList").addEventListener("input", (e) => {
      const ed = e.target.closest("[data-q-manifest]");
      if (!ed) return;
      const idx = Number(ed.dataset.qManifest);
      const val = ed.value.replace(/[^\d]/g, "");
      if (val !== ed.value) ed.value = val;
      if (state.queue[idx]) {
        state.queue[idx].manifest_id = val;
        persistQueue();
        scheduleScriptsRefresh();
      }
    });
    $("clearQueueBtn").addEventListener("click", () => {
      if (!state.queue.length) return;
      state.queue = [];
      persistQueue();
      renderQueue();
      renderDepots();
      refreshScripts();
      toast("Cola vaciada");
    });

    // Opciones de script
    document.querySelectorAll('input[name="authMode"]').forEach((r) => {
      r.addEventListener("change", () => {
        syncAuthVisibility();
        scheduleScriptsRefresh();
      });
    });
    [
      "optUsername",
      "optOutWin",
      "optOutUnix",
      "optSteamWin",
      "optSteamUnix",
      "optBranchOs",
      "optBranchArch",
      "optBranchLang",
      "optBranchPwd",
      "optAllArchs",
      "optAllLangs",
      "optAllPlats",
      "optCombine",
      "optValidate",
      "optRemember",
      "optAutoDd",
      "optBackup",
      "optLockAcf",
      "optNoMobile",
      "optManifestOnly",
      "optFilelist",
    ].forEach((id) => {
      $(id).addEventListener("input", scheduleScriptsRefresh);
      $(id).addEventListener("change", scheduleScriptsRefresh);
    });
    $("optMaxDl").addEventListener("input", (e) => {
      $("optMaxDlVal").textContent = e.target.value;
      scheduleScriptsRefresh();
    });

    // Script tabs & acciones
    $("scriptTabs").addEventListener("click", (e) => {
      const b = e.target.closest("[data-fmt]");
      if (!b) return;
      state.activeScriptTab = b.dataset.fmt;
      renderScriptPreview();
    });
    $("copyScriptBtn").addEventListener("click", () => {
      const p = getActiveScriptPayload();
      if (p.content) copyText(p.content, `${p.filename} copiado`);
    });
    $("downloadScriptBtn").addEventListener("click", () => {
      downloadScriptFormat(state.activeScriptTab);
    });
    document.querySelectorAll("[data-quickdl]").forEach((btn) => {
      btn.addEventListener("click", () => downloadScriptFormat(btn.dataset.quickdl));
    });

    // Modal manual
    const syncManualMode = () => {
      const isBranch = $("manMode").value === "branch";
      $("manDepotWrap").hidden = isBranch;
      $("manManifestWrap").hidden = isBranch;
      $("manBranchWrap").hidden = !isBranch;
      $("manBranchPwdWrap").hidden = !isBranch;
    };
    $("manMode").addEventListener("change", syncManualMode);

    $("openManualModalBtn").addEventListener("click", () => {
      $("manMode").value = "manifest";
      syncManualMode();
      $("manAppId").value = state.currentApp?.app_id || "";
      $("manAppName").value = state.currentApp?.name || "";
      $("manDepotId").value = "";
      $("manManifestId").value = "";
      $("manBranchName").value = "";
      $("manBranchPwd").value = "";
      $("manLabel").value = "";
      $("manualModal").hidden = false;
      ($("manAppId").value ? $("manDepotId") : $("manAppId")).focus();
    });
    $("saveManualBtn").addEventListener("click", () => {
      const mode = $("manMode").value;
      const aid = $("manAppId").value.replace(/[^\d]/g, "");
      if (!aid) {
        toast("El AppID numérico es obligatorio.", "err");
        return;
      }
      if (mode === "branch") {
        const br = $("manBranchName").value.trim();
        if (!br) {
          toast("Indica el nombre de la rama beta.", "err");
          return;
        }
        const bp = $("manBranchPwd").value.trim();
        addItemToQueue({
          app_id: aid,
          app_name: $("manAppName").value.trim() || `App ${aid}`,
          installdir: $("manAppName").value.trim() || `app_${aid}`,
          depot_id: "",
          manifest_id: "",
          branch: br,
          branch_password: bp,
          label: $("manLabel").value.trim() || `Rama '${br}'${bp ? " (con clave)" : ""}`,
          mode: "branch",
          os: "",
          language: "",
          download_bytes: 0,
          size_bytes: 0,
        });
      } else {
        const did = $("manDepotId").value.replace(/[^\d]/g, "");
        const mid = $("manManifestId").value.replace(/[^\d]/g, "");
        if (!did) {
          toast("El DepotID numérico es obligatorio.", "err");
          return;
        }
        addItemToQueue({
          app_id: aid,
          app_name: $("manAppName").value.trim() || `App ${aid}`,
          installdir: $("manAppName").value.trim() || `app_${aid}`,
          depot_id: did,
          manifest_id: mid,
          branch: "manual",
          label: $("manLabel").value.trim() || `Depot ${did}`,
          mode: "manifest",
          os: "",
          language: "",
          download_bytes: 0,
          size_bytes: 0,
        });
      }
      $("manualModal").hidden = true;
      renderQueue();
      refreshScripts();
    });

    // Perfiles
    $("openSaveProfileBtn").addEventListener("click", () => openProfileModal(null));
    $("confirmSaveProfileBtn").addEventListener("click", saveProfileFromModal);
    $("profilesGrid").addEventListener("click", async (e) => {
      const loadBtn = e.target.closest("[data-prof-load]");
      if (loadBtn) {
        const p = state.profiles.find((x) => x.id === Number(loadBtn.dataset.profLoad));
        if (p) {
          state.queue = JSON.parse(JSON.stringify(p.items || []));
          persistQueue();
          updateQueueBadges();
          toast(`Perfil "${p.name}" cargado en la cola`, "ok");
          setView("queue");
        }
        return;
      }
      const inspBtn = e.target.closest("[data-prof-inspect]");
      if (inspBtn) {
        setView("explore");
        loadApp(inspBtn.dataset.profInspect);
        return;
      }
      const editBtn = e.target.closest("[data-prof-edit]");
      if (editBtn) {
        const p = state.profiles.find((x) => x.id === Number(editBtn.dataset.profEdit));
        if (p) openProfileModal(p);
        return;
      }
      const delBtn = e.target.closest("[data-prof-del]");
      if (delBtn) {
        const id = Number(delBtn.dataset.profDel);
        if (!confirm("¿Eliminar este perfil guardado?")) return;
        try {
          await api(`/api/profiles/${id}`, { method: "DELETE" });
          toast("Perfil eliminado");
          await loadProfiles();
        } catch (err) {
          toast(err.message, "err");
        }
      }
    });

    $("exportProfilesBtn").addEventListener("click", () => {
      const payload = JSON.stringify({ exported_at: new Date().toISOString(), profiles: state.profiles }, null, 2);
      triggerBlobDownload(payload, "retrodepot_perfiles.json", "application/json;charset=utf-8");
      toast("Perfiles exportados en JSON", "ok");
    });

    $("importProfilesInput").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      e.target.value = "";
      if (!file) return;
      try {
        const parsed = JSON.parse(await file.text());
        const arr = Array.isArray(parsed) ? parsed : parsed.profiles;
        const res = await api("/api/profiles/import", { method: "POST", body: JSON.stringify({ profiles: arr }) });
        toast(`Importados ${res.imported} perfil(es)`, "ok");
        await loadProfiles();
      } catch (err) {
        toast(`Error importando JSON: ${err.message}`, "err");
      }
    });

    // ACF
    $("loadSampleAcfBtn").addEventListener("click", () => {
      $("acfTextarea").value = SAMPLE_ACF;
      analyzeAcf();
    });
    $("acfFileInput").addEventListener("change", async (e) => {
      const f = e.target.files?.[0];
      e.target.value = "";
      if (!f) return;
      $("acfTextarea").value = await f.text();
      analyzeAcf();
    });
    $("analyzeAcfBtn").addEventListener("click", analyzeAcf);
    $("clearAcfBtn").addEventListener("click", () => {
      $("acfTextarea").value = "";
      $("acfResultBox").hidden = true;
      $("downloadPatchedAcfBtn").disabled = true;
      state.lastAcfResult = null;
    });
    $("downloadPatchedAcfBtn").addEventListener("click", () => {
      if (!state.lastAcfResult?.patched_acf) return;
      const aid = state.lastAcfResult.appid || "APPID";
      triggerBlobDownload(state.lastAcfResult.patched_acf, `appmanifest_${aid}.acf`);
      toast(`Descargado appmanifest_${aid}.acf corregido`, "ok");
    });
    $("quickAcfBtn").addEventListener("click", () => {
      const id = $("quickAcfId").value.replace(/[^\d]/g, "");
      renderLockCommands(id || "APPID");
      toast(`Comandos actualizados para AppID ${id || "APPID"}`);
    });
    $("quickAcfId").addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("quickAcfBtn").click();
    });
    $("acfLockCommands").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-copy]");
      if (btn) copyText(btn.dataset.copy, "Comando copiado");
    });

    // Mi Biblioteca Steam
    document.querySelectorAll("[data-lib-method]").forEach((btn) => {
      btn.addEventListener("click", () => setLibMethod(btn.dataset.libMethod));
    });
    $("libScanLocalBtn")?.addEventListener("click", () => scanLocalSteamLibrary(false));
    $("libQuickScanBtn")?.addEventListener("click", () => scanLocalSteamLibrary(false));
    $("libClearBtn")?.addEventListener("click", async () => {
      if (!confirm("¿Vaciar la lista de juegos guardados en Mi Biblioteca? (No borra nada de tu Steam real.)")) return;
      try {
        const res = await api("/api/library", { method: "DELETE" });
        if (res.library) applyLibraryPayload(res.library);
        toast("Lista de biblioteca vaciada");
      } catch (err) {
        toast(err.message, "err");
      }
    });
    $("libFolderInput")?.addEventListener("change", async (e) => {
      await handleLibraryFiles(e.target.files);
      e.target.value = "";
    });
    $("libFilesInput")?.addEventListener("change", async (e) => {
      await handleLibraryFiles(e.target.files);
      e.target.value = "";
    });
    const dz = $("libDropZone");
    if (dz) {
      ["dragenter", "dragover"].forEach((ev) =>
        dz.addEventListener(ev, (e) => {
          e.preventDefault();
          dz.classList.add("dragover");
        })
      );
      ["dragleave", "drop"].forEach((ev) =>
        dz.addEventListener(ev, (e) => {
          e.preventDefault();
          dz.classList.remove("dragover");
        })
      );
      dz.addEventListener("drop", async (e) => {
        if (e.dataTransfer?.files?.length) await handleLibraryFiles(e.dataTransfer.files);
      });
    }
    $("libSyncApiBtn")?.addEventListener("click", async () => {
      const profile = ($("libSteamProfileInput")?.value || "").trim();
      const apiKey = ($("libSteamApiKeyInput")?.value || "").trim();
      if (!profile || !apiKey) {
        toast("Introduce tu perfil de Steam y tu Steam Web API Key gratuita.", "err");
        return;
      }
      const btn = $("libSyncApiBtn");
      btn.disabled = true;
      btn.textContent = "Sincronizando...";
      try {
        const data = await api("/api/library/import-steam-api", {
          method: "POST",
          body: JSON.stringify({ profile, api_key: apiKey }),
        });
        applyLibraryPayload(data);
        $("libSteamApiKeyInput").value = "";
        toast(`¡Sincronizados ${data.sync?.imported || 0} juego(s) de tu cuenta Steam! (API key no guardada)`, "ok");
      } catch (err) {
        toast(err.message, "err");
      } finally {
        btn.disabled = false;
        btn.textContent = "Sincronizar biblioteca";
      }
    });
    $("libManualAddBtn")?.addEventListener("click", async () => {
      const raw = ($("libManualInput")?.value || "").trim();
      if (!raw) return;
      try {
        const data = await api("/api/library/import", {
          method: "POST",
          body: JSON.stringify({ text: raw, source: "manual" }),
        });
        applyLibraryPayload(data);
        $("libManualInput").value = "";
        toast(`Añadido(s) ${data.imported || 0} juego(s) a Mi Biblioteca`, "ok");
      } catch (err) {
        toast(err.message, "err");
      }
    });
    $("libManualInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") $("libManualAddBtn")?.click();
    });
    $("libSearchInput")?.addEventListener("input", renderLibrary);
    $("libSortSelect")?.addEventListener("change", (e) => {
      state.libSort = e.target.value;
      renderLibrary();
    });
    $("libFilterGroup")?.addEventListener("click", (e) => {
      const b = e.target.closest("[data-lib-filter]");
      if (!b) return;
      state.libFilter = b.dataset.libFilter;
      $("libFilterGroup").querySelectorAll(".seg-btn").forEach((x) => x.classList.toggle("active", x === b));
      renderLibrary();
    });
    $("libraryGamesGrid")?.addEventListener("click", async (e) => {
      const delBtn = e.target.closest("[data-lib-del]");
      if (delBtn) {
        e.stopPropagation();
        const aid = delBtn.dataset.libDel;
        try {
          await api(`/api/library/${aid}`, { method: "DELETE" });
          await loadLibrary(false);
          toast("Juego quitado de Mi Biblioteca");
        } catch (err) {
          toast(err.message, "err");
        }
        return;
      }
      const lockBtn = e.target.closest("[data-lib-lock]");
      if (lockBtn) {
        e.stopPropagation();
        const aid = lockBtn.dataset.libLock;
        try {
          const res = await api("/api/library/toggle-acf-lock", {
            method: "POST",
            body: JSON.stringify({ app_id: aid }),
          });
          await loadLibrary(false);
          toast(res.acf_locked ? "appmanifest_*.acf bloqueado en solo lectura 🔒" : "appmanifest_*.acf desbloqueado 🔓", "ok");
        } catch (err) {
          toast(err.message, "err");
        }
        return;
      }
      const openEl = e.target.closest("[data-lib-open]");
      if (openEl) {
        setView("explore");
        loadApp(openEl.dataset.libOpen);
      }
    });
    $("toggleOwnedHeroBtn")?.addEventListener("click", async () => {
      if (!state.currentApp) return;
      const aid = String(state.currentApp.app_id);
      try {
        if (state.ownedMap.has(aid)) {
          await api(`/api/library/${aid}`, { method: "DELETE" });
          await loadLibrary(false);
          toast(`${state.currentApp.name} quitado de Mi Biblioteca`);
        } else {
          const data = await api("/api/library/import", {
            method: "POST",
            body: JSON.stringify({
              games: [{ app_id: aid, name: state.currentApp.name, source: "manual" }],
              source: "manual",
            }),
          });
          applyLibraryPayload(data);
          toast(`${state.currentApp.name} añadido a Mi Biblioteca ✓`, "ok");
        }
      } catch (err) {
        toast(err.message, "err");
      }
    });

    // Guías y alternativas
    $("openFindVersionGuideBtn")?.addEventListener("click", () =>
      openFindVersionGuideModal(($("histFilterInput")?.value || "").trim())
    );
    $("wsbGuideBtn")?.addEventListener("click", () =>
      openFindVersionGuideModal(($("histFilterInput")?.value || "").trim())
    );
    $("catalogGuideLinkBtn")?.addEventListener("click", () => openFindVersionGuideModal(""));
    $("guidesOpenModalBtn")?.addEventListener("click", () => openFindVersionGuideModal(($("mfVerInput")?.value || "").trim()));
    $("fgActionAddOne")?.addEventListener("click", () => {
      $("findVersionModal").hidden = true;
      setView("explore");
      $("openAddVersionBtn")?.click();
    });
    $("fgActionImportBulk")?.addEventListener("click", () => {
      $("findVersionModal").hidden = true;
      setView("explore");
      $("openBulkVersionBtn")?.click();
    });
    $("fgActionQuickPaste")?.addEventListener("click", () => {
      $("findVersionModal").hidden = true;
      setView("explore");
      $("pasteInput")?.focus();
    });
    $("fgOpenFullGuidesBtn")?.addEventListener("click", () => {
      $("findVersionModal").hidden = true;
      setView("guides");
    });
    $("mfUpdateBtn")?.addEventListener("click", renderManifestFinderLinks);
    $("mfAppInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") renderManifestFinderLinks();
    });
    $("mfVerInput")?.addEventListener("keydown", (e) => {
      if (e.key === "Enter") renderManifestFinderLinks();
    });
    $("optOutWin")?.addEventListener("input", updateSavedCfgPreview);
    $("optUsername")?.addEventListener("input", () => {
      try {
        localStorage.setItem("retrodepot_steam_user", $("optUsername").value.trim().toLowerCase());
      } catch {}
    });

    $("diagChips").addEventListener("click", (e) => {
      const b = e.target.closest("[data-diag]");
      if (!b) return;
      state.activeDiag = b.dataset.diag;
      renderDiagnostics();
    });
    $("altSearchBtn").addEventListener("click", renderAltLinks);
    $("altSearchInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") renderAltLinks();
    });

    // Cierre de modales
    document.querySelectorAll(".modal-close").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.close;
        if (target) $(target).hidden = true;
      });
    });
    document.querySelectorAll(".modal-backdrop").forEach((bd) => {
      bd.addEventListener("click", (e) => {
        if (e.target === bd) bd.hidden = true;
      });
    });

    // Atajos de teclado
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        $("searchDropdown").hidden = true;
        document.querySelectorAll(".modal-backdrop").forEach((m) => (m.hidden = true));
        closeMobileSidebar();
      } else if (e.key === "/" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
        e.preventDefault();
        if (state.view !== "explore") setView("explore");
        $("searchInput").focus();
        $("searchInput").select();
      }
    });
  }

  // ---------------- ARRANQUE ----------------
  function init() {
    try {
      const savedUser = localStorage.getItem("retrodepot_steam_user");
      if (savedUser && $("optUsername") && !$("optUsername").value) {
        $("optUsername").value = savedUser;
      }
    } catch {}
    bindEvents();
    syncAuthVisibility();
    updateQueueBadges();
    renderDiagnostics();
    renderManifestFinderLinks();
    renderAltLinks();
    renderLockCommands("367520");
    loadProfiles();
    loadCatalog(true).then(() => updateCatalogOwnedCount());
    loadLibrary(true);
    loadDepotDownloaderLatest();
    // Cargar Terraria (105600) por defecto para mostrar v1.4.5.1 y ramas legadas al instante
    loadApp("105600");
  }

  document.addEventListener("DOMContentLoaded", init);
})();
