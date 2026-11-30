const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("archive", {
  openApiBilling: () => ipcRenderer.invoke("archive:open-api-billing"),
  pickDatabase: () => ipcRenderer.invoke("archive:pick-database"),
  pickFile: (options) => ipcRenderer.invoke("archive:pick-dossier-file", options),
  pickBackup: () => ipcRenderer.invoke("archive:pick-backup"),
  exportBackup: (id) => ipcRenderer.invoke("archive:export-backup", id),
  previewFile: (options) => ipcRenderer.invoke("archive:dossier-file", "preview", options),
  saveFile: (options) => ipcRenderer.invoke("archive:dossier-file", "export", options),
  openExternal: (options) => ipcRenderer.invoke("archive:dossier-file", "open", options),
  printPdf: (options) => ipcRenderer.invoke("archive:dossier-file", "print", options),
  request: async (operation, payload = {}) => {
    const response = await ipcRenderer.invoke("archive:request", operation, payload);
    if (response.ok) return response.result;
    throw new Error(response.error.message);
  }
});
