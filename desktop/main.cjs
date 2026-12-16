const { app, BrowserWindow, dialog, ipcMain, protocol, shell } = require("electron");
const { execFile } = require("node:child_process");
const { randomUUID } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");

const APPLICATION_NAME = "Galactic Exploration Archive";
const ARCHIVE_FILE = "archive.sqlite3";
const ROOT = path.resolve(__dirname, "..");
const UI_ROOT = path.join(ROOT, "ui");
const UI_ENTRY = path.join(UI_ROOT, "index.html");
const UI_URL = "archive://desktop/index.html";
const OPENAI_BILLING_URL = "https://platform.openai.com/settings/organization/billing/overview";
const WORKER = path.join(ROOT, "backend", "main.py");
const modelSession = require("./model-session.cjs")();
const OPERATIONS = new Set([
  "state", "probe", "setup", "sync", "settings",
  "galaxy", "system", "naval", "shipDetail", "mapSettings", "route", "dossier", "dossierPrompt",
  "colonies", "colony", "setColonyType", "suggestColonyType", "setColonyRemoved",
  "terraforming", "calculateTerraforming", "createTerraformingReport",
  "academyProfiles", "updateAcademy",
  "governorSelection", "appointGovernor",
  "sectors", "sector", "sectorGovernorSelection", "appointSectorGovernor",
  "groupOverview", "science", "historicalArchive", "keepHistoricalRecord", "removeHistoricalRecord",
  "updateScience", "deleteSurveyOutcome", "deleteMilestone", "updateCommanderOrigin",
  "xenology", "updateXenology", "generateXenoLore",
  "commanders", "commander", "shipClasses", "shipClass", "setShipClassStandard", "setShipClassRemoved",
  "generateDossier", "importDossier", "importArtwork", "generateArtwork",
  "reportEditor", "saveManualReport", "importManualReport",
  "events", "eventAction", "dismissEvents", "eventPreferences", "history", "historyMap", "createMilestone",
  "eventReport", "generateEventReport", "deleteEventReport", "deleteDossier",
  "stellarReport", "generateStellarReport", "deleteStellarReport",
  "fleetReport", "generateFleetReport", "deleteFleetReport", "renameFleetReport",
  "shipReport", "generateShipReport", "deleteShipReport", "renameShipReport",
  "colonyReport", "generateColonyReport", "deleteColonyReport", "renameColonyReport",
  "shipClassReport", "generateShipClassReport", "deleteShipClassReport", "renameShipClassReport",
  "commanderReport", "generateCommanderReport", "deleteCommanderReport", "renameCommanderReport",
  "academyReport", "generateAcademyReport", "deleteAcademyReport", "renameAcademyReport",
  "sectorReport", "generateSectorReport", "deleteSectorReport", "renameSectorReport",
  "xenoReports", "saveXenoReport", "saveXenoArtwork", "importXenoReport", "importXenoArtwork",
  "deleteXenoReport", "deleteXenoArtwork",
  "search", "eventNote", "notifications", "notificationAction",
  "recordArtwork", "recordArtworkPrompt", "importRecordArtwork", "generateRecordArtwork",
  "apiCreditBalance", "saveApiCreditBalance", "refreshModels",
  "renameDossier", "renameEventReport", "renameStellarReport",
  "renameArtwork", "deleteArtwork", "renameRecordArtwork", "deleteRecordArtwork",
  "backupList", "backupCreate", "backupInspect", "backupRestore"
]);
const LONG_OPERATIONS = new Set([
  "generateXenoLore",
  "generateDossier", "generateArtwork", "generateEventReport", "generateStellarReport", "generateFleetReport",
  "generateShipReport", "generateColonyReport", "generateShipClassReport", "generateCommanderReport", "suggestColonyType", "generateRecordArtwork",
  "saveManualReport", "importManualReport", "createTerraformingReport", "generateAcademyReport", "generateSectorReport",
  "saveXenoReport", "saveXenoArtwork", "importXenoReport", "importXenoArtwork",
  "backupCreate", "backupInspect", "backupRestore", "backupExport"
]);
const ARTIFACT_DELETIONS = new Set([
  "deleteXenoReport", "deleteXenoArtwork",
  "removeHistoricalRecord",
  "deleteEventReport", "deleteDossier", "deleteStellarReport", "deleteFleetReport", "deleteShipReport",
  "deleteColonyReport", "deleteShipClassReport", "deleteCommanderReport", "deleteAcademyReport", "deleteSectorReport", "deleteArtwork", "deleteRecordArtwork",
]);
const IMPORT_OPERATIONS = new Map([
  ["importXenoReport", "manual-report"], ["importXenoArtwork", "artwork"],
  ["importDossier", "report"], ["importManualReport", "manual-report"],
  ["importArtwork", "artwork"], ["importRecordArtwork", "artwork"]
]);
const PICKER_TYPES = {
  report: { name: "Surveyor report or export", extensions: ["pdf", "json"] },
  "manual-report": { name: "Report files", extensions: ["pdf", "json", "txt", "md"] },
  artwork: { name: "Archive artwork", extensions: ["png", "jpg", "jpeg", "webp"] },
  emblem: { name: "Civilisation emblem", extensions: ["png", "jpg", "jpeg", "webp"] }
};
const BACKUP_TYPE = { name: "Galactic Exploration Archive backup", extensions: ["gea-backup"] };
const ARTIFACT_TYPES = new Map([
  [".pdf", "application/pdf"], [".json", "application/json"],
  [".png", "image/png"], [".jpg", "image/jpeg"], [".jpeg", "image/jpeg"], [".webp", "image/webp"]
]);
const MAX_ARTIFACT_BYTES = 40 * 1024 * 1024;
const previewGrants = new Map();
const importSelections = new Map();
const backupSelections = new Map();
const UI_TYPES = new Map([
  [".html", "text/html; charset=utf-8"], [".css", "text/css; charset=utf-8"],
  [".js", "text/javascript; charset=utf-8"], [".mjs", "text/javascript; charset=utf-8"],
  [".svg", "image/svg+xml"], [".png", "image/png"], [".jpg", "image/jpeg"],
  [".webp", "image/webp"], [".woff2", "font/woff2"], [".ttf", "font/ttf"],
  [".pfb", "application/octet-stream"], [".bcmap", "application/octet-stream"]
]);
const CONTENT_POLICY = [
  "default-src 'none'", "script-src 'self'", "style-src 'self'",
  "worker-src 'self' blob:", "connect-src 'self'", "img-src 'self' data: blob:",
  "font-src 'self' blob: data:", "base-uri 'none'",
  "frame-ancestors 'none'", "form-action 'none'"
].join("; ");

app.setName(APPLICATION_NAME);
if (process.env.GALACTIC_ARCHIVE_DATA_DIR) {
  const browserProfile = path.join(
    path.resolve(process.env.GALACTIC_ARCHIVE_DATA_DIR), "DesktopProfile"
  );
  fs.mkdirSync(browserProfile, { recursive: true });
  app.setPath("userData", browserProfile);
}
protocol.registerSchemesAsPrivileged([{
  scheme: "archive",
  privileges: { standard: true, secure: true, supportFetchAPI: true }
}]);

function registerInterface() {
  protocol.handle("archive", async (request) => {
    const url = new URL(request.url);
    if (request.method !== "GET" || url.hostname !== "desktop") {
      return new Response(null, { status: 404 });
    }
    if (url.pathname.startsWith("/artifacts/")) {
      return serveArtifact(url.pathname.slice("/artifacts/".length));
    }
    try {
      const filename = path.resolve(UI_ROOT, "." + decodeURIComponent(url.pathname));
      const relative = path.relative(UI_ROOT, filename);
      const type = UI_TYPES.get(path.extname(filename).toLowerCase());
      if (!type || relative.startsWith("..") || path.isAbsolute(relative)) {
        return new Response(null, { status: 404 });
      }
      return new Response(await fs.promises.readFile(filename), {
        headers: {
          "Content-Type": type,
          "Content-Security-Policy": CONTENT_POLICY,
          "X-Content-Type-Options": "nosniff"
        }
      });
    } catch {
      return new Response(null, { status: 404 });
    }
  });
}

async function serveArtifact(key) {
  const item = previewGrants.get(key);
  if (!item || item.expires < Date.now()) return new Response(null, { status: 404 });
  try {
    return new Response(await fs.promises.readFile(item.path), {
      headers: {
        "Content-Type": item.mimeType,
        "Content-Security-Policy": CONTENT_POLICY,
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store"
      }
    });
  } catch {
    return new Response(null, { status: 404 });
  }
}

function archiveDirectory() {
  if (process.env.GALACTIC_ARCHIVE_DATA_DIR) {
    return path.resolve(process.env.GALACTIC_ARCHIVE_DATA_DIR);
  }
  const portable = path.join(path.dirname(app.getPath("exe")), "ArchiveData");
  const fallback = path.join(
    process.env.LOCALAPPDATA || app.getPath("appData"),
    "GalacticExplorationArchive"
  );
  if (!app.isPackaged) return path.join(fallback, "ArchiveData");
  if (fs.existsSync(path.join(fallback, "ArchiveData", ARCHIVE_FILE))) {
    if (!fs.existsSync(path.join(portable, ARCHIVE_FILE))) {
      return path.join(fallback, "ArchiveData");
    }
  }
  try {
    fs.mkdirSync(portable, { recursive: true });
    const testDirectory = fs.mkdtempSync(path.join(portable, ".access-"));
    fs.rmdirSync(testDirectory);
    return portable;
  } catch (error) {
    if (fs.existsSync(path.join(portable, ARCHIVE_FILE))) {
      throw new Error("The existing ArchiveData folder is not writable.");
    }
    return path.join(fallback, "ArchiveData");
  }
}

function choosePython() {
  const bundled = path.join(process.resourcesPath, "python", "python.exe");
  if (fs.existsSync(bundled)) return { command: bundled, args: [] };
  if (process.env.GALACTIC_ARCHIVE_PYTHON) {
    return { command: process.env.GALACTIC_ARCHIVE_PYTHON, args: [] };
  }
  return { command: "py.exe", args: ["-3.12"] };
}

function backendFailure(code, message) {
  return { ok: false, error: { code, message } };
}

function runWorker(operation, payload, dataDirectory) {
  return new Promise((resolve) => {
    const python = choosePython();
    const args = [
      ...python.args, "-E", "-s", "-B", "-X", "utf8",
      WORKER, operation, "--data-dir", dataDirectory, ...modelSession.workerArgs()
    ];
    const child = execFile(
      python.command,
      args,
      { windowsHide: true, timeout: LONG_OPERATIONS.has(operation) ? 210000 : 90000, maxBuffer: 16 * 1024 * 1024 },
      (error, stdout) => {
        if (error?.code === "ENOENT") {
          resolve(backendFailure("worker_unavailable", "The Python runtime could not be found."));
          return;
        }
        try {
          const response = JSON.parse(stdout);
          if (typeof response?.ok !== "boolean") throw new Error("Invalid response");
          resolve(modelSession.receive(operation, response));
        } catch {
          const message = error?.killed
            ? "The operation took too long. Try again."
            : "The archive worker could not finish this operation.";
          resolve(backendFailure("worker_error", message));
        }
      }
    );
    child.stdin.on("error", () => {
      // The process callback handles early startup failure.
    });
    child.stdin.end(JSON.stringify(payload), "utf8");
  });
}

let mainWindow;
let workerQueue = Promise.resolve();
let pendingRequests = 0;

function checkSender(event) {
  if (
    !mainWindow ||
    event.sender !== mainWindow.webContents ||
    event.senderFrame !== event.sender.mainFrame ||
    event.senderFrame.url !== UI_URL
  ) {
    throw new Error("Archive actions require the main application window.");
  }
}

function boundedGrant(map, key, value) {
  for (const [entry, item] of map) {
    if (item.expires < Date.now()) map.delete(entry);
  }
  if (map.size >= 80) map.delete(map.keys().next().value);
  map.set(key, { ...value, expires: Date.now() + 30 * 60 * 1000 });
}

function inside(directory, filename) {
  const relative = path.relative(directory, filename);
  return relative && !relative.startsWith("..") && !path.isAbsolute(relative);
}

function queuedWorker(operation, payload, directory) {
  if (pendingRequests >= 12) {
    return Promise.resolve(backendFailure("archive_busy", "Wait for the current archive operation to finish."));
  }
  pendingRequests += 1;
  const task = workerQueue.then(() => runWorker(operation, payload, directory));
  workerQueue = task.then(() => undefined, () => undefined);
  return task.finally(() => { pendingRequests -= 1; });
}

async function artifact(dataDirectory, query) {
  const id = value => typeof value === "string" && /^[a-zA-Z0-9_.:-]{1,160}$/.test(value);
  const fleetId = value => typeof value === "string" && /^(?:fleet|subfleet):[0-9]{1,19}$/.test(value);
  const recordId = value => Number.isSafeInteger(value) && value > 0;
  const academyId = value => typeof value === "string" && /^[1-9][0-9]{0,15}$/.test(value) && recordId(Number(value));
  if (!query || !id(query.fileId)) {
    throw new Error("Choose a file belonging to this archive record.");
  }
  let operation, scope;
  if (Object.hasOwn(query, "xenoId")) {
    if (typeof query.xenoId !== "string" || !query.xenoId || query.xenoId.length > 512) {
      throw new Error("Choose a file in this Xenology dossier.");
    }
    operation = "xenoFile";
    scope = { entryId: query.xenoId };
  } else if (Object.hasOwn(query, "entryId")) {
    if (typeof query.entryId !== "string" || !/^[0-9a-f]{32}$/.test(query.entryId)) {
      throw new Error("Choose a filed item from Government Records.");
    }
    operation = "historicalArchiveFile";
    scope = { entryId: query.entryId };
  } else if (Object.hasOwn(query, "targetKind")) {
    const validTarget = (["system", "star"].includes(query.targetKind) && Number.isSafeInteger(query.targetId)) ||
      (query.targetKind === "event" && id(query.targetId)) || (query.targetKind === "fleet" && fleetId(query.targetId)) ||
      (["ship", "colony", "ship-class", "commander", "terraforming", "sector"].includes(query.targetKind) && recordId(query.targetId)) ||
      (query.targetKind === "academy" && academyId(query.targetId));
    if (!validTarget) {
      throw new Error("Choose a file belonging to this archive record.");
    }
    operation = "recordArtworkFile";
    scope = { targetKind: query.targetKind, targetId: query.targetId };
  } else if (Object.hasOwn(query, "classId")) {
    if (!recordId(query.classId)) throw new Error("Choose a file belonging to this ship class.");
    operation = "shipClassReportFile";
    scope = { classId: query.classId };
  } else if (Object.hasOwn(query, "commanderId")) {
    if (!recordId(query.commanderId)) throw new Error("Choose a file belonging to this commander.");
    operation = "commanderReportFile";
    scope = { commanderId: query.commanderId };
  } else if (Object.hasOwn(query, "academyId")) {
    if (!academyId(query.academyId)) throw new Error("Choose a file belonging to this academy.");
    operation = "academyReportFile";
    scope = { academyId: query.academyId };
  } else if (Object.hasOwn(query, "sectorId")) {
    if (!recordId(query.sectorId)) throw new Error("Choose a file belonging to this sector.");
    operation = "sectorReportFile";
    scope = { sectorId: query.sectorId };
  } else if (Object.hasOwn(query, "colonyId")) {
    if (!recordId(query.colonyId)) throw new Error("Choose a file belonging to this colony.");
    operation = "colonyReportFile";
    scope = { colonyId: query.colonyId };
  } else if (Object.hasOwn(query, "shipId")) {
    if (!recordId(query.shipId)) throw new Error("Choose a file belonging to this ship.");
    operation = "shipReportFile";
    scope = { shipId: query.shipId };
  } else if (Object.hasOwn(query, "fleetId")) {
    if (!fleetId(query.fleetId)) throw new Error("Choose a file belonging to this fleet.");
    operation = "fleetReportFile";
    scope = { fleetId: query.fleetId };
  } else if (id(query.eventId) && !Object.hasOwn(query, "bodyId")) {
    operation = "eventReportFile";
    scope = { eventId: query.eventId };
  } else if (Number.isSafeInteger(query.bodyId) && !Object.hasOwn(query, "eventId")) {
    operation = "dossierFile";
    scope = { bodyId: query.bodyId };
  } else if (Number.isSafeInteger(query.systemId) && !Object.hasOwn(query, "eventId") && !Object.hasOwn(query, "bodyId") &&
             (query.starId == null || Number.isSafeInteger(query.starId))) {
    operation = "stellarReportFile";
    scope = { systemId: query.systemId, starId: query.starId ?? null };
  } else {
    throw new Error("Choose a file belonging to this archive record.");
  }
  const reply = await queuedWorker(operation, { ...scope, fileId: query.fileId }, dataDirectory);
  if (!reply.ok) throw new Error(reply.error.message);
  const item = reply.result;
  const directory = await fs.promises.realpath(dataDirectory);
  const file = await fs.promises.realpath(item.path);
  const name = path.basename(item.name || file);
  const mimeType = ARTIFACT_TYPES.get(path.extname(file).toLowerCase());
  const stat = await fs.promises.stat(file);
  if (!inside(directory, file) || !mimeType || mimeType !== item.mimeType ||
      !stat.isFile() || stat.size > MAX_ARTIFACT_BYTES) {
    throw new Error("The archive file could not be opened safely.");
  }
  return { path: file, name, kind: item.kind, mimeType, fileId: query.fileId };
}

function registerIpc(dataDirectory) {
  ipcMain.handle("archive:open-api-billing", async (event) => {
    checkSender(event);
    try {
      await shell.openExternal(OPENAI_BILLING_URL);
    } catch {
      throw new Error("The OpenAI billing page could not be opened in your browser.");
    }
  });

  ipcMain.handle("archive:pick-database", async (event) => {
    checkSender(event);
    const result = await dialog.showOpenDialog(mainWindow, {
      title: "Select the Aurora save database",
      properties: ["openFile", "dontAddToRecent"],
      filters: [
        { name: "Aurora database", extensions: ["db", "sqlite", "sqlite3"] },
        { name: "All files", extensions: ["*"] }
      ]
    });
    return result.canceled ? null : result.filePaths[0] || null;
  });

  ipcMain.handle("archive:pick-dossier-file", async (event, query) => {
    checkSender(event);
    const kind = query?.kind;
    const filter = Object.hasOwn(PICKER_TYPES, kind) && PICKER_TYPES[kind];
    if (!filter) throw new Error("Choose a report, data export or image.");
    const result = await dialog.showOpenDialog(mainWindow, {
      title: {
        report: "Import an existing survey report or data export",
        "manual-report": "Import a report",
        emblem: "Select civilisation emblem",
        artwork: "Import artwork"
      }[kind],
      properties: ["openFile", "dontAddToRecent"],
      filters: [filter]
    });
    const selection = result.canceled ? null : result.filePaths[0] || null;
    if (selection) boundedGrant(importSelections, selection, { kind });
    return selection;
  });

  ipcMain.handle("archive:pick-backup", async event => {
    checkSender(event);
    const choice = await dialog.showOpenDialog(mainWindow, {
      title: "Select an archive backup", properties: ["openFile", "dontAddToRecent"], filters: [BACKUP_TYPE]
    });
    const file = choice.filePaths[0];
    if (choice.canceled || !file) return null;
    const token = randomUUID();
    boundedGrant(backupSelections, token, { file });
    return token;
  });

  ipcMain.handle("archive:export-backup", async (event, backupId) => {
    checkSender(event);
    if (typeof backupId !== "string" || backupId.length > 120) throw new Error("Choose a saved backup.");
    const choice = await dialog.showSaveDialog(mainWindow, {
      title: "Export archive backup", defaultPath: "Galactic-Exploration-Archive.gea-backup",
      filters: [BACKUP_TYPE], properties: ["dontAddToRecent", "showOverwriteConfirmation"]
    });
    if (choice.canceled || !choice.filePath) return false;
    const result = await queuedWorker("backupExport", { backupId, targetPath: choice.filePath }, dataDirectory);
    if (!result.ok) throw new Error(result.error.message);
    return result.result;
  });

  ipcMain.handle("archive:dossier-file", async (event, action, query) => {
    checkSender(event);
    const item = await artifact(dataDirectory, query);
    if (action === "preview") {
      const key = randomUUID();
      boundedGrant(previewGrants, key, item);
      return {
        url: "archive://desktop/artifacts/" + key,
        name: item.name, kind: item.kind, mimeType: item.mimeType
      };
    }
    if (action === "export") {
      const extension = path.extname(item.path).toLowerCase();
      const selected = await dialog.showSaveDialog(mainWindow, {
        title: "Export archive file", defaultPath: item.name,
        filters: [{ name: "Archive file", extensions: [extension.slice(1)] }],
        properties: ["dontAddToRecent", "showOverwriteConfirmation"]
      });
      if (selected.canceled || !selected.filePath) return false;
      const target = path.resolve(selected.filePath);
      const targetDir = await fs.promises.realpath(path.dirname(target));
      const safeTarget = path.join(targetDir, path.basename(target));
      const archiveDirectory = await fs.promises.realpath(dataDirectory);
      if (path.extname(safeTarget).toLowerCase() !== extension ||
          inside(archiveDirectory, safeTarget)) {
        throw new Error("Choose a location outside ArchiveData and keep the original file extension.");
      }
      try {
        const existing = await fs.promises.lstat(safeTarget);
        if (!existing.isFile() || existing.isSymbolicLink() || existing.nlink > 1) {
          throw new Error("Choose a new export filename.");
        }
      } catch (error) {
        if (error.code !== "ENOENT") throw error;
      }
      await fs.promises.copyFile(item.path, safeTarget);
      return true;
    }
    if (action === "open" && item.mimeType !== "application/json") {
      const failure = await shell.openPath(item.path);
      if (failure) throw new Error("Windows could not open this file in its default application.");
      return true;
    }
    if (action === "print" && item.mimeType === "application/pdf") {
      return new Promise((resolve, reject) => {
        mainWindow.webContents.print({ printBackground: true, silent: false }, (ok, reason) => {
          if (ok || /cancel/i.test(reason || "")) resolve(ok);
          else reject(new Error("Printing could not be started. Export the PDF to use another PDF viewer."));
        });
      });
    }
    throw new Error("This action is unavailable for the selected file type.");
  });

  ipcMain.handle("archive:request", async (event, operation, payload) => {
    checkSender(event);
    const requestLimit = operation === "saveManualReport" || operation === "saveXenoReport" || operation === "dismissEvents"
      ? 4 * 1024 * 1024 : 64000;
    if (
      !OPERATIONS.has(operation) ||
      !payload ||
      typeof payload !== "object" ||
      Array.isArray(payload) ||
      JSON.stringify(payload).length > requestLimit
    ) {
      return backendFailure("invalid_request", "This archive action is unavailable.");
    }
    if (pendingRequests >= 12) {
      return backendFailure("archive_busy", "Wait for the current archive operation to finish.");
    }
    if (IMPORT_OPERATIONS.has(operation)) {
      const selection = importSelections.get(payload.filePath);
      if (!selection || selection.expires < Date.now() || selection.kind !== IMPORT_OPERATIONS.get(operation)) {
        return backendFailure("select_file", "Use the file picker to select the file for this import.");
      }
      importSelections.delete(payload.filePath);
    }
    if (operation === "settings" && Object.hasOwn(payload, "brandingEmblemPath") && payload.brandingEmblemPath !== null) {
      const selection = importSelections.get(payload.brandingEmblemPath);
      if (!selection || selection.expires < Date.now() || selection.kind !== "emblem") {
        return backendFailure("select_file", "Use the file picker to select a civilisation emblem.");
      }
      importSelections.delete(payload.brandingEmblemPath);
    }
    if (operation === "backupInspect" || operation === "backupRestore") {
      if (Object.hasOwn(payload, "filePath") || Object.hasOwn(payload, "targetPath")) {
        return backendFailure("select_file", "Use the backup picker to select this file.");
      }
      if (Object.hasOwn(payload, "selectionToken")) {
        const { selectionToken, ...request } = payload;
        const selection = backupSelections.get(selectionToken);
        if (request.backupId || !selection || selection.expires < Date.now()) {
          return backendFailure("select_file", "Select the backup file again.");
        }
        payload = { ...request, filePath: selection.file };
      }
    }
    const result = await queuedWorker(operation, payload, dataDirectory);
    if (operation === "backupRestore" && result.ok) {
      previewGrants.clear();
      importSelections.clear();
      backupSelections.clear();
    }
    if (ARTIFACT_DELETIONS.has(operation) && result.ok) {
      const { removedFileIds, ...manifest } = result.result;
      const deleted = new Set(removedFileIds);
      for (const [key, item] of previewGrants) {
        if (deleted.has(item.fileId)) previewGrants.delete(key);
      }
      return { ...result, result: manifest };
    }
    return result;
  });
}

function openWindow() {
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 905,
    minWidth: 820,
    minHeight: 660,
    backgroundColor: "#090e17",
    title: APPLICATION_NAME,
    autoHideMenuBar: true,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true
    }
  });
  mainWindow.removeMenu();
  mainWindow.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
  mainWindow.webContents.on("will-navigate", (event) => event.preventDefault());
  mainWindow.webContents.session.setPermissionRequestHandler((_contents, _permission, callback) => callback(false));
  mainWindow.webContents.session.setPermissionCheckHandler(() => false);
  mainWindow.webContents.session.webRequest.onBeforeRequest(
    { urls: ["http://*/*", "https://*/*", "ws://*/*", "wss://*/*"] },
    (_details, callback) => callback({ cancel: true })
  );
  mainWindow.once("ready-to-show", () => mainWindow?.show());
  mainWindow.on("closed", () => { mainWindow = undefined; });
  mainWindow.loadURL(UI_URL).catch(() => {
    dialog.showErrorBox(APPLICATION_NAME, "The dashboard files could not be opened.");
    app.quit();
  });
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on("second-instance", () => {
    if (mainWindow?.isMinimized()) mainWindow.restore();
    mainWindow?.focus();
  });
  app.whenReady().then(() => {
    if (!fs.existsSync(UI_ENTRY) || !fs.existsSync(WORKER)) {
      dialog.showErrorBox(APPLICATION_NAME, "The application files are incomplete. Re-extract the package.");
      app.quit();
      return;
    }
    try {
      registerInterface();
      registerIpc(archiveDirectory());
      openWindow();
    } catch (error) {
      dialog.showErrorBox(APPLICATION_NAME, error.message);
      app.quit();
    }
  });
  app.on("window-all-closed", () => app.quit());
}
