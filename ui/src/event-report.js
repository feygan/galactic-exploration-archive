import { connectReportRename, reportRenameForm } from './report-rename.js';
import { openReportEditor } from './report-editor.js';
import { navalRoleFields, navalRoleLabels, navalRolesFromForm } from './naval-role-fields.js';

const escape = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);

const gameDate = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const realDate = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });

const icons = {
  back: '<path d="M19 12H5m5-5-5 5 5 5"/>',
  record: '<path d="M6 3h8l4 4v14H6zm8 0v5h4M9 12h6m-6 4h6"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="1.4"/><path d="m4 17 5-5 4 4 2-2 5 5"/>',
  system: '<circle cx="12" cy="12" r="7"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  minus: '<path d="M5 12h14"/>',
  download: '<path d="M12 4v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  rename: '<path d="m4 16-.5 4.5L8 20 20 8l-4-4L4 16zm10-10 4 4"/>',
  trash: '<path d="M4 7h16m-14 0 1 13h10l1-13M9 7V4h6v3m-5 3v7m4-7v7"/>',
  external: '<path d="M13 4h7v7m0-7-9 9m6-1v8H4V7h8"/>',
  print: '<path d="M7 8V3h10v5M7 16H4V9h16v7h-3M7 13h10v8H7zm10-2h.01"/>',
  expand: '<path d="M4 9V4h5m6 0h5v5m-5 11h5v-5M4 15v5h5"/>',
  fit: '<path d="M9 4H4v5m11-5h5v5m0 6v5h-5m-6 0H4v-5"/>',
  previous: '<path d="m14 5-7 7 7 7"/>',
  next: '<path d="m10 5 7 7-7 7"/>',
};

function icon(name) {
  return '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

function button(action, label, symbol, classes = '', attributes = '') {
  return '<button type="button" class="dossier-button ' + classes + '" data-event-report-action="' + action + '"' +
    attributes + '>' + (symbol ? icon(symbol) : '') + '<span>' + label + '</span></button>';
}

function tool(action, label, symbol) {
  return '<button type="button" class="dossier-document-tool" data-event-report-action="' + action +
    '" aria-label="' + label + '" title="' + label + '">' + icon(symbol) + '</button>';
}

function date(value, inGame = false) {
  if (!value) return '';
  const parsed = new Date(String(value).length === 10 ? value + 'T00:00:00Z' : value);
  return Number.isFinite(parsed.getTime()) ? (inGame ? gameDate : realDate).format(parsed) : String(value);
}

function label(value) {
  return String(value || '').replace(/[-_]+/g, ' ').replace(/^\w/, first => first.toUpperCase());
}

function errorText(error) {
  return String(error?.message || 'The archive could not complete this action.')
    .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

function fileFormat(file) {
  return file.mimeType === 'application/pdf' ? 'PDF' : 'JSON';
}

export function approvedPreview(value) {
  const url = new URL(value, window.location.href);
  if (url.protocol !== window.location.protocol || url.host !== window.location.host ||
      !url.pathname.startsWith('/artifacts/')) {
    throw new Error('The archive could not verify the preview location.');
  }
  return url.href;
}

let pdfRuntime;

export function pdfLibrary() {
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

function option(value, text, selected) {
  return '<option value="' + escape(value) + '"' + (value === selected ? ' selected' : '') + '>' + escape(text) + '</option>';
}

function styleLabel(record, report) {
  return report.templateLabel || record.templates?.find(style => style.id === (report.template || report.kind))?.label ||
    label(report.template || report.kind) || 'Event report';
}

function presetLabels(record, report) {
  return [
    report.reportThemeLabel || record.reportThemes?.find(choice => choice.id === report.reportTheme)?.label,
    report.themeLabel || record.themes?.find(choice => choice.id === report.theme)?.label,
    report.reportStyleLabel || record.reportStyles?.find(choice => choice.id === report.reportStyle)?.label,
    report.biosphereLabel || record.biospheres?.find(choice => choice.id === report.biosphere)?.label,
    ...navalRoleLabels(report.navalRoles, record.navalRoleGroups, report.navalRoleLabels),
  ].filter(Boolean);
}

function overview(target, subject) {
  const when = date(target.gameDate, true);
  const title = subject === 'academy' ? 'Academy dossier' : label(subject) + ' report';
  const category = subject === 'event' ? target.categoryLabel || label(target.kind) || 'Event' : title;
  const location = ['colony', 'academy', 'sector'].includes(subject) ? target.bodyName || target.systemName : target.systemName;
  const summary = target.summary || (subject === 'colony' ? target.colonyType : '');
  const system = Number.isSafeInteger(target.systemId) && subject !== 'system'
    ? button('system', escape(location || 'Open system'), 'system') : '';
  return '<section class="dossier-banner event-report-banner" aria-labelledby="event-report-title">' +
    '<div class="dossier-banner-content"><div class="dossier-breadcrumb">' + escape(category) +
    (when ? ' <span aria-hidden="true">/</span> ' + escape(when) : '') + '</div>' +
    '<h2 id="event-report-title">' + escape(target.title || title) + '</h2>' +
    (summary ? '<p>' + escape(summary) + '</p>' : '') + '</div>' + system + '</section>';
}

function reportHistory(record, activeId) {
  return '<aside class="dossier-history" aria-labelledby="event-report-history-title">' +
    '<header><h3 id="event-report-history-title">Report history</h3></header><div class="dossier-history-items">' +
    record.reports.map(report => {
      const current = report.id === (record.latestReportId || record.reports[0]?.id);
      const name = escape(report.title || styleLabel(record, report));
      const remove = escape(['Delete report', report.title || styleLabel(record, report),
        report.reportIdentifier, date(report.createdAt)].filter(Boolean).join(' · '));
      return '<div class="dossier-entry"><button type="button" class="dossier-history-item" data-event-report-id="' + escape(report.id) +
        '" aria-pressed="' + (report.id === activeId) + '">' +
        '<span class="dossier-history-text"><strong>' + name + '</strong>' +
        '<small>' + escape([styleLabel(record, report), date(report.createdAt) || date(report.gameDate, true)].filter(Boolean).join(' · ')) + '</small>' +
        (current ? '<span class="dossier-history-state">Current</span>' : '') + '</span></button>' +
        '<button type="button" class="dossier-entry-delete" data-event-report-delete-id="' + escape(report.id) +
        '" title="' + remove + '" aria-label="' + remove + '">' + icon('trash') + '</button></div>';
    }).join('') + '</div></aside>';
}

function reportDocument(record, report, file, subject) {
  const formats = (report.files || []).filter(item => ['application/pdf', 'application/json'].includes(item.mimeType));
  const methods = { manual: 'Manually written', imported: 'Imported', openai: report.model || 'OpenAI' };
  const method = methods[report.provider] || (subject === 'event' ? 'Offline template' : 'Offline writing');
  const title = label(subject) + ' report';
  const details = [report.reportIdentifier, styleLabel(record, report), ...presetLabels(record, report),
    method, date(report.gameDate, true), report.classification];
  return '<section class="dossier-document" aria-label="' + title + ' viewer" data-event-report-document>' +
    '<header class="dossier-document-header"><div class="dossier-document-heading">' + icon('record') +
    '<div><h3>' + escape(report.title || styleLabel(record, report)) + '</h3>' +
    '<p>' + escape(details.filter(Boolean).join(' · ')) + '</p>' +
    (report.writingNotice ? '<p>' + escape(report.writingNotice) + '</p>' : '') + '</div></div>' +
    '<div class="dossier-document-actions">' +
    (formats.length > 1 ? '<label class="dossier-screen-reader" for="event-report-format">Report format</label>' +
      '<select id="event-report-format">' + formats.map(item => option(item.id, fileFormat(item), file?.id)).join('') + '</select>' : '') +
    (file ? button('export', 'Export ' + fileFormat(file), 'download') : '') +
    (file?.mimeType === 'application/pdf' ? button('external', 'Open externally', 'external') : '') +
    (report.canEdit === false ? '' : button('edit-report', 'Edit report', 'rename')) +
    button('file-report', 'File in Government Records', 'record') +
    button('rename-report', 'Rename report', 'rename', 'dossier-quiet') +
    button('delete-report', 'Delete report', 'trash', 'dossier-delete') +
    '</div></header>' +
    '<div class="dossier-document-controls" data-event-report-tools hidden>' +
    '<div class="dossier-document-navigation">' + tool('previous', 'Previous page', 'previous') +
    '<label><span class="dossier-screen-reader">Page number</span><input type="number" min="1" step="1" value="1" data-event-report-page></label>' +
    '<span data-event-report-total></span>' + tool('next', 'Next page', 'next') + '</div>' +
    '<div class="dossier-document-scale">' + tool('zoom-out', 'Zoom out', 'minus') +
    '<span data-event-report-zoom>Fit width</span>' + tool('zoom-in', 'Zoom in', 'plus') + tool('zoom-fit', 'Fit width', 'fit') + '</div>' +
    '<div class="dossier-document-view-actions">' + tool('print', 'Print report', 'print') +
    tool('expand', 'Full screen', 'expand') + '</div></div>' +
    '<div class="dossier-document-viewport" tabindex="0" aria-label="' + title + ' preview" data-event-report-viewport>' +
    '<p class="dossier-preview-message" role="status" data-event-report-preview>Loading report.</p>' +
    '<canvas data-event-report-canvas hidden></canvas><pre class="event-report-json" data-event-report-json hidden></pre></div></section>';
}

function defaultClassification(record, template) {
  return record.reportClassifications?.[template] ?? record.reportClassification ?? '';
}

function presetField(draft, choices, fallback, name, title) {
  if (!choices?.length) return '';
  const active = choices.some(item => item.id === draft[name]) ? draft[name] : fallback;
  return '<label>' + title + '<select name="' + name + '">' +
    choices.map(item => option(item.id, item.label, active)).join('') + '</select></label>';
}

function creativeFields(record, draft) {
  const fields = [
    presetField(draft, record.themes, record.defaultTheme, 'theme', 'Settlement theme'),
    presetField(draft, record.reportThemes, record.defaultReportTheme, 'reportTheme', 'Report theme'),
    presetField(draft, record.reportStyles, record.defaultReportStyle, 'reportStyle', 'Report style'),
    presetField(draft, record.biospheres, record.defaultBiosphere, 'biosphere', 'Biosphere treatment'),
    navalRoleFields(record.navalRoleGroups, draft.navalRoles),
  ].join('');
  if (!fields) return '';
  return '<div class="event-report-presets">' + fields + '</div>' +
    (record.surveyBiosphereSummary ? '<p class="dossier-muted">' + escape(record.surveyBiosphereSummary) + '</p>' : '');
}

function generationForm(record, subject, draft = {}) {
  const previous = record.reports.length > 0;
  const openai = record.providers?.openai;
  const styles = record.templates || [];
  const artwork = record.artwork || [];
  const template = styles.some(style => style.id === draft.template) ? draft.template : record.defaultTemplate;
  const provider = openai?.available && openai.textModel && draft.provider === 'openai' ? 'openai' : 'local';
  const classified = draft.overrideClassification;
  const classification = classified ? draft.classification : defaultClassification(record, template);
  const introduction = subject === 'event' ? 'Generate a report from the recorded event evidence.' :
    'Generate an in-universe account of this ' + subject + ' using the recorded archive data.';
  const offline = subject === 'event' ? 'Offline template' : 'Offline writing';
  const providerNote = subject === 'event' ? 'OpenAI receives the event evidence to draft the interpretation.' :
    'OpenAI receives the approved ' + subject + ' records to draft the account.';
  return '<form class="dossier-dialog-form" data-event-report-generation>' +
    '<p>' + (previous ? 'The new report will become current. Earlier reports will stay in Report history.' : introduction) + '</p>' +
    '<label>' + (record.reportStyles?.length ? 'Report type' : 'Report style') + '<select name="template" autofocus>' +
    styles.map(style => option(style.id, style.label, template)).join('') + '</select></label>' +
    '<label>Writing method<select name="provider">' + option('local', offline, provider) +
    (openai?.available && openai.textModel ? option('openai', 'OpenAI · ' + openai.textModel, provider) : '') + '</select></label>' +
    '<p class="dossier-muted" data-event-report-provider-note' + (provider === 'openai' ? '' : ' hidden') +
    '>' + providerNote + '</p>' +
    creativeFields(record, draft) +
    (artwork.length ? '<label>Report artwork<select name="artworkId">' + option('', 'No artwork', draft.artworkId || '') +
      artwork.map(item => option(item.id, item.title ?? item.name, draft.artworkId)).join('') + '</select></label>' : '') +
    '<label class="event-report-classification-toggle"><input type="checkbox" name="overrideClassification"' +
    (classified ? ' checked' : '') + '> Override default classification</label>' +
    '<label data-event-report-classification' + (classified ? '' : ' hidden') +
    '>Classification<input type="text" name="classification" maxlength="80" placeholder="Unclassified" value="' +
    escape(classification) + '"' + (classified ? '' : ' disabled') + '></label>' +
    '<footer class="dossier-dialog-actions">' + button('cancel', 'Cancel', '') +
    '<button type="submit" class="dossier-button dossier-primary">' + (previous ? 'Generate and set current' : 'Generate report') +
    '</button></footer></form>';
}

function illustratedRevisionForm(report, artwork) {
  return '<form class="dossier-dialog-form" data-event-report-generation>' +
    '<p>Keep the writing from <strong>' + escape(report.title) + '</strong> and add <strong>' +
    escape(artwork.title ?? artwork.name) + '</strong>. The illustrated revision becomes current and the original stays in Report history.</p>' +
    '<input type="hidden" name="sourceReportId" value="' + escape(report.id) + '">' +
    '<input type="hidden" name="artworkId" value="' + escape(artwork.id) + '">' +
    '<footer class="dossier-dialog-actions">' + button('cancel', 'Cancel', '', '', ' autofocus') +
    '<button type="submit" class="dossier-button dossier-primary">Create illustrated revision</button></footer></form>';
}

const eventView = {
  reportKind: 'event',
  read: 'eventReport',
  generate: 'generateEventReport',
  rename: 'renameEventReport',
  remove: 'deleteEventReport',
  identity: ({ eventId }) => ({ eventId }),
  target: record => record.event,
  subject: () => 'event',
  artwork: ({ eventId }) => ['event', eventId],
  illustratedRevisions: true,
};

const stellarView = {
  reportKind: 'stellar',
  read: 'stellarReport',
  generate: 'generateStellarReport',
  rename: 'renameStellarReport',
  remove: 'deleteStellarReport',
  identity: ({ systemId, starId = null }) => ({ systemId, starId }),
  target: record => record.target,
  subject: ({ starId }) => starId == null ? 'system' : 'star',
  artwork: ({ systemId, starId }) => starId == null ? ['system', systemId] : ['star', starId],
};

const fleetView = {
  reportKind: 'fleet',
  read: 'fleetReport',
  generate: 'generateFleetReport',
  rename: 'renameFleetReport',
  remove: 'deleteFleetReport',
  identity: ({ fleetId }) => ({ fleetId }),
  target: record => record.target,
  subject: () => 'fleet',
  artwork: ({ fleetId }) => ['fleet', fleetId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const shipView = {
  reportKind: 'ship',
  read: 'shipReport',
  generate: 'generateShipReport',
  rename: 'renameShipReport',
  remove: 'deleteShipReport',
  identity: ({ shipId }) => ({ shipId }),
  target: record => record.target,
  subject: () => 'ship',
  artwork: ({ shipId }) => ['ship', shipId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const colonyView = {
  reportKind: 'colony',
  read: 'colonyReport',
  generate: 'generateColonyReport',
  rename: 'renameColonyReport',
  remove: 'deleteColonyReport',
  identity: ({ colonyId }) => ({ colonyId }),
  target: record => record.target,
  subject: () => 'colony',
  artwork: ({ colonyId }) => ['colony', colonyId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const sectorView = {
  reportKind: 'sector',
  read: 'sectorReport',
  generate: 'generateSectorReport',
  rename: 'renameSectorReport',
  remove: 'deleteSectorReport',
  identity: ({ sectorId }) => ({ sectorId }),
  target: record => record.target,
  subject: () => 'sector',
  artwork: ({ sectorId }) => ['sector', sectorId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const commanderView = {
  reportKind: 'commander',
  read: 'commanderReport',
  generate: 'generateCommanderReport',
  rename: 'renameCommanderReport',
  remove: 'deleteCommanderReport',
  identity: ({ commanderId }) => ({ commanderId }),
  target: record => record.target,
  subject: () => 'commander',
  artwork: ({ commanderId }) => ['commander', commanderId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const academyView = {
  reportKind: 'academy',
  read: 'academyReport',
  generate: 'generateAcademyReport',
  rename: 'renameAcademyReport',
  remove: 'deleteAcademyReport',
  identity: ({ academyId }) => ({ academyId }),
  target: record => record.target,
  subject: () => 'academy',
  artwork: ({ academyId }) => ['academy', academyId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

const shipClassView = {
  reportKind: 'ship-class',
  read: 'shipClassReport',
  generate: 'generateShipClassReport',
  rename: 'renameShipClassReport',
  remove: 'deleteShipClassReport',
  identity: ({ classId }) => ({ classId }),
  target: record => record.target,
  subject: () => 'ship class',
  artwork: ({ classId }) => ['ship-class', classId],
  illustratedRevisions: true,
  illustrateArchived: true,
};

export function createCommanderReportView(callbacks) {
  return createReportView(callbacks, commanderView);
}

export function createAcademyReportView(callbacks) {
  return createReportView(callbacks, academyView);
}

export function createShipClassReportView(callbacks) {
  return createReportView(callbacks, shipClassView);
}

export function createEventReportView(callbacks) {
  return createReportView(callbacks, eventView);
}

export function createStellarReportView(callbacks) {
  return createReportView(callbacks, stellarView);
}

export function createFleetReportView(callbacks) {
  return createReportView(callbacks, fleetView);
}

export function createShipReportView(callbacks) {
  return createReportView(callbacks, shipView);
}

export function createColonyReportView(callbacks) {
  return createReportView(callbacks, colonyView);
}

export function createSectorReportView(callbacks) {
  return createReportView(callbacks, sectorView);
}

function createReportView({
  request, pickFile, previewFile, saveFile, openExternal, printPdf, onBack, onOpenSystem, onOpenArtwork, onChanged,
}, configuration) {
  let container, scope, listeners, record, selectedId, selectedFile, notice, failed, busy, generationDraft;
  let scopeVersion = 0;
  let loadVersion = 0;
  let renderVersion = 0;
  let pdf, loading, rendering, fetcher, resize;
  let pageNumber = 1;
  let zoom = null;
  let currentScale = 1;

  const find = selector => container?.querySelector(selector);
  const activeReport = () => record?.reports.find(report => report.id === selectedId);
  const activeFile = () => activeReport()?.files?.find(file => file.id === selectedFile);
  const subject = () => configuration.subject(scope.identity);
  const mayGenerate = () => record?.canGenerate !== false;
  const payload = file => ({ ...scope.identity, fileId: file.id });

  function setPreviewMessage(text, isError = false) {
    const message = find('[data-event-report-preview]');
    if (!message) return;
    message.textContent = text;
    message.hidden = !text;
    message.classList.toggle('is-error', isError);
  }

  function setNotice(message = '', isError = false) {
    notice = message;
    failed = isError;
    const node = find('[data-event-report-feedback]');
    if (!node) return;
    node.textContent = message;
    node.hidden = !message;
    node.classList.toggle('is-error', isError);
  }

  function clearPreview() {
    loadVersion += 1;
    renderVersion += 1;
    resize?.disconnect();
    fetcher?.abort();
    rendering?.cancel();
    if (loading) void loading.destroy().catch(() => {});
    pdf = loading = rendering = fetcher = resize = null;
    pageNumber = 1;
    zoom = null;
  }

  function selectFile(report, fileId) {
    const files = report?.files || [];
    selectedFile = files.find(file => file.id === fileId)?.id ??
      files.find(file => file.mimeType === 'application/pdf')?.id ?? files[0]?.id ?? null;
  }

  function adopt(result, requestedId, requestedFile) {
    record = result;
    selectedId = result.reports.find(report => report.id === requestedId)?.id ??
      result.latestReportId ?? result.reports[0]?.id ?? null;
    selectFile(activeReport(), requestedFile);
  }

  function draw() {
    if (!container) return;
    clearPreview();
    const subjectLabel = subject();
    const back = button('back', 'Back to ' + subjectLabel, 'back', 'dossier-quiet');
    if (!record) {
      container.innerHTML = '<div class="dossier-page event-report-page"><header class="dossier-shell-top">' + back + '</header>' +
        '<section class="dossier-empty"><p role="status">' + escape(notice || 'Loading the ' + subjectLabel + ' report.') + '</p>' +
        (failed ? button('retry', 'Try again', '') : '') + '</section></div>';
      return;
    }
    const report = activeReport();
    const gallery = onOpenArtwork && configuration.artwork(scope.identity);
    const generationStatus = mayGenerate() ? '' : '<p class="dossier-muted">' +
      (subjectLabel === 'fleet' ? 'A fresh report requires this fleet in the current naval snapshot.' :
        subjectLabel === 'ship' ? 'A fresh report requires this ship in the current naval snapshot.' :
        subjectLabel === 'colony' ? 'A fresh report requires this colony in the current snapshot.' :
        'Sync the Aurora save to refresh the available report evidence.') + '</p>';
    container.innerHTML = '<div class="dossier-page event-report-page"><header class="dossier-shell-top">' + back + '</header>' +
      overview(configuration.target(record), subjectLabel) + '<p class="dossier-feedback" role="status" data-event-report-feedback hidden></p>' +
      '<div class="dossier-report-toolbar"><p class="dossier-muted">' +
      (record.reports.length ? record.reports.length + (record.reports.length === 1 ? ' report' : ' reports') : 'No reports archived') +
      '</p><div class="event-report-toolbar-actions">' + (gallery ? button('artwork', label(gallery[0]) + ' artwork', 'image') : '') +
      (typeof pickFile === 'function' && record.canImport !== false ? button('import-report', 'Import report', 'record') : '') +
      (record.canWrite === false ? '' : button('write-report', 'Write report', 'rename')) +
      button('generate', record.reports.length ? 'Generate another report' : 'Generate report', 'plus',
        'dossier-primary', busy || !mayGenerate() ? ' disabled' : '') + '</div></div>' + generationStatus +
      (report ? '<div class="dossier-report-grid">' + reportDocument(record, report, activeFile(), subjectLabel) +
        reportHistory(record, selectedId) + '</div>' :
        '<section class="dossier-empty"><span>' + icon('record') + '</span><h3>No ' + subjectLabel + ' report yet</h3></section>') +
      '<dialog class="dossier-dialog" aria-labelledby="event-report-dialog-title" data-event-report-dialog></dialog></div>';
    setNotice(notice, failed);
    if (report) void preview();
  }

  async function load() {
    const attempt = scopeVersion;
    try {
      const result = await request(configuration.read, scope.identity);
      if (attempt !== scopeVersion) return;
      adopt(result, selectedId ?? scope.reportId, selectedFile);
      setNotice();
    } catch (error) {
      if (attempt !== scopeVersion) return;
      setNotice(errorText(error), true);
    }
    draw();
    if (record && scope.draftArtworkId) {
      const artworkId = scope.draftArtworkId;
      scope.draftArtworkId = null;
      const artwork = record.artwork?.find(item => item.id === artworkId);
      if (artwork) {
        const report = configuration.illustratedRevisions
          ? record.reports.find(item => item.id === scope.reportId && item.canIllustrateRevision) : null;
        if (report) startDialog(report, artwork);
        else {
          generationDraft = { ...generationDraft, artworkId };
          startDialog();
        }
      }
    }
  }

  function refreshTools() {
    const toolbar = find('[data-event-report-tools]');
    if (!pdf || !toolbar) return;
    toolbar.hidden = false;
    const page = find('[data-event-report-page]');
    page.max = pdf.numPages;
    page.value = pageNumber;
    find('[data-event-report-total]').textContent = 'of ' + pdf.numPages;
    find('[data-event-report-zoom]').textContent = zoom === null ? 'Fit width' : Math.round(zoom * 100) + '%';
    find('[data-event-report-action="previous"]').disabled = pageNumber <= 1;
    find('[data-event-report-action="next"]').disabled = pageNumber >= pdf.numPages;
    find('[data-event-report-action="print"]').disabled = typeof printPdf !== 'function';
  }

  function drawPage(page, canvas, scale, { print = false } = {}) {
    const viewport = page.getViewport({ scale });
    const ratio = Math.min(print ? 1.7 : Math.min(2, window.devicePixelRatio || 1),
      8192 / Math.max(viewport.width, viewport.height),
      Math.sqrt((print ? 1_700_000 : 10_000_000) / (viewport.width * viewport.height)));
    canvas.width = Math.max(1, Math.round(viewport.width * ratio));
    canvas.height = Math.max(1, Math.round(viewport.height * ratio));
    if (!print) {
      canvas.style.width = Math.round(viewport.width) + 'px';
      canvas.style.height = Math.round(viewport.height) + 'px';
    }
    return page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport,
      transform: [ratio, 0, 0, ratio, 0, 0], annotationMode: 0, intent: print ? 'print' : 'display' });
  }

  async function renderPage() {
    if (!pdf) return;
    const attempt = ++renderVersion;
    const canvas = find('[data-event-report-canvas]');
    const viewport = find('[data-event-report-viewport]');
    const documentPdf = pdf;
    const number = pageNumber;
    try {
      if (rendering) {
        rendering.cancel();
        await rendering.promise.catch(() => {});
      }
      const page = await documentPdf.getPage(number);
      if (attempt !== renderVersion || !canvas?.isConnected) return;
      currentScale = zoom ?? Math.min(2, Math.max(140, viewport.clientWidth - 36) / page.getViewport({ scale: 1 }).width);
      rendering = drawPage(page, canvas, currentScale);
      await rendering.promise;
      if (attempt !== renderVersion) return;
      rendering = null;
      canvas.hidden = false;
      canvas.setAttribute('aria-label', 'Page ' + number + ' of ' + documentPdf.numPages);
      setPreviewMessage('');
    } catch (error) {
      if (attempt === renderVersion && error?.name !== 'RenderingCancelledException') {
        canvas.hidden = true;
        setPreviewMessage('This page could not be displayed. Open the PDF externally to view it.', true);
      }
    }
  }

  async function preview() {
    const file = activeFile();
    const viewport = find('[data-event-report-viewport]');
    if (!file || !viewport) {
      setPreviewMessage('This report has no file attached.');
      return;
    }
    const attempt = ++loadVersion;
    try {
      const artifact = await previewFile(payload(file));
      if (attempt !== loadVersion) return;
      const url = approvedPreview(artifact.url);
      if (file.mimeType === 'application/json') {
        fetcher = new AbortController();
        const response = await fetch(url, { signal: fetcher.signal });
        if (!response.ok) throw new Error('The report record is unavailable.');
        const content = await response.json();
        if (attempt !== loadVersion) return;
        const node = find('[data-event-report-json]');
        node.textContent = JSON.stringify(content, null, 2);
        node.hidden = false;
        setPreviewMessage('');
        return;
      }
      const library = await pdfLibrary();
      if (attempt !== loadVersion) return;
      loading = library.getDocument({
        url, isEvalSupported: false, useWorkerFetch: false, useWasm: false, enableXfa: false,
        standardFontDataUrl: new URL('../vendor/pdfjs/standard_fonts/', import.meta.url).href,
        cMapUrl: new URL('../vendor/pdfjs/cmaps/', import.meta.url).href, cMapPacked: true,
      });
      const documentPdf = await loading.promise;
      if (attempt !== loadVersion || !viewport.isConnected) return;
      pdf = documentPdf;
      refreshTools();
      await renderPage();
      if (attempt !== loadVersion) return;
      let width = viewport.clientWidth;
      resize = new ResizeObserver(() => {
        if (zoom === null && width !== viewport.clientWidth) {
          width = viewport.clientWidth;
          void renderPage();
        }
      });
      resize.observe(viewport);
    } catch {
      if (attempt === loadVersion) setPreviewMessage('Preview unavailable. Export the report to view a copy.', true);
    }
  }

  async function act(message, callback, success = '') {
    if (busy) return;
    const attempt = scopeVersion;
    busy = true;
    container.setAttribute('aria-busy', 'true');
    setNotice(message);
    try {
      const result = await callback();
      if (attempt === scopeVersion) setNotice(result === false ? '' : success);
    } catch (error) {
      if (attempt === scopeVersion) setNotice(errorText(error), true);
    } finally {
      if (attempt === scopeVersion) {
        busy = false;
        container.removeAttribute('aria-busy');
        const generate = find('[data-event-report-action="generate"]');
        if (generate) generate.disabled = !mayGenerate();
      }
    }
  }

  function startDialog(report, artwork) {
    const dialog = find('[data-event-report-dialog]');
    if (!record || !dialog || dialog.open || (!mayGenerate() && !(report && configuration.illustrateArchived))) return;
    const subjectLabel = subject();
    dialog.innerHTML = '<header><h3 id="event-report-dialog-title">' +
      (report ? 'Create illustrated revision' : 'Generate ' + subjectLabel + ' report') + '</h3></header>' +
      (report ? illustratedRevisionForm(report, artwork) : generationForm(record, subjectLabel, generationDraft));
    dialog.showModal();
  }

  function startReportEditor(report = null) {
    const dialog = find('[data-event-report-dialog]');
    if (!record || !dialog || dialog.open || (report ? report.canEdit === false : record.canWrite === false)) return;
    const attempt = scopeVersion;
    const identity = scope.identity;
    const target = { ...identity, reportKind: configuration.reportKind };
    const reportId = report ? { reportId: report.id } : {};
    const source = report ? { sourceReportId: report.id } : {};
    void openReportEditor(dialog, {
      headingId: 'event-report-dialog-title',
      editing: Boolean(report),
      errorText,
      load: () => request('reportEditor', { ...target, ...reportId }),
      async save(draft) {
        const result = await request('saveManualReport', { ...target, ...source, ...draft });
        if (attempt === scopeVersion) {
          dialog.close();
          adopt(result, result.latestReportId);
          draw();
          setNotice(report ? 'Edited revision saved and set current.' : 'Report saved and set current.');
          find('[data-event-report-action="edit-report"]')?.focus();
        }
        if (onChanged) void Promise.resolve().then(() => onChanged(identity)).catch(() => {});
      },
    });
  }

  function importReport() {
    if (!record || typeof pickFile !== 'function' || record.canImport === false) return;
    const attempt = scopeVersion;
    const identity = scope.identity;
    void act('Selecting report file.', async () => {
      const filePath = await pickFile({ kind: 'manual-report' });
      if (!filePath || attempt !== scopeVersion) return false;
      setNotice('Importing report.');
      const result = await request('importManualReport', { ...identity, reportKind: configuration.reportKind, filePath });
      if (attempt === scopeVersion) {
        adopt(result, result.latestReportId);
        draw();
      }
      if (onChanged) void Promise.resolve().then(() => onChanged(identity)).catch(() => {});
      return true;
    }, 'Report imported and set current.');
  }

  function startRename() {
    const dialog = find('[data-event-report-dialog]');
    const report = activeReport();
    if (!dialog || dialog.open || !report) return;
    const attempt = scopeVersion;
    const identity = scope.identity;
    dialog.innerHTML = '<header><h3 id="event-report-dialog-title">Rename report</h3></header>' +
      reportRenameForm(button('cancel', 'Cancel', ''));
    dialog.showModal();
    connectReportRename(dialog, {
      title: report.title || styleLabel(record, report),
      run: act,
      errorText,
      async save(title) {
        const result = await request(configuration.rename, { ...identity, reportId: report.id, title });
        if (attempt === scopeVersion) {
          adopt(result, report.id, selectedFile);
          dialog.close();
          draw();
          find('[data-event-report-action="rename-report"]')?.focus();
        }
        if (onChanged) void Promise.resolve().then(() => onChanged(identity)).catch(() => {});
      },
    });
  }

  function confirmDelete(id = selectedId) {
    const dialog = find('[data-event-report-dialog]');
    const report = record?.reports.find(item => item.id === id);
    if (!dialog || dialog.open || !report) return;
    const attempt = scopeVersion;
    const details = [report.reportIdentifier, date(report.createdAt)].filter(Boolean).join(' · ');
    dialog.innerHTML = '<header><h3 id="event-report-dialog-title">Delete this report?</h3></header>' +
      '<form class="dossier-dialog-form" data-event-report-delete>' +
      '<p><strong>' + escape(report.title || styleLabel(record, report)) + '</strong>' +
      (details ? '<br>' + escape(details) : '') + '</p>' +
      '<p>This permanently deletes this revision and its files. Other revisions, gallery artwork and copies filed in Government Records stay available.</p>' +
      '<footer class="dossier-dialog-actions">' + button('cancel', 'Cancel', '', '', ' autofocus') +
      '<button type="submit" class="dossier-button dossier-delete">' + icon('trash') + '<span>Delete report</span></button></footer></form>';
    dialog.querySelector('form').addEventListener('submit', event => {
      event.preventDefault();
      event.stopPropagation();
      if (!dialog.open || busy || attempt !== scopeVersion || !record.reports.includes(report)) return;
      const identity = scope.identity;
      const options = { ...identity, reportId: report.id, confirmDeletion: true };
      dialog.close();
      void act('Deleting report.', async () => {
        const result = await request(configuration.remove, options);
        if (attempt === scopeVersion) {
          adopt(result, selectedId, selectedFile);
          draw();
          (find('[data-event-report-id][aria-pressed="true"]') || find('[data-event-report-action="back"]'))?.focus();
        }
        if (onChanged) void Promise.resolve().then(() => onChanged(identity)).catch(() => {});
      }, 'Report deleted.');
    });
    dialog.showModal();
  }

  function submit(event) {
    if (!event.target.matches('[data-event-report-generation]')) return;
    event.preventDefault();
    event.stopPropagation();
    const form = Object.fromEntries(new FormData(event.target));
    const { template, provider, artworkId, classification, overrideClassification, sourceReportId,
      theme, biosphere, reportTheme, reportStyle } = form;
    if (busy || (!mayGenerate() && !(sourceReportId && configuration.illustrateArchived))) return;
    const navalRoles = !sourceReportId && record.navalRoleGroups?.length ? navalRolesFromForm(record.navalRoleGroups, form) : null;
    if (!sourceReportId) generationDraft = navalRoles ? { ...form, navalRoles } : form;
    const identity = scope.identity;
    const writing = sourceReportId ? { sourceReportId } : { template, provider };
    const options = { ...identity, ...writing, confirmRegeneration: record.reports.length > 0 };
    if (theme) options.theme = theme;
    if (biosphere) options.biosphere = biosphere;
    if (reportTheme) options.reportTheme = reportTheme;
    if (reportStyle) options.reportStyle = reportStyle;
    if (navalRoles) options.navalRoles = navalRoles;
    if (artworkId) options.artworkId = artworkId;
    if (overrideClassification) options.classification = classification.trim();
    const attempt = scopeVersion;
    find('[data-event-report-dialog]').close();
    void act('Generating ' + subject() + ' report.', async () => {
      const result = await request(configuration.generate, options);
      if (attempt === scopeVersion) {
        generationDraft = undefined;
        adopt(result, result.latestReportId);
        draw();
      }
      if (onChanged) void Promise.resolve().then(() => onChanged(identity)).catch(() => {});
      return true;
    }, sourceReportId ? 'Illustrated revision saved and set current.' : 'Report generated and set current.');
  }

  function print() {
    const file = activeFile();
    const documentPdf = pdf;
    if (!documentPdf || !file || typeof printPdf !== 'function') return;
    if (documentPdf.numPages > 40) {
      setNotice('Open this PDF externally to print more than 40 pages.', true);
      return;
    }
    const fileRequest = payload(file);
    const attempt = scopeVersion;
    void act('Preparing report for printing.', async () => {
      const stack = document.createElement('div');
      stack.className = 'dossier-print-pages';
      try {
        for (let number = 1; number <= documentPdf.numPages; number += 1) {
          const page = await documentPdf.getPage(number);
          if (attempt !== scopeVersion) return false;
          const section = document.createElement('section');
          section.className = 'dossier-print-page';
          const canvas = document.createElement('canvas');
          await drawPage(page, canvas, 1, { print: true }).promise;
          section.append(canvas);
          stack.append(section);
        }
        if (attempt !== scopeVersion) return false;
        document.body.append(stack);
        document.body.classList.add('dossier-printing');
        await new Promise(resolve => requestAnimationFrame(resolve));
        return await printPdf(fileRequest);
      } finally {
        stack.remove();
        document.body.classList.remove('dossier-printing');
      }
    });
  }

  function setPage(number) {
    if (!pdf || !Number.isFinite(number)) return;
    pageNumber = Math.max(1, Math.min(pdf.numPages, Math.round(number)));
    refreshTools();
    find('[data-event-report-viewport]').scrollTo(0, 0);
    void renderPage();
  }

  function setZoom(multiplier) {
    zoom = multiplier === null ? null : Math.min(3.5, Math.max(0.35, currentScale * multiplier));
    refreshTools();
    void renderPage();
  }

  function expand() {
    const documentPane = find('[data-event-report-document]');
    const enabled = documentPane.classList.toggle('is-expanded');
    const toggle = find('[data-event-report-action="expand"]');
    const name = enabled ? 'Exit full screen' : 'Full screen';
    toggle.setAttribute('aria-label', name);
    toggle.title = name;
    toggle.setAttribute('aria-pressed', String(enabled));
    if (enabled) find('[data-event-report-viewport]').focus();
    else toggle.focus();
  }

  function click(event) {
    const action = event.target.closest('[data-event-report-action]')?.dataset.eventReportAction;
    if (action === 'back') {
      onBack?.(scope.identity);
      return;
    }
    if (busy) return;
    const deletion = event.target.closest('[data-event-report-delete-id]');
    if (deletion) {
      confirmDelete(deletion.dataset.eventReportDeleteId);
      return;
    }
    const older = event.target.closest('[data-event-report-id]');
    if (older && older.dataset.eventReportId !== selectedId) {
      const id = older.dataset.eventReportId;
      selectedId = id;
      selectFile(activeReport());
      draw();
      find('[data-event-report-id][aria-pressed="true"]')?.focus();
      return;
    }
    switch (action) {
      case 'system': {
        const target = configuration.target(record);
        if (['colony', 'academy', 'sector'].includes(subject())) onOpenSystem?.(target.systemId, target.bodyId);
        else onOpenSystem?.(target.systemId);
        break;
      }
      case 'artwork': {
        const gallery = configuration.artwork(scope.identity);
        if (gallery) onOpenArtwork?.(...gallery, { reportId: selectedId });
        break;
      }
      case 'retry': setNotice(); draw(); void load(); break;
      case 'generate': startDialog(); break;
      case 'write-report': startReportEditor(); break;
      case 'edit-report': if (activeReport()) startReportEditor(activeReport()); break;
      case 'import-report': importReport(); break;
      case 'file-report':
        if (activeReport()) void act('Filing report revision.', () =>
          request('keepHistoricalRecord', { ...scope.identity, reportKind: configuration.reportKind, reportId: selectedId }),
        'This revision is filed in Government Records.');
        break;
      case 'rename-report': startRename(); break;
      case 'delete-report': confirmDelete(); break;
      case 'cancel': find('[data-event-report-dialog]').close(); break;
      case 'export': {
        const file = activeFile();
        if (file && saveFile) void act('Selecting export location.', () => saveFile(payload(file)), 'Report exported.');
        break;
      }
      case 'external': {
        const file = activeFile();
        if (file && openExternal) void act('Opening PDF.', () => openExternal(payload(file)));
        break;
      }
      case 'print': print(); break;
      case 'previous': setPage(pageNumber - 1); break;
      case 'next': setPage(pageNumber + 1); break;
      case 'zoom-out': setZoom(0.8); break;
      case 'zoom-in': setZoom(1.25); break;
      case 'zoom-fit': setZoom(null); break;
      case 'expand': expand(); break;
    }
  }

  function change(event) {
    if (busy) return;
    if (event.target.matches('#event-report-format')) {
      selectFile(activeReport(), event.target.value);
      draw();
      find('#event-report-format')?.focus();
    }
    if (event.target.matches('[data-event-report-page]')) setPage(event.target.valueAsNumber);
    if (event.target.matches('[data-event-report-generation] [name="provider"]')) {
      find('[data-event-report-provider-note]').hidden = event.target.value !== 'openai';
    }
    if (event.target.matches('[data-event-report-generation] [name="overrideClassification"]')) {
      const field = find('[data-event-report-classification]');
      field.hidden = !event.target.checked;
      field.querySelector('input').disabled = !event.target.checked;
    }
    if (event.target.matches('[data-event-report-generation] [name="template"]')) {
      const field = find('[data-event-report-classification] input');
      if (field.disabled) field.value = defaultClassification(record, event.target.value);
    }
  }

  function mount(element, { revision = null, reportId = null, draftArtworkId = null, ...options } = {}) {
    const identity = configuration.identity(options);
    const key = JSON.stringify(identity);
    if (element === container && scope?.key === key && scope.revision === revision && scope.reportId === reportId) return;
    const sameRecord = scope?.key === key;
    const preserveId = sameRecord && scope.reportId === reportId ? selectedId : reportId;
    const preserveFile = sameRecord && scope.reportId === reportId ? selectedFile : null;
    const preserveDraft = sameRecord ? generationDraft : undefined;
    unmount();
    scope = { identity, key, revision, reportId, draftArtworkId };
    container = element;
    selectedId = preserveId;
    selectedFile = preserveFile;
    generationDraft = preserveDraft;
    listeners = new AbortController();
    const config = { signal: listeners.signal };
    container.addEventListener('click', click, config);
    container.addEventListener('change', change, config);
    container.addEventListener('submit', submit, config);
    container.addEventListener('keydown', event => {
      if (event.key === 'Escape' && find('[data-event-report-document].is-expanded')) expand();
    }, config);
    draw();
    void load();
  }

  function unmount() {
    scopeVersion += 1;
    clearPreview();
    listeners?.abort();
    container?.removeAttribute('aria-busy');
    find('[data-event-report-dialog]')?.close();
    container = record = scope = selectedId = selectedFile = null;
    generationDraft = undefined;
    notice = '';
    busy = failed = false;
  }

  return { mount, unmount };
}
