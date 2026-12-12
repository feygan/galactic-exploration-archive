import { showArtworkManagementDialog } from './artwork-management.js';

import { connectReportRename, reportRenameForm } from './report-rename.js';
import { openReportEditor } from './report-editor.js';

const escape = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);
const styles = ['Scientific survey plate', 'Orbital panorama', 'Terrain cutaway', 'Report reconstruction',
  'Biosphere study', 'Archaeological reconstruction', 'Construct study'];
const reports = { initial: 'Initial survey', resurvey: 'Resurvey', imported: 'Imported report', manual: 'Manually written' };
const printPageLimit = 40;

const icons = {
  arrow: '<path d="M19 12H5m5-5-5 5 5 5"/>',
  book: '<path d="M4 19V5a2 2 0 0 1 2-2h13v17H6a2 2 0 0 1 0-4h13M9 7h6m-6 4h6"/>',
  file: '<path d="M6 3h8l4 4v14H6zm8 0v5h4M9 12h6m-6 4h6"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="1.4"/><path d="m4 17 5-5 4 4 2-2 5 5"/>',
  spark: '<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5Z"/>',
  upload: '<path d="M12 16V4m-4 4 4-4 4 4M4 15v5h16v-5"/>',
  download: '<path d="M12 4v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  rename: '<path d="m4 16-.5 4.5L8 20 20 8l-4-4L4 16zm10-10 4 4"/>',
  trash: '<path d="M4 7h16m-14 0 1 13h10l1-13M9 7V4h6v3m-5 3v7m4-7v7"/>',
  external: '<path d="M13 4h7v7m0-7-9 9m6-1v8H4V7h8"/>',
  print: '<path d="M7 8V3h10v5M7 16H4V9h16v7h-3M7 13h10v8H7zm10-2h.01"/>',
  previous: '<path d="m14 5-7 7 7 7"/>',
  next: '<path d="m10 5 7 7-7 7"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  fit: '<path d="M9 4H4v5m11-5h5v5m0 6v5h-5m-6 0H4v-5"/>',
  full: '<path d="M4 9V4h5m6 0h5v5m-5 11h5v-5M4 15v5h5"/>',
  collapse: '<path d="M4 9h5V4m11 5h-5V4m5 11h-5v5M4 15h5v5"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
};

function icon(name, size = 16) {
  return '<svg viewBox="0 0 24 24" width="' + size + '" height="' + size +
    '" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

function command(action, label, symbol, category = '', extra = '') {
  return '<button type="button" class="dossier-button ' + category + '" data-dossier-action="' + action + '"' + extra + '>' +
    (symbol ? icon(symbol) : '') + '<span>' + label + '</span></button>';
}

function tool(action, label, symbol) {
  return '<button type="button" class="dossier-document-tool" data-dossier-action="' + action + '" aria-label="' + label +
    '" title="' + label + '">' + icon(symbol) + '</button>';
}

function isoDate(date, game = false) {
  if (!date) return '';
  const text = String(date);
  const parsed = new Date(text.length === 10 ? text + 'T00:00:00Z' : text);
  if (!Number.isFinite(parsed.getTime())) return text;
  return new Intl.DateTimeFormat('en-GB', game ? { dateStyle: 'medium', timeZone: 'UTC' } : { dateStyle: 'medium' }).format(parsed);
}

function labelReport(report) {
  return reports[report.kind] || 'Survey report';
}

function entryDelete(kind, id, title) {
  const label = escape('Delete ' + kind + ' “' + title + '”');
  return '<button type="button" class="dossier-entry-delete" data-dossier-action="delete-' + kind +
    '" data-dossier-entry="' + escape(id) + '" aria-label="' + label + '" title="' + label + '">' + icon('trash') + '</button>';
}

function mainFile(report) {
  return report?.files?.find(file => file.mimeType === 'application/pdf') || report?.files?.[0] || null;
}

function errorText(error) {
  return String(error?.message || 'The archive could not complete this action.')
    .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

function option(value, label, selected = '') {
  return '<option value="' + escape(value) + '"' + (value === selected ? ' selected' : '') + '>' + escape(label) + '</option>';
}

function trustedPreviewURL(value) {
  const url = new URL(value, window.location.href);
  if (url.protocol !== window.location.protocol || url.host !== window.location.host) {
    throw new Error('The document preview location is unavailable.');
  }
  return url.href;
}

let pdfRuntime;
function pdfLibrary() {
  if (!pdfRuntime) {
    pdfRuntime = import('../vendor/pdfjs/pdf.min.mjs').then(library => {
      library.GlobalWorkerOptions.workerSrc = new URL('../vendor/pdfjs/pdf.worker.min.mjs', import.meta.url).href;
      return library;
    }).catch(error => {
      pdfRuntime = undefined;
      throw error;
    });
  }
  return pdfRuntime;
}

function fileType(file) {
  if (!file) return '';
  if (file.mimeType === 'application/pdf') return 'PDF';
  if (file.mimeType?.startsWith('image/')) return 'Image';
  return file.name?.split('.').pop()?.toUpperCase() || 'File';
}

function overviewMarkup(record) {
  const description = [record.systemName, record.starName].filter(Boolean).map(escape).join(' <span aria-hidden="true">/</span> ');
  return '<section class="dossier-banner" aria-labelledby="dossier-world-title">' +
    '<div class="dossier-banner-content"><div class="dossier-breadcrumb">' + description + '</div>' +
    '<h2 id="dossier-world-title">' + escape(record.bodyName) + '</h2>' +
    (record.gameDate ? '<p>Campaign date <strong>' + escape(isoDate(record.gameDate, true)) + '</strong></p>' : '') +
    '</div><span class="dossier-banner-art" aria-hidden="true"></span></section>';
}

function statusMarkup(record) {
  if (record.needsSync) return '<aside class="dossier-alert"><strong>Sync required</strong><p>Sync the Aurora save to enable report generation with current survey data.</p></aside>';
  if (record.stale) {
    const reasons = (record.staleReasons || []).map(reason =>
      '<li>' + escape(typeof reason === 'string' ? reason : reason?.message || reason?.label || reason?.field) + '</li>').join('');
    return '<aside class="dossier-alert"><strong>Survey data has changed</strong>' +
      (reasons ? '<ul>' + reasons + '</ul>' : '<p>Generate a new survey to capture the latest visible evidence.</p>') + '</aside>';
  }
  return '';
}

function tabMarkup(active) {
  return '<div class="dossier-tabs" role="tablist" aria-label="Dossier sections">' +
    ['reports', 'artwork'].map((tab, index) =>
      '<button type="button" id="dossier-tab-' + tab + '" role="tab" data-dossier-tab="' + tab + '" aria-selected="' + (tab === active) +
      '" aria-controls="dossier-panel-' + tab + '" tabindex="' + (tab === active ? 0 : -1) + '">' +
      icon(index ? 'image' : 'book') + (index ? 'Artwork' : 'Survey reports') + '</button>').join('') + '</div>';
}

function reportList(record, activeId) {
  return '<aside class="dossier-history" aria-labelledby="dossier-history-title">' +
    '<header><h3 id="dossier-history-title">Report history</h3></header>' +
    '<div class="dossier-history-items">' +
    record.reports.map(report =>
      '<div class="dossier-entry">' +
      '<button type="button" class="dossier-history-item" data-dossier-report="' + escape(report.id) + '" aria-pressed="' + (activeId === report.id) + '">' +
        '<span class="dossier-history-text"><strong>' + escape(report.title || labelReport(report)) + '</strong>' +
        '<small>' + escape([labelReport(report), isoDate(report.gameDate, true) || isoDate(report.createdAt)].filter(Boolean).join(' · ')) + '</small>' +
        (report.baselineSource ? '<small class="dossier-source">Survey outcome source</small>' :
          report.baselineRetired ? '<small>Previous survey outcome</small>' : '') +
        (report.id === record.latestReportId ? '<span class="dossier-history-state">Latest report</span>' : '') +
        '</span></button>' + entryDelete('report', report.id, report.title || labelReport(report)) + '</div>').join('') +
    '</div></aside>';
}

function outcomeMarkup(record) {
  if (!record.baselineAvailable || !record.baselineReportId) return '';
  const source = record.reports.find(report => report.id === record.baselineReportId);
  const label = source?.title || (source && labelReport(source));
  return '<section class="dossier-outcome" aria-label="Current survey outcome"><div>' +
    '<h3>Survey outcome' + (label ? ' · ' + escape(label) : '') + '</h3>' +
    '<p class="dossier-muted">Resurveys keep this biosphere assessment. Delete the outcome to start a fresh initial survey and keep your reports.</p>' +
    '</div>' + command('delete-outcome', 'Delete survey outcome', 'trash', 'dossier-delete') + '</section>';
}

function documentMarkup(report, activeFile) {
  const fileOptions = (report.files || []).map(file => option(file.id, fileType(file) + ' · ' + file.name, activeFile?.id)).join('');
  const actionFile = activeFile ? 'Export ' + fileType(activeFile) : 'Export file';
  const metadata = [report.reportIdentifier, report.classification, isoDate(report.createdAt) || labelReport(report),
    report.reportThemeLabel, report.reportStyleLabel]
    .filter(Boolean).join(' · ');
  return '<section class="dossier-document" aria-label="Report viewer">' +
    '<header class="dossier-document-header"><div class="dossier-report-title"><div class="dossier-document-heading">' + icon('file', 19) +
      '<div><h3>' + escape(report.title || labelReport(report)) + '</h3><p>' + escape(metadata) + '</p></div></div>' +
      command('delete-report', 'Delete report', 'trash', 'dossier-delete') + '</div>' +
      '<div class="dossier-document-actions">' +
        ((report.files || []).length > 1 ? '<select data-dossier-file aria-label="Report format">' + fileOptions + '</select>' : '') +
        command('export', actionFile, 'download', '', activeFile ? '' : ' disabled') +
        command('external', 'Open externally', 'external', '', activeFile ? '' : ' disabled') +
        command('edit-report', 'Edit report', 'rename') +
        command('file-report', 'File in Government Records', 'file') +
        command('rename-report', 'Rename report', 'rename', 'dossier-quiet') +
      '</div></header>' +
    '<div class="dossier-document-controls" data-dossier-pdf-controls hidden>' +
      '<div class="dossier-document-navigation">' + tool('previous-page', 'Previous page', 'previous') +
      '<label><span class="dossier-screen-reader">Page number</span><input type="number" min="1" step="1" value="1" data-dossier-page></label>' +
      '<span data-dossier-page-total>of 1</span>' + tool('next-page', 'Next page', 'next') + '</div>' +
      '<div class="dossier-document-scale">' + tool('zoom-out', 'Zoom out', 'minus') + '<span data-dossier-zoom>Fit width</span>' +
      tool('zoom-in', 'Zoom in', 'plus') + tool('zoom-fit', 'Fit width', 'fit') + '</div>' +
      '<div class="dossier-document-view-actions">' + tool('print', 'Print report', 'print') + tool('fullscreen', 'Full screen', 'full') + '</div>' +
    '</div>' +
    '<div class="dossier-document-viewport" data-dossier-document-viewport tabindex="0" aria-label="Document page display">' +
      '<p class="dossier-preview-message" data-dossier-preview-status role="status">Loading report…</p><canvas data-dossier-canvas hidden></canvas></div>' +
  '</section>';
}

function formatSetting(value) {
  if (typeof value === 'string' || typeof value === 'boolean' || Number.isFinite(value)) return String(value);
  return '';
}


function terraformingArtworkLabel(item) {
  if (item.sourceKind !== 'terraforming') return '';
  const settings = item.settings ?? {};
  const scenario = settings.terraformingScenario;
  const date = isoDate(settings.terraformingGameDate, true) || isoDate(item.createdAt);
  return ['Terraforming artwork', date,
    Number.isFinite(scenario?.targetCost) ? 'Target CC ' + scenario.targetCost : '',
    Number.isFinite(scenario?.targetHydro) ? scenario.targetHydro + '% water' : '',
    Number.isFinite(scenario?.targetTemperatureC) ? scenario.targetTemperatureC + ' °C target' : '',
    settings.terraformingOrbit?.label].filter(Boolean).join(' · ');
}

function artworkList(record, activeId) {
  if (!record.artwork.length) return '<p class="dossier-muted">No artwork is linked to this body.</p>';
  return '<div class="dossier-artwork-list">' + record.artwork.map(item =>
    '<div class="dossier-entry">' +
    '<button type="button" data-dossier-artwork="' + escape(item.id) + '" aria-pressed="' + (item.id === activeId) + '">' +
      '<span><strong>' + escape(item.title ?? item.name) + '</strong><small>' +
      escape(terraformingArtworkLabel(item) || item.model || isoDate(item.createdAt) || 'Artwork') + '</small></span></button>' +
      entryDelete('artwork', item.id, item.title ?? item.name) + '</div>').join('') + '</div>';
}

function artworkMarkup(record, item, draft, sourceReportId) {
  const provider = record.providers?.openai;
  const available = provider?.available === true && Boolean(provider.imageModel);
  const terraforming = item?.sourceKind === 'terraforming';
  const scenario = terraforming ? item.settings?.terraformingScenario : null;
  const gameDate = terraforming ? isoDate(item.settings?.terraformingGameDate, true) : '';
  const provenance = terraforming ? [
    ['Source', 'Terraforming artwork'], ['Archived in-game date', gameDate],
    ['Target colony cost', Number.isFinite(scenario?.targetCost) ? String(scenario.targetCost) : ''],
    ['Target water coverage', Number.isFinite(scenario?.targetHydro) ? scenario.targetHydro + '%' : ''],
    ['Ideal final temperature', Number.isFinite(scenario?.targetTemperatureC) ? scenario.targetTemperatureC + ' °C' : ''],
    ['Planned ground facilities', Number.isInteger(scenario?.plannedGroundFacilities) ? String(scenario.plannedGroundFacilities) : ''],
    ['Orbital planning basis', item.settings?.terraformingOrbit?.label],
    ['Orbital reference point', item.settings?.terraformingOrbit?.selectedPosition],
  ].filter(([, value]) => value).map(([label, value]) =>
    '<div><dt>' + label + '</dt><dd>' + escape(value) + '</dd></div>').join('') : '';
  const settings = item?.settings && typeof item.settings === 'object' ? Object.entries(item.settings)
    .filter(([key, value]) => ['size', 'quality', 'style'].includes(key) && formatSetting(value))
    .map(([key, value]) => '<div><dt>' + escape(key[0].toUpperCase() + key.slice(1)) + '</dt><dd>' + escape(formatSetting(value)) + '</dd></div>') : [];
  const gallery = '<div class="dossier-artwork-gallery">' +
    '<section class="dossier-artwork-preview" aria-label="Selected artwork">' +
      (item ? '<div class="dossier-artwork-stage" data-dossier-artwork-stage><p role="status">Loading artwork…</p></div>' :
        '<div class="dossier-empty">' + icon('image', 30) + '<h3>No artwork linked</h3><p>Import an image or prepare a survey illustration prompt.</p></div>') +
      (item ? '<div class="dossier-artwork-meta"><h3>' + escape(item.title ?? item.name) + '</h3><dl>' + provenance +
        '<div><dt>Method</dt><dd>' + escape(item.model || 'Imported image') + '</dd></div>' +
        (item.createdAt ? '<div><dt>Created</dt><dd>' + escape(isoDate(item.createdAt)) + '</dd></div>' : '') + settings.join('') +
        '</dl>' +
        (item.prompt ? '<details><summary>Generation prompt</summary><p>' + escape(item.prompt) + '</p></details>' : '') +
        '<div class="dossier-artwork-actions">' + command('export-artwork', 'Export image', 'download') +
          command('external-artwork', 'Open externally', 'external') +
          command('rename-artwork', 'Rename artwork', 'rename') +
          command('delete-artwork', 'Delete artwork', 'trash', 'dossier-delete') +
          (item.prompt && !terraforming ? command('reuse-prompt', 'Reuse prompt', 'spark') : '') + '</div></div>' : '') +
    '</section>' +
    '<aside class="dossier-artwork-side"><header><h3>Linked artwork</h3>' + command('import-artwork', 'Import', 'upload') + '</header>' +
    artworkList(record, item?.id) + '</aside></div>';
  return gallery +
    '<details class="dossier-artwork-studio" data-dossier-artwork-studio' + (draft.open ? ' open' : '') + '>' +
    '<summary>' + icon('spark') + '<span>Prepare artwork</span></summary>' +
    '<form class="dossier-artwork-form" data-dossier-artwork-form>' +
      '<div class="dossier-artwork-fields">' +
        '<label><span>Visual style</span><select name="style" data-dossier-style>' + styles.map(style => option(style, style, draft.style)).join('') + '</select></label>' +
        '<label><span>Image size</span><select name="size">' +
          option('1536x1024', 'Landscape · 1536 × 1024', draft.size) + option('1024x1024', 'Square · 1024 × 1024', draft.size) +
          option('1024x1536', 'Portrait · 1024 × 1536', draft.size) + option('auto', 'Automatic', draft.size) + '</select></label>' +
        '<label><span>Quality</span><select name="quality">' +
          ['low', 'medium', 'high'].map(value => option(value, value[0].toUpperCase() + value.slice(1), draft.quality)).join('') +
          option('auto', 'Automatic', draft.quality) + '</select></label>' +
      '</div>' +
      (record.reports.length ? '<label><span>Illustration source</span><select name="sourceReportId">' +
        option('', 'Current Aurora snapshot', sourceReportId) + record.reports.map(report =>
          option(report.id, report.title, sourceReportId)).join('') + '</select></label>' : '') +
      '<label><span>Image prompt</span><textarea name="prompt" rows="7" maxlength="4000" data-dossier-prompt required placeholder="Load a prompt from this body’s visible Aurora data.">' +
        escape(draft.prompt) + '</textarea></label>' +
      '<div class="dossier-artwork-actions">' + command('load-prompt', draft.prompt ? 'Reset to prepared prompt' : 'Load prepared prompt', '') +
        (available && (!record.needsSync || sourceReportId) ? '<button class="dossier-button dossier-primary" type="submit">' + icon('spark') +
          '<span>Generate image</span></button>' : '') + '</div>' +
      '<p class="dossier-muted">' + (available ?
        'Generation uses ' + escape(provider.imageModel) + '. Each image is kept as a new entry.' :
        'Enable hosted artwork in Settings to generate an image here. Prompt preparation and image imports work offline.') + '</p>' +
    '</form></details>';
}

function generationMarkup(record, previous = {}) {
  const existing = Boolean(record.reports.length);
  const baseline = record.baselineAvailable === true;
  const openai = record.providers?.openai;
  const available = openai?.available === true && Boolean(openai.textModel);
  const provider = available && previous.provider === 'openai' ? 'openai' : 'local';
  const mode = baseline ? 'resurvey' : 'initial';
  const modeOptions = option(mode, baseline ? 'Resurvey' : 'Initial survey', mode);
  const artworkId = previous.artworkId || '';
  const artworkOptions = option('', 'No artwork', artworkId) +
    record.artwork.map(item => option(item.id,
      [item.title ?? item.name, terraformingArtworkLabel(item)].filter(Boolean).join(' · '), artworkId)).join('');
  const presetField = (name, label, choices, fallback) => {
    if (!choices?.length) return '';
    const selected = choices.some(item => item.id === previous[name]) ? previous[name] : fallback;
    return '<label><span>' + label + '</span><select name="' + name + '">' +
      choices.map(item => option(item.id, item.label, selected)).join('') + '</select></label>';
  };
  return '<form data-dossier-generate-form class="dossier-dialog-form">' +
    '<p>' + (existing ? 'The generated report will become current. Earlier reports will remain available in Report history.' :
      'Generate a report from the visible survey evidence stored for ' + escape(record.bodyName) + '.') + '</p>' +
    '<label><span>Report type</span><select name="mode">' + modeOptions + '</select></label>' +
    '<p class="dossier-muted">' + (baseline
      ? 'The resurvey keeps the original biosphere assessment. Sync first to include new excavation or activation evidence.'
      : 'This survey establishes the biosphere assessment for future reports. Any native organisms described are Archive lore.') + '</p>' +
    presetField('reportTheme', 'Report theme', record.reportThemes, record.defaultReportTheme) +
    presetField('reportStyle', 'Report style', record.reportStyles, record.defaultReportStyle) +
    '<label><span>Writing method</span><select name="provider">' + option('local', 'Offline template', provider) +
      (available ? option('openai', 'OpenAI · ' + openai.textModel, provider) : '') +
    '</select></label>' +
    '<label><span>Cover artwork</span><select name="artworkId">' + artworkOptions + '</select></label>' +
    '<label><span>Classification</span><input name="classification" type="text" maxlength="80" placeholder="Unclassified" value="' +
      escape(previous.classification ?? record.reportClassification) + '"></label>' +
    '<p class="dossier-muted" data-dossier-provider-note' + (provider === 'openai' ? '' : ' hidden') +
    '>OpenAI receives visible survey evidence and relevant Archive lore to write the narrative.</p>' +
    '<footer class="dossier-dialog-actions">' + command('cancel-dialog', 'Cancel', '', '') +
      '<button type="submit" class="dossier-button dossier-primary">' + icon('spark') +
      '<span>' + (existing ? 'Generate and set current' : 'Generate report') + '</span></button></footer></form>';
}

export function createDossierView({
  request, previewFile, pickFile, saveFile, openExternal, printPdf, onClose,
}) {
  let root = null;
  let scope = null;
  let record = null;
  let tab = 'reports';
  let selectedReportId = null;
  let selectedFileId = null;
  let selectedArtworkId = null;
  let draft = { style: styles[0], prompt: '', size: '1536x1024', quality: 'medium', open: false };
  let reportDraft;
  let operation = '';
  let feedback = '';
  let feedbackType = 'info';
  let scopeVersion = 0;
  let previewVersion = 0;
  let renderVersion = 0;
  let promptVersion = 0;
  let pdfLoading = null;
  let pdf = null;
  let pageTask = null;
  let observer = null;
  let pageNumber = 1;
  let zoom = null;
  let currentScale = 1;
  let expanded = false;

  const find = selector => root?.querySelector(selector);
  const activeReport = () => record?.reports.find(report => report.id === selectedReportId);
  const illustrationSource = () => draft.sourceReportId ?? activeReport()?.id ?? '';
  const activeFile = () => activeReport()?.files?.find(file => file.id === selectedFileId);
  const activeArtwork = () => record?.artwork.find(item => item.id === selectedArtworkId);

  function closeDialog() {
    const dialog = find('[data-dossier-dialog]');
    if (dialog?.open) dialog.close();
  }

  function message(text, type = 'info') {
    feedback = text;
    feedbackType = type;
    const notice = find('[data-dossier-feedback]');
    if (notice) {
      notice.textContent = text;
      notice.hidden = !text;
      notice.classList.toggle('is-error', type === 'error');
    }
  }

  function previewStatus(text = '', error = false) {
    const status = find('[data-dossier-preview-status]');
    if (!status) return;
    status.hidden = !text;
    status.textContent = text;
    status.classList.toggle('is-error', error);
  }

  function clearPreview() {
    previewVersion++;
    renderVersion++;
    if (pageTask) pageTask.cancel();
    pageTask = null;
    observer?.disconnect();
    observer = null;
    if (pdfLoading) {
      Promise.resolve(pdfLoading.destroy()).catch(() => {});
      pdfLoading = null;
    }
    pdf = null;
  }

  function adopt(data, selectCurrent = false, selectNewestImage = false) {
    record = { reports: [], artwork: [], ...data };
    if (draft.sourceReportId && !record.reports.some(report => report.id === draft.sourceReportId)) {
      delete draft.sourceReportId;
      if (draft.prompt === draft.preparedPrompt) draft.prompt = '';
    }
    if (selectCurrent || !record.reports.some(report => report.id === selectedReportId)) {
      selectedReportId = record.savedReportId || record.latestReportId || record.reports[0]?.id || null;
      selectedFileId = mainFile(activeReport())?.id || null;
    }
    if (!activeFile()) selectedFileId = mainFile(activeReport())?.id || null;
    if (selectNewestImage || !record.artwork.some(item => item.id === selectedArtworkId)) {
      const newest = record.artwork.reduce((best, item) => !best ||
        String(item.createdAt || '') >= String(best.createdAt || '') ? item : best, null);
      selectedArtworkId = newest?.id || null;
    }
  }

  function draw() {
    if (!root) return;
    clearPreview();
    if (!record) {
      root.innerHTML = '<div class="dossier-page"><header class="dossier-shell-top">' +
        command('back', scope.backLabel, 'arrow', 'dossier-quiet') + '</header>' +
        '<div class="dossier-empty dossier-load"><p role="status">' +
        (feedback ? escape(feedback) : 'Loading the planetary dossier…') + '</p>' +
        (feedback ? command('retry', 'Try again', '') : '') + '</div></div>';
      return;
    }
    const unavailable = record.canGenerate !== true || record.needsSync ? ' disabled' : '';
    const generateLabel = record.stale && record.baselineAvailable ? 'Generate resurvey' :
      record.baselineAvailable ? 'Generate report' : 'Generate initial survey';
    const report = activeReport();
    const reportPanel = '<div class="dossier-report-toolbar">' +
      '<p class="dossier-muted">' + (record.reports.length ? record.reports.length.toLocaleString('en-GB') +
        (record.reports.length === 1 ? ' report' : ' reports') : 'No survey reports yet') + '</p>' +
      '<div>' + command('write-report', 'Write report', 'rename') +
        command('import-manual-report', 'Import report', 'upload') +
        command('import-report', 'Link archived survey', 'upload', 'dossier-quiet') +
        command('generate-report', generateLabel, 'spark', 'dossier-primary', unavailable) + '</div></div>' +
      outcomeMarkup(record) +
      (report ? '<div class="dossier-report-grid">' + documentMarkup(report, activeFile()) + reportList(record, selectedReportId) + '</div>' :
        '<section class="dossier-empty"><span>' + icon('book', 29) + '</span><h3>No survey report linked</h3>' +
        '<p>' + (unavailable ? 'Write or import a report here. Sync to generate one when survey evidence is available.' :
          'Write a report, import one from a file, or generate one from visible Aurora data.') + '</p></section>');
    root.innerHTML = '<div class="dossier-page">' +
      '<header class="dossier-shell-top">' + command('back', scope.backLabel, 'arrow', 'dossier-quiet') + '</header>' +
      overviewMarkup(record) + statusMarkup(record) +
      '<p class="dossier-feedback' + (feedbackType === 'error' ? ' is-error' : '') + '" data-dossier-feedback role="status"' +
        (feedback ? '' : ' hidden') + '>' + escape(feedback) + '</p>' +
      tabMarkup(tab) +
      '<div id="dossier-panel-' + tab + '" role="tabpanel" aria-labelledby="dossier-tab-' + tab + '">' +
        (tab === 'reports' ? reportPanel : artworkMarkup(record, activeArtwork(), draft, illustrationSource())) + '</div>' +
      '<dialog class="dossier-dialog" data-dossier-dialog aria-labelledby="dossier-dialog-title"></dialog></div>';
    if (tab === 'reports' && report) void loadReportPreview();
    if (tab === 'artwork' && activeArtwork()) void loadImagePreview();
  }


  function selectTab(next) {
    if (!record || tab === next) return;
    tab = next;
    if (tab === 'artwork' && draft.prompt && draft.prompt === draft.preparedPrompt &&
        draft.preparedSource !== illustrationSource()) {
      draft.prompt = '';
    }
    draw();
    if (tab === 'artwork' && draft.open && !draft.prompt) void loadPrompt();
    find('#dossier-tab-' + next)?.focus();
  }

  function scopesMatch(candidate) {
    return root && scopeVersion === candidate;
  }

  function artifactPayload(file) {
    return { bodyId: scope.bodyId, fileId: file.id };
  }

  async function loadImagePreview() {
    const item = activeArtwork();
    const stage = find('[data-dossier-artwork-stage]');
    if (!item || !stage) return;
    const attempt = ++previewVersion;
    try {
      const result = await previewFile(artifactPayload(item));
      if (attempt !== previewVersion || !stage.isConnected) return;
      const img = new Image();
      img.alt = item.title ?? item.name ?? 'Artwork linked to ' + record.bodyName;
      img.decoding = 'async';
      img.addEventListener('error', () => {
        if (attempt === previewVersion) stage.innerHTML = '<p>Artwork preview unavailable. Open the image externally.</p>';
      }, { once: true });
      img.src = trustedPreviewURL(result.url);
      stage.replaceChildren(img);
    } catch (error) {
      if (attempt === previewVersion && stage.isConnected) stage.textContent = errorText(error);
    }
  }

  function showPdfControls() {
    if (!pdf) return;
    const tools = find('[data-dossier-pdf-controls]');
    tools.hidden = false;
    const page = find('[data-dossier-page]');
    page.max = pdf.numPages;
    page.value = pageNumber;
    find('[data-dossier-page-total]').textContent = 'of ' + pdf.numPages;
    find('[data-dossier-action="previous-page"]').disabled = pageNumber <= 1;
    find('[data-dossier-action="next-page"]').disabled = pageNumber >= pdf.numPages;
    find('[data-dossier-zoom]').textContent = zoom === null ? 'Fit width' : Math.round(zoom * 100) + '%';
    find('[data-dossier-action="print"]').disabled = typeof printPdf !== 'function';
    const fullscreen = find('[data-dossier-action="fullscreen"]');
    fullscreen.setAttribute('aria-label', expanded ? 'Exit full screen' : 'Full screen');
    fullscreen.title = expanded ? 'Exit full screen' : 'Full screen';
    fullscreen.innerHTML = icon(expanded ? 'collapse' : 'full');
  }

  async function loadReportPreview() {
    clearPreview();
    const candidate = activeFile();
    const viewport = find('[data-dossier-document-viewport]');
    if (!viewport) return;
    if (!candidate) {
      previewStatus('This report has no attached file.');
      return;
    }
    if (candidate.mimeType !== 'application/pdf') {
      previewStatus('In-app viewing is available for PDF. Open this ' + fileType(candidate) + ' file externally.');
      return;
    }
    const attempt = ++previewVersion;
    pageNumber = 1;
    zoom = null;
    expanded = false;
    try {
      const [artifact, library] = await Promise.all([previewFile(artifactPayload(candidate)), pdfLibrary()]);
      if (attempt !== previewVersion) return;
      pdfLoading = library.getDocument({
        url: trustedPreviewURL(artifact.url),
        isEvalSupported: false,
        useWorkerFetch: false,
        useWasm: false,
        enableXfa: false,
        standardFontDataUrl: new URL('../vendor/pdfjs/standard_fonts/', import.meta.url).href,
        cMapUrl: new URL('../vendor/pdfjs/cmaps/', import.meta.url).href,
        cMapPacked: true,
      });
      const document = await pdfLoading.promise;
      if (attempt !== previewVersion || !viewport.isConnected) return;
      pdf = document;
      showPdfControls();
      await renderPdfPage();
      if (attempt === previewVersion) {
        let width = viewport.clientWidth;
        observer = new ResizeObserver(() => {
          if (pdf && zoom === null && viewport.clientWidth !== width) {
            width = viewport.clientWidth;
            void renderPdfPage();
          }
        });
        observer.observe(viewport);
      }
    } catch (error) {
      if (attempt === previewVersion) {
        previewStatus('The PDF could not be previewed. You can open it externally or export a copy.', true);
        message(errorText(error), 'error');
      }
    }
  }

  async function drawPdfPage(page, canvas, scale, rasterRatio = 1, documentIntent = 'display') {
    const viewport = page.getViewport({ scale });
    const maxPixels = 10_000_000;
    const ratio = Math.min(rasterRatio, 8192 / Math.max(viewport.width, viewport.height),
      Math.sqrt(maxPixels / (viewport.width * viewport.height)));
    canvas.width = Math.max(1, Math.round(viewport.width * ratio));
    canvas.height = Math.max(1, Math.round(viewport.height * ratio));
    if (documentIntent === 'display') {
      canvas.style.width = Math.round(viewport.width) + 'px';
      canvas.style.height = Math.round(viewport.height) + 'px';
    }
    const transform = [ratio, 0, 0, ratio, 0, 0];
    const task = page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport, transform,
      annotationMode: 0, intent: documentIntent });
    if (documentIntent === 'display') pageTask = task;
    await task.promise;
  }

  async function renderPdfPage() {
    if (!pdf) return;
    const attempt = ++renderVersion;
    const wantedPage = pageNumber;
    const viewport = find('[data-dossier-document-viewport]');
    const canvas = find('[data-dossier-canvas]');
    if (!viewport || !canvas) return;
    try {
      if (pageTask) {
        pageTask.cancel();
        await pageTask.promise.catch(() => {});
      }
      const page = await pdf.getPage(wantedPage);
      if (attempt !== renderVersion || !canvas.isConnected) return;
      const baseWidth = page.getViewport({ scale: 1 }).width;
      const fitWidth = Math.min(2, Math.max(128, viewport.clientWidth - 36) / baseWidth);
      currentScale = zoom ?? fitWidth;
      await drawPdfPage(page, canvas, currentScale, Math.min(2, window.devicePixelRatio || 1));
      if (attempt === renderVersion) {
        pageTask = null;
        canvas.hidden = false;
        canvas.setAttribute('aria-label', 'Rendered page ' + wantedPage + ' of ' + pdf.numPages);
        previewStatus();
      }
    } catch (error) {
      if (attempt === renderVersion && error?.name !== 'RenderingCancelledException') {
        previewStatus('This page could not be displayed. Open the PDF externally to view it.', true);
      }
    }
  }

  function setPage(value) {
    if (!pdf || !Number.isFinite(value)) return;
    const next = Math.min(Math.max(1, Math.round(value)), pdf.numPages);
    if (next !== pageNumber) {
      pageNumber = next;
      find('[data-dossier-document-viewport]').scrollTo(0, 0);
      void renderPdfPage();
    }
    showPdfControls();
  }

  function setZoom(multiplier) {
    if (!pdf) return;
    zoom = multiplier === null ? null : Math.min(3.5, Math.max(0.4, (zoom ?? currentScale) * multiplier));
    showPdfControls();
    void renderPdfPage();
  }

  function setExpanded(value) {
    const viewer = find('.dossier-document');
    if (!viewer || !pdf) return;
    expanded = value;
    viewer.classList.toggle('is-expanded', expanded);
    showPdfControls();
    if (!expanded) find('[data-dossier-action="fullscreen"]')?.focus();
    else find('[data-dossier-document-viewport]')?.focus();
  }

  async function runAction(status, callback, success = '') {
    if (!root || operation) return;
    const candidate = scopeVersion;
    operation = status;
    root.setAttribute('aria-busy', 'true');
    message(status);
    try {
      const result = await callback();
      if (!scopesMatch(candidate)) return;
      message(result === false ? '' : success);
    } catch (error) {
      if (scopesMatch(candidate)) message(errorText(error), 'error');
    } finally {
      if (scopesMatch(candidate)) {
        operation = '';
        root.removeAttribute('aria-busy');
      }
    }
  }

  async function printReport() {
    const file = activeFile();
    const documentPdf = pdf;
    if (!documentPdf || file?.mimeType !== 'application/pdf' || typeof printPdf !== 'function') return;
    if (documentPdf.numPages > printPageLimit) {
      message('This PDF exceeds the in-app print limit. Use Open externally to print it in your PDF app.', 'error');
      return;
    }
    await runAction('Preparing report for printing…', async () => {
      const sheet = document.createElement('div');
      sheet.className = 'dossier-print-pages';
      const payload = artifactPayload(file);
      try {
        for (let number = 1; number <= documentPdf.numPages; number++) {
          const section = document.createElement('section');
          section.className = 'dossier-print-page';
          const canvas = document.createElement('canvas');
          const page = await documentPdf.getPage(number);
          await drawPdfPage(page, canvas, 1, 2, 'print');
          section.append(canvas);
          sheet.append(section);
        }
        document.body.append(sheet);
        document.body.classList.add('dossier-printing');
        await new Promise(resolve => requestAnimationFrame(resolve));
        return await printPdf(payload);
      } finally {
        sheet.remove();
        document.body.classList.remove('dossier-printing');
      }
    });
  }

  async function fileAction(method, file) {
    if (!file || typeof method !== 'function') return;
    const exporting = method === saveFile;
    await runAction(exporting ? 'Selecting export location…' : 'Opening archived file…',
      () => method(artifactPayload(file)), exporting ? 'File exported.' : '');
  }

  function showDialog(title, contents) {
    const dialog = find('[data-dossier-dialog]');
    if (!dialog || dialog.open) return;
    dialog.innerHTML = '<header><h3 id="dossier-dialog-title">' + escape(title) + '</h3>' +
      tool('cancel-dialog', 'Close dialog', 'close') + '</header>' + contents;
    dialog.showModal();
  }

  function confirmReportImport(filePath) {
    const name = String(filePath).split(/[\\/]/).pop();
    showDialog('Link archived survey', '<form data-dossier-import-form class="dossier-dialog-form">' +
      '<p>Link <strong>' + escape(name) + '</strong> to <strong>' + escape(record.bodyName) + '</strong>?</p>' +
      '<p class="dossier-muted">The archive keeps a copy and checks for a matching, verified survey baseline.</p>' +
      '<footer class="dossier-dialog-actions">' + command('cancel-dialog', 'Cancel', '', '') +
      '<button type="submit" class="dossier-button dossier-primary">' + icon('upload') + '<span>Link report</span></button></footer></form>');
    const form = find('[data-dossier-import-form]');
    if (form) form.addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      closeDialog();
      void mutate('importDossier', { filePath, confirmLink: true }, 'Linking existing report…', 'Report linked.');
    }, { once: true });
  }

  function startReportEditor(editing) {
    const dialog = find('[data-dossier-dialog]');
    const reportId = editing ? activeReport()?.id : null;
    if (!dialog || dialog.open || (editing && !reportId)) return;
    const candidate = scopeVersion;
    const target = { reportKind: 'survey', bodyId: scope.bodyId };
    openReportEditor(dialog, {
      headingId: 'dossier-dialog-title',
      editing,
      errorText,
      load: () => request('reportEditor', reportId ? { ...target, reportId } : target),
      async save(fields) {
        if (!scopesMatch(candidate) || operation) return;
        operation = 'Saving report.';
        root.setAttribute('aria-busy', 'true');
        try {
          const payload = { ...target, ...fields, ...(reportId ? { sourceReportId: reportId } : {}) };
          const data = await request('saveManualReport', payload);
          if (!scopesMatch(candidate)) return;
          adopt(data, true);
          closeDialog();
          message('Report saved.');
          draw();
          find('[data-dossier-report][aria-pressed="true"]')?.focus();
        } finally {
          if (scopesMatch(candidate)) {
            root.removeAttribute('aria-busy');
            operation = '';
          }
        }
      },
    });
  }

  function startReportRename() {
    const dialog = find('[data-dossier-dialog]');
    const report = activeReport();
    if (!dialog || dialog.open || !report) return;
    const candidate = scopeVersion;
    showDialog('Rename report', reportRenameForm(command('cancel-dialog', 'Cancel', '')));
    connectReportRename(dialog, {
      title: report.title || labelReport(report),
      run: runAction,
      errorText,
      async save(title) {
        const data = await request('renameDossier', { bodyId: scope.bodyId, reportId: report.id, title });
        if (!scopesMatch(candidate)) return;
        adopt(data);
        closeDialog();
        draw();
        find('[data-dossier-action="rename-report"]')?.focus();
      },
    });
  }

  function confirmReportDelete(id = selectedReportId) {
    const report = record.reports.find(entry => entry.id === id);
    if (!report || find('[data-dossier-dialog]')?.open) return;
    const candidate = scopeVersion;
    const created = Date.parse(report.createdAt);
    const details = [record.bodyName, labelReport(report), report.reportIdentifier, isoDate(report.gameDate, true),
      Number.isFinite(created) ? 'Saved ' + new Date(created).toLocaleString('en-GB') : '']
      .filter(Boolean).join(' · ');
    const source = report.baselineSource || report.id === record.baselineReportId;
    showDialog(source ? 'Delete report and survey outcome?' : 'Delete this report?', '<form data-dossier-delete-form class="dossier-dialog-form">' +
      '<p><strong>' + escape(report.title || labelReport(report)) + '</strong>' +
      (details ? '<br>' + escape(details) : '') + '</p>' +
      '<p>Permanently delete this report and its files? Other reports and gallery artwork stay saved, including any copies filed in Government Records.</p>' +
      (source ? '<p class="dossier-alert">This report sets the current biosphere assessment. Deleting it also clears the survey outcome. ' +
        'You can then generate a fresh initial survey.</p>' : '') +
      '<footer class="dossier-dialog-actions">' + command('cancel-dialog', 'Cancel', '', '', ' autofocus') +
      '<button type="submit" class="dossier-button dossier-delete">' + icon('trash') +
      '<span>' + (source ? 'Delete report and outcome' : 'Delete report') + '</span></button></footer></form>');
    find('[data-dossier-delete-form]')?.addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      if (!find('[data-dossier-dialog]')?.open || operation || !scopesMatch(candidate) || !record.reports.includes(report)) return;
      closeDialog();
      void mutate('deleteDossier', { reportId: report.id, confirmDeletion: true }, 'Deleting report.',
        source ? 'Report and survey outcome deleted. You can generate a fresh initial survey.' : 'Report deleted.');
    });
  }

  function confirmOutcomeDelete() {
    const reportId = record.baselineReportId;
    if (!record.baselineAvailable || !reportId || find('[data-dossier-dialog]')?.open) return;
    const candidate = scopeVersion;
    showDialog('Delete survey outcome?', '<form data-dossier-outcome-form class="dossier-dialog-form">' +
      '<p>Clear the current biosphere assessment for <strong>' + escape(record.bodyName) + '</strong>? This also removes any entry for this world from the field guide.</p>' +
      '<p>All reports and artwork stay in the Archive. A fresh initial survey will establish a new assessment for future comparisons.</p>' +
      '<footer class="dossier-dialog-actions">' + command('cancel-dialog', 'Cancel', '', '', ' autofocus') +
      '<button type="submit" class="dossier-button dossier-delete">' + icon('trash') + '<span>Delete survey outcome</span></button></footer></form>');
    find('[data-dossier-outcome-form]')?.addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      if (!find('[data-dossier-dialog]')?.open || operation || !scopesMatch(candidate) || reportId !== record.baselineReportId) return;
      closeDialog();
      void mutate('deleteSurveyOutcome', { reportId, confirmDeletion: true }, 'Clearing survey outcome.',
        'Survey outcome deleted. Generate an initial survey for a new assessment.');
    });
  }

  function manageArtwork(deleting, id = selectedArtworkId) {
    const item = record.artwork.find(entry => entry.id === id);
    if (!item) return;
    const candidate = scopeVersion;
    showArtworkManagementDialog(find('[data-dossier-dialog]'), item, deleting, title => {
      if (!scopesMatch(candidate) || operation || !record.artwork.includes(item)) return;
      const method = deleting ? 'deleteArtwork' : 'renameArtwork';
      const data = deleting ? { confirm: true } : { title };
      void runAction(deleting ? 'Deleting artwork.' : 'Renaming artwork.', async () => {
        const result = await request(method, { ...artifactPayload(item), ...data });
        if (!scopesMatch(candidate)) return;
        if (deleting && reportDraft?.artworkId === item.id) delete reportDraft.artworkId;
        adopt(result);
        draw();
        const focus = deleting ? '[data-dossier-artwork][aria-pressed="true"]' : '[data-dossier-action="rename-artwork"]';
        (find(focus) || find('[data-dossier-action="import-artwork"]'))?.focus();
      }, deleting ? 'Artwork deleted.' : 'Artwork renamed.');
    });
  }

  async function chooseFile(kind) {
    if (operation || typeof pickFile !== 'function') return;
    const candidate = scopeVersion;
    let path;
    await runAction('Selecting ' + (kind === 'artwork' ? 'an image…' : 'a report…'), async () => {
      path = await pickFile({ kind });
    });
    if (!path || !scopesMatch(candidate)) return;
    if (kind === 'report') confirmReportImport(path);
    else if (kind === 'manual-report') {
      await mutate('importManualReport', { reportKind: 'survey', filePath: path }, 'Importing report.', 'Report imported.');
    } else await mutate('importArtwork', { filePath: path }, 'Importing image…', 'Image linked.');
  }

  async function mutate(method, payload, status, success) {
    const candidate = scopeVersion;
    await runAction(status, async () => {
      const data = await request(method, { bodyId: scope.bodyId, ...payload });
      if (!scopesMatch(candidate)) return;
      const deleting = method === 'deleteDossier' || method === 'deleteSurveyOutcome';
      const outcomeCleared = deleting && record.baselineAvailable && !data.baselineAvailable;
      if (method === 'generateDossier' || outcomeCleared) reportDraft = undefined;
      const artwork = method === 'importArtwork' || method === 'generateArtwork';
      adopt(data, !artwork && !deleting, artwork);
      draw();
      if (outcomeCleared && record.canGenerate && !record.needsSync) {
        find('[data-dossier-action="generate-report"]')?.focus();
        return;
      }
      const focus = artwork ? '[data-dossier-artwork][aria-pressed="true"]' : '[data-dossier-report][aria-pressed="true"]';
      (find(focus) || find('[data-dossier-action="import-report"]'))?.focus();
    }, success);
  }

  async function loadPrompt(replace = false) {
    if (!record || operation || (draft.prompt && !replace)) return;
    const attempt = ++promptVersion;
    const candidate = scopeVersion;
    const style = draft.style;
    const source = illustrationSource();
    if (!source && record.needsSync) return;
    const currentPrompt = draft.prompt;
    const button = find('[data-dossier-action="load-prompt"]');
    if (button) button.disabled = true;
    try {
      const result = await request('dossierPrompt', { bodyId: scope.bodyId, style, sourceReportId: source || null });
      if (!scopesMatch(candidate) || attempt !== promptVersion || currentPrompt !== draft.prompt ||
          style !== draft.style || source !== illustrationSource()) return;
      draft.prompt = result.prompt || '';
      draft.preparedPrompt = draft.prompt;
      draft.preparedSource = source;
      const prompt = find('[data-dossier-prompt]');
      if (prompt) prompt.value = draft.prompt;
      if (button?.isConnected) button.querySelector('span').textContent = 'Reset to prepared prompt';
    } catch (error) {
      if (scopesMatch(candidate) && attempt === promptVersion) message(errorText(error), 'error');
    } finally {
      if (button?.isConnected) button.disabled = false;
    }
  }

  function retry() {
    message('');
    draw();
    void load();
  }

  function onClick(event) {
    const origin = event.target;
    const selected = origin.closest('[data-dossier-report], [data-dossier-artwork], [data-dossier-tab]');
    if (selected && !operation) {
      if (selected.hasAttribute('data-dossier-tab')) selectTab(selected.dataset.dossierTab);
      else if (selected.hasAttribute('data-dossier-report')) {
        selectedReportId = selected.dataset.dossierReport;
        selectedFileId = mainFile(activeReport())?.id || null;
        draw();
        find('[data-dossier-report][aria-pressed="true"]')?.focus();
      } else {
        selectedArtworkId = selected.dataset.dossierArtwork;
        draw();
        find('[data-dossier-artwork][aria-pressed="true"]')?.focus();
      }
      return;
    }
    const button = origin.closest('[data-dossier-action]');
    if (!button || button.disabled) return;
    const action = button.dataset.dossierAction;
    if (operation && !['back', 'cancel-dialog'].includes(action)) return;
    switch (action) {
      case 'back':
        onClose({ systemId: record?.systemId ?? scope.systemId, bodyId: scope.bodyId });
        break;
      case 'retry':
        retry();
        break;
      case 'generate-report':
        if (record.canGenerate && !record.needsSync) {
          const { reportTheme, reportStyle } = activeReport() ?? {};
          showDialog(record.baselineAvailable ? 'Generate resurvey' : 'Generate initial survey',
            generationMarkup(record, reportDraft ?? { reportTheme, reportStyle }));
        }
        break;
      case 'file-report':
        if (activeReport()) void runAction('Filing report revision.', () =>
          request('keepHistoricalRecord', { bodyId: scope.bodyId, reportKind: 'survey', reportId: selectedReportId }),
        'This revision is filed in Government Records.');
        break;
      case 'rename-report':
        startReportRename();
        break;
      case 'write-report':
        startReportEditor(false);
        break;
      case 'edit-report':
        startReportEditor(true);
        break;
      case 'delete-report':
        confirmReportDelete(button.dataset.dossierEntry);
        break;
      case 'delete-outcome':
        confirmOutcomeDelete();
        break;
      case 'import-report':
        void chooseFile('report');
        break;
      case 'import-manual-report':
        void chooseFile('manual-report');
        break;
      case 'import-artwork':
        void chooseFile('artwork');
        break;
      case 'export':
        void fileAction(saveFile, activeFile());
        break;
      case 'export-artwork':
        void fileAction(saveFile, activeArtwork());
        break;
      case 'external':
        void fileAction(openExternal, activeFile());
        break;
      case 'external-artwork':
        void fileAction(openExternal, activeArtwork());
        break;
      case 'rename-artwork':
        manageArtwork(false);
        break;
      case 'delete-artwork':
        manageArtwork(true, button.dataset.dossierEntry);
        break;
      case 'print':
        void printReport();
        break;
      case 'previous-page':
        setPage(pageNumber - 1);
        break;
      case 'next-page':
        setPage(pageNumber + 1);
        break;
      case 'zoom-in':
        setZoom(1.2);
        break;
      case 'zoom-out':
        setZoom(0.8);
        break;
      case 'zoom-fit':
        setZoom(null);
        break;
      case 'fullscreen':
        setExpanded(!expanded);
        break;
      case 'load-prompt':
        void loadPrompt(true);
        break;
      case 'reuse-prompt': {
        const artwork = activeArtwork();
        if (!artwork?.prompt || artwork.sourceKind === 'terraforming') break;
        if (styles.includes(artwork.settings?.style)) draft.style = artwork.settings.style;
        if (['1536x1024', '1024x1024', '1024x1536', 'auto'].includes(artwork.settings?.size)) draft.size = artwork.settings.size;
        if (['auto', 'low', 'medium', 'high'].includes(artwork.settings?.quality)) draft.quality = artwork.settings.quality;
        draft.prompt = artwork.prompt;
        const source = artwork.settings?.sourceReportId;
        draft.sourceReportId = record.reports.some(report => report.id === source) ? source : '';
        draft.preparedPrompt = null;
        draft.open = true;
        draw();
        find('[data-dossier-prompt]')?.focus();
        break;
      }
      case 'cancel-dialog':
        if (!find('[data-report-rename-form][aria-busy="true"]')) closeDialog();
        break;
    }
  }

  function onInput(event) {
    if (event.target.matches('[data-dossier-prompt]')) draft.prompt = event.target.value;
  }

  function onChange(event) {
    const control = event.target;
    if (control.matches('[data-dossier-page]')) setPage(control.valueAsNumber);
    else if (control.matches('[data-dossier-file]')) {
      selectedFileId = control.value;
      draw();
      find('[data-dossier-file]')?.focus();
    } else if (control.closest('[data-dossier-artwork-form]')) {
      if (['style', 'size', 'quality', 'sourceReportId'].includes(control.name)) draft[control.name] = control.value;
      if (['style', 'sourceReportId'].includes(control.name) && (!draft.prompt || draft.prompt === draft.preparedPrompt)) {
        void loadPrompt(true);
      }
    } else if (control.name === 'provider') {
      const note = find('[data-dossier-provider-note]');
      if (note) note.hidden = control.value !== 'openai';
    }
  }

  function onToggle(event) {
    if (event.target.matches('[data-dossier-artwork-studio]')) {
      draft.open = event.target.open;
      if (draft.open && !draft.prompt) void loadPrompt();
    }
  }

  function onKey(event) {
    if (expanded && event.key === 'Escape') {
      event.preventDefault();
      setExpanded(false);
      return;
    }
    if (event.target.matches('[data-dossier-tab]') && ['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) {
      event.preventDefault();
      selectTab(event.key === 'Home' ? 'reports' : event.key === 'End' ? 'artwork' : tab === 'reports' ? 'artwork' : 'reports');
    } else if (event.target.matches('[data-dossier-document-viewport]')) {
      if (event.key === 'PageDown' || event.key === 'PageUp') {
        const viewport = event.target;
        const atStart = viewport.scrollTop <= 0;
        const atEnd = viewport.scrollTop + viewport.clientHeight >= viewport.scrollHeight - 1;
        if (event.key === 'PageDown' ? atEnd : atStart) {
          event.preventDefault();
          setPage(pageNumber + (event.key === 'PageDown' ? 1 : -1));
        }
      }
    } else if (event.target.matches('[data-dossier-page]') && event.key === 'Enter') {
      event.preventDefault();
      setPage(event.target.valueAsNumber);
    }
  }

  function onSubmit(event) {
    const form = event.target;
    if (!form.matches('[data-dossier-generate-form], [data-dossier-artwork-form]')) return;
    event.preventDefault();
    event.stopPropagation();
    if (operation) return;
    const fields = Object.fromEntries(new FormData(form));
    if (form.hasAttribute('data-dossier-generate-form')) {
      const payload = { mode: fields.mode, provider: fields.provider, confirmRegeneration: record.reports.length > 0 };
      if (fields.reportTheme) payload.reportTheme = fields.reportTheme;
      if (fields.reportStyle) payload.reportStyle = fields.reportStyle;
      if (fields.artworkId) payload.artworkId = fields.artworkId;
      if (fields.classification !== (record.reportClassification || '')) payload.classification = fields.classification;
      reportDraft = payload;
      closeDialog();
      void mutate('generateDossier', payload, 'Generating survey report…', 'Report generated and set current.');
    } else if (record.providers?.openai?.available && record.providers.openai.imageModel &&
               (!record.needsSync || fields.sourceReportId)) {
      if (!fields.prompt?.trim()) {
        message('Enter an image prompt.', 'error');
        return;
      }
      showDialog('Generate hosted artwork', '<form data-dossier-confirm-artwork class="dossier-dialog-form">' +
        '<p>Send this prompt to OpenAI and save the result as a new image for ' + escape(record.bodyName) + '?</p>' +
        '<p class="dossier-muted">The provider may charge for image generation.</p>' +
        '<footer class="dossier-dialog-actions">' + command('cancel-dialog', 'Cancel', '') +
        '<button type="submit" class="dossier-button dossier-primary">' + icon('spark') + '<span>Generate image</span></button></footer></form>');
      find('[data-dossier-confirm-artwork]')?.addEventListener('submit', submit => {
        submit.preventDefault();
        submit.stopPropagation();
        closeDialog();
        void mutate('generateArtwork', { ...fields, sourceReportId: fields.sourceReportId || null },
          'Generating new artwork…', 'Artwork generated and linked.');
      }, { once: true });
    }
  }

  async function load() {
    const candidate = ++scopeVersion;
    try {
      const data = await request('dossier', { bodyId: scope.bodyId });
      if (scopesMatch(candidate)) {
        adopt(data);
        draw();
      }
    } catch (error) {
      if (scopesMatch(candidate)) {
        message(errorText(error), 'error');
        if (!record) draw();
      }
    }
  }

  function mount(element, { bodyId, systemId = null, revision = null, reportId = null, backLabel = 'Back to body' } = {}) {
    if (!element || !Number.isInteger(bodyId)) return;
    const requestedReport = typeof reportId === 'string' ? reportId : null;
    if (root === element && scope?.bodyId === bodyId && scope.backLabel === backLabel) {
      if (requestedReport && scope.reportId !== requestedReport) {
        selectedReportId = requestedReport;
        selectedFileId = null;
        tab = 'reports';
        if (record) {
          adopt(record);
          draw();
        }
      }
      scope.reportId = requestedReport;
      if (scope.revision !== revision) {
        scope.revision = revision;
        operation = '';
        root.removeAttribute('aria-busy');
        void load();
      }
      return;
    }
    unmount();
    root = element;
    scope = { bodyId, systemId, revision, reportId: requestedReport, backLabel };
    record = null;
    tab = 'reports';
    selectedReportId = requestedReport;
    selectedFileId = null;
    selectedArtworkId = null;
    draft = { style: styles[0], prompt: '', size: '1536x1024', quality: 'medium', open: false };
    reportDraft = undefined;
    operation = '';
    feedback = '';
    feedbackType = 'info';
    root.addEventListener('click', onClick);
    root.addEventListener('input', onInput);
    root.addEventListener('change', onChange);
    root.addEventListener('keydown', onKey);
    root.addEventListener('submit', onSubmit);
    root.addEventListener('toggle', onToggle, true);
    draw();
    void load();
  }

  function unmount() {
    if (!root) return;
    closeDialog();
    clearPreview();
    scopeVersion++;
    promptVersion++;
    root.removeEventListener('click', onClick);
    root.removeEventListener('input', onInput);
    root.removeEventListener('change', onChange);
    root.removeEventListener('keydown', onKey);
    root.removeEventListener('submit', onSubmit);
    root.removeEventListener('toggle', onToggle, true);
    root.removeAttribute('aria-busy');
    root = null;
  }

  return { mount, unmount };
}

