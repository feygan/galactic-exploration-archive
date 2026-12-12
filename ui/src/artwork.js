import { showArtworkManagementDialog } from './artwork-management.js';
import { navalRoleFields, navalRoleLabels, normaliseNavalRoles } from './naval-role-fields.js';

const escape = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);

const localDate = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeStyle: 'short' });
const gameDate = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const sizes = [
  ['1536x1024', 'Landscape · 1536 × 1024'], ['1024x1024', 'Square · 1024 × 1024'],
  ['1024x1536', 'Portrait · 1024 × 1536'], ['auto', 'Automatic'],
];
const qualities = [['low', 'Low'], ['medium', 'Medium'], ['high', 'High'], ['auto', 'Automatic']];
const reportSourceLabels = { event: 'Event record', fleet: 'Fleet snapshot', ship: 'Ship snapshot', colony: 'Colony snapshot',
  'ship-class': 'Class design', commander: 'Commander record', academy: 'Academy record', sector: 'Sector snapshot', terraforming: 'Terraforming plan' };
const snapshotSources = new Set(['fleet', 'ship', 'colony', 'ship-class', 'commander', 'academy', 'sector', 'system', 'star']);
const shipGalleries = new Set(['ship', 'ship-class']);
const galleryLabels = { 'ship-class': 'ship class', commander: 'commander' };
const icons = {
  back: '<path d="M19 12H5m5-5-5 5 5 5"/>',
  image: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9" r="1.4"/><path d="m4 17 5-5 4 4 2-2 5 5"/>',
  system: '<circle cx="12" cy="12" r="7"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4"/>',
  upload: '<path d="M12 16V4m-4 4 4-4 4 4M4 15v5h16v-5"/>',
  download: '<path d="M12 4v12m-4-4 4 4 4-4M4 16v4h16v-4"/>',
  external: '<path d="M13 4h7v7m0-7-9 9m6-1v8H4V7h8"/>',
  rename: '<path d="m14 6 4 4M4 20l4.5-1 11-11a2.8 2.8 0 0 0-4-4l-11 11L4 20Z"/>',
  trash: '<path d="M4 7h16m-14 0 1 13h10l1-13M9 7V4h6v3m-5 3v7m4-7v7"/>',
  generate: '<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5Z"/>',
};

function icon(name, size = 16) {
  return '<svg viewBox="0 0 24 24" width="' + size + '" height="' + size + '" fill="none" stroke="currentColor" ' +
    'stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + icons[name] + '</svg>';
}

function action(name, title, symbol, classes = '') {
  return '<button type="button" class="dossier-button ' + classes + '" data-record-artwork-action="' + name + '">' +
    (symbol ? icon(symbol) : '') + '<span>' + title + '</span></button>';
}

function date(value, inGame = false) {
  if (!value) return '';
  const parsed = new Date(String(value).length === 10 ? value + 'T00:00:00Z' : value);
  return Number.isFinite(parsed.getTime()) ? (inGame ? gameDate : localDate).format(parsed) : String(value);
}

function options(values, current) {
  return values.map(([value, label]) => '<option value="' + escape(value) + '"' +
    (value === current ? ' selected' : '') + '>' + escape(label) + '</option>').join('');
}

function selectField(name, label, choices, current) {
  return '<label>' + label + '<select name="' + name + '">' +
    options(choices, current) + '</select></label>';
}

function styleLabel(record) {
  return record.visualStyles?.length || shipGalleries.has(record.targetKind) ? 'Artwork type' : 'Visual style';
}

function themeLabel(record) {
  if (shipGalleries.has(record.targetKind)) return 'Finish theme';
  return record.targetKind === 'colony' ? 'Settlement theme' : 'Visual theme';
}

function usesDesignPlate(record, style) {
  return (record.designPlateStyles ?? ['ship-schematic']).includes(style);
}

function errorText(error) {
  return String(error?.message || 'The artwork action could not be completed.')
    .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

function overview(record) {
  const type = { system: 'System artwork', star: 'Star artwork', event: 'Event artwork', fleet: 'Fleet artwork',
    ship: 'Ship artwork', 'ship-class': 'Class artwork', colony: 'Colony artwork', commander: 'Commander artwork',
    academy: 'Academy artwork', sector: 'Sector artwork', terraforming: 'Terraforming artwork' }[record.targetKind];
  const when = date(record.gameDate, true);
  const location = ['colony', 'academy', 'sector'].includes(record.targetKind) ? record.bodyName || record.systemName : record.systemName;
  const summary = record.summary || (record.targetKind === 'colony' ? record.colonyType : '');
  const system = record.targetKind !== 'system' && Number.isSafeInteger(record.systemId) ?
    action('system', escape(location || 'Open system'), 'system') : '';
  return '<section class="dossier-banner record-artwork-banner" aria-labelledby="record-artwork-title">' +
    '<div class="dossier-banner-content"><div class="dossier-breadcrumb">' + type +
    (when ? ' <span aria-hidden="true">/</span> ' + escape(when) : '') + '</div>' +
    '<h2 id="record-artwork-title">' + escape(record.title) + '</h2>' +
    (summary ? '<p>' + escape(summary) + '</p>' : '') + '</div>' + system + '</section>';
}

function artworkList(record, entry) {
  return '<aside class="dossier-artwork-side record-artwork-list" aria-labelledby="record-artwork-list-title"><header>' +
    '<h3 id="record-artwork-list-title">Linked artwork</h3>' + action('import', 'Import image', 'upload') + '</header>' +
    (record.artwork.length ?
      '<div class="dossier-artwork-list">' + record.artwork.map(item => {
        const name = escape(item.title ?? item.name);
        const remove = 'Delete artwork · ' + name + (item.createdAt ? ' · ' + escape(date(item.createdAt)) : '');
        return '<div class="dossier-entry"><button type="button" data-record-artwork-id="' + escape(item.id) +
          '" aria-pressed="' + (entry?.id === item.id) + '"><span><strong>' + name + '</strong><small>' +
          (item.id === record.classStandardArtworkId ? 'Class standard · ' : '') +
          escape(item.model || 'Imported image') + (item.createdAt ? ' · ' + escape(date(item.createdAt)) : '') +
          '</small></span></button><button type="button" class="dossier-entry-delete" data-record-artwork-delete-id="' +
          escape(item.id) + '" title="' + remove + '" aria-label="' + remove + '">' + icon('trash') + '</button></div>';
      }).join('') + '</div>' : '') + '</aside>';
}

function governorLocation(portrait) {
  const setting = portrait?.governorSetting;
  return [...new Set([setting?.colonyName, setting?.bodyName, setting?.systemName].filter(Boolean))].join(' · ');
}

function governorContextText(portrait) {
  const location = governorLocation(portrait);
  const reference = portrait?.colonyReference?.artworkName;
  return [location && 'Governor setting · ' + location, reference && 'Colony artwork reference · ' + reference]
    .filter(Boolean).join(' | ');
}

function fictionalPresentation(portrait) {
  const appearance = portrait?.appearance;
  const label = { male: 'Male', female: 'Female' }[appearance?.presentation];
  const basis = { name: 'Name cue', fallback: '50/50 selection' }[appearance?.basis];
  return label ? [label, basis].filter(Boolean).join(' · ') : '';
}

function commanderReferenceText(portrait) {
  const image = portrait?.colonyReference?.artworkName;
  if (image) return ' Include the saved colony image “' + escape(image) + '” as an environmental reference.';
  if (!portrait || portrait.governorSetting) return ' When available, include an image from the governed colony as an environmental reference.';
  return '';
}

function artworkDisplay(record, entry, canUseInReport) {
  if (!entry) return '<section class="dossier-artwork-preview"><div class="dossier-empty">' + icon('image', 30) +
    '<h3>' + (record.classStandard && record.targetKind === 'ship' ? 'No individual ship artwork' : 'No artwork linked') +
    '</h3><p>Import an image or prepare an illustration prompt for this record.</p></div></section>';
  const settings = entry.settings || {};
  const style = settings.styleLabel ?? record.styles?.find(item => item.id === settings.style)?.label ??
    record.legacyArtworkTypeLabels?.[settings.style];
  const visualStyle = settings.visualStyleLabel ?? record.visualStyles?.find(item => item.id === settings.visualStyle)?.label;
  const theme = settings.themeLabel ?? record.themes?.find(item => item.id === settings.theme)?.label;
  const navalRoles = navalRoleLabels(settings.navalRoles, record.navalRoleGroups, settings.navalRoleLabels).join(' · ');
  const biosphere = settings.biosphereLabel ?? record.biospheres?.find(item => item.id === settings.biosphere)?.label;
  const portrait = record.targetKind === 'commander' ? settings.portrait : null;
  const age = Number.isFinite(portrait?.ageYears) ? portrait.ageYears + ' years' : '';
  const dimensions = Number.isFinite(settings.width) && Number.isFinite(settings.height) ?
    settings.width + ' × ' + settings.height : '';
  const scenario = settings.terraformingScenario;
  const metadata = [
    ['Method', entry.model ? 'OpenAI' : 'Imported image'], ['Model', entry.model], ['Created', date(entry.createdAt)],
    [styleLabel(record), style], ['Hull role', settings.hullDesign?.roleName], ['Visual style', visualStyle],
    ['Ship roles', navalRoles], [themeLabel(record), theme], ['Biosphere treatment', biosphere],
    ['Portrait age', age], ['Fictional presentation', fictionalPresentation(portrait)],
    ['Colony setting', governorLocation(portrait)], ['Colony artwork reference', portrait?.colonyReference?.artworkName],
    ['World artwork reference', settings.bodyArtworkReference?.title],
    ['Target colony cost', Number.isFinite(scenario?.targetCost) ? String(scenario.targetCost) : ''],
    ['Target water coverage', Number.isFinite(scenario?.targetHydro) ? scenario.targetHydro + '%' : ''],
    ['Ideal final temperature', Number.isFinite(scenario?.targetTemperatureC) ? scenario.targetTemperatureC + ' °C' : ''],
    ['Planned ground facilities', Number.isInteger(scenario?.plannedGroundFacilities) ? String(scenario.plannedGroundFacilities) : ''],
    ['Orbital planning basis', settings.terraformingOrbit?.label],
    ['Orbital reference point', settings.terraformingOrbit?.selectedPosition],
    ['Source report', settings.sourceReportTitle], ['Dimensions', dimensions], ['Requested size', settings.size], ['Quality', settings.quality],
  ].filter(([, value]) => value).map(([key, value]) =>
    '<div><dt>' + escape(key) + '</dt><dd>' + escape(value) + '</dd></div>').join('');
  return '<section class="dossier-artwork-preview" aria-label="Selected artwork">' +
    '<div class="dossier-artwork-stage record-artwork-stage" data-record-artwork-preview><p role="status">Loading image.</p></div>' +
    '<div class="dossier-artwork-meta"><h3>' + escape(entry.title ?? entry.name) + '</h3><dl>' + metadata + '</dl>' +
    (entry.prompt ? '<details><summary>Saved prompt</summary><p class="record-artwork-prompt-text">' + escape(entry.prompt) + '</p></details>' : '') +
    savedReferences(settings.classReferences) +
    artworkStandard(record, entry) +
    '<div class="dossier-artwork-actions">' +
    (canUseInReport ? action('use-in-report', 'Use in ' + (galleryLabels[record.targetKind] ?? record.targetKind) + ' report', 'image', 'dossier-primary') : '') +
    action('export', 'Export image', 'download') +
    action('external', 'Open externally', 'external') +
    action('rename', 'Rename artwork', 'rename') +
    action('delete', 'Delete artwork', 'trash', 'dossier-delete') +
    (entry.prompt && record.canPrepareArtwork !== false ? action('reuse', 'Reuse prompt', 'generate') : '') + '</div></div></section>';
}

function artworkStandard(record, entry) {
  if (!shipGalleries.has(record.targetKind) || !Number.isSafeInteger(record.classId)) return '';
  const savedClass = entry.shipArtworkTarget?.classId;
  if (savedClass != null && savedClass !== record.classId) return '';
  return '<label class="check-line"><input type="checkbox" data-class-artwork-standard' +
    (record.classStandardArtworkId === entry.id ? ' checked' : '') + '> Use as class standard</label>';
}

function classStandardPanel(record) {
  const standard = record.targetKind === 'ship' ? record.classStandard : null;
  if (!standard) return '';
  return '<details class="record-class-standard"' + (record.artwork.length ? '' : ' open') +
    '><summary>Class standard artwork</summary><p>' +
    escape(standard.title ?? standard.name) + '</p><div data-class-standard-preview></div>' +
    action('delete-standard', 'Delete class standard artwork', 'trash', 'dossier-delete') + '</details>';
}

function savedReferences(references) {
  if (!references?.length) return '';
  return '<details><summary>Class references used</summary><ul>' + references.map(reference =>
    '<li>' + escape(reference.className) + ' · ' + escape(reference.artworkName || 'No reference') +
    (reference.legacy ? ' (matched from older artwork)' : '') + '</li>').join('') +
    '</ul></details>';
}

function classReferencesReady(record, draft) {
  return !Array.isArray(record.classReferences) || (record.classReferencesSourceReportId ?? null) === draft.sourceReportId;
}

function classReferencesCount(record) {
  return record.classReferences?.filter(reference => reference.artworkId).length ?? 0;
}

function classReferenceLimitExceeded(record) {
  return Number.isSafeInteger(record.classReferencesLimit) && classReferencesCount(record) > record.classReferencesLimit;
}

function classReferencesMarkup(record, draft) {
  if (!Array.isArray(record.classReferences)) return '';
  if (!classReferencesReady(record, draft)) return '<p class="dossier-muted" role="status">Loading class references.</p>';
  if (!record.classReferences.length) return '<p class="dossier-muted">This source has no recorded ship classes.</p>';
  const exceeded = classReferenceLimitExceeded(record);
  return '<h4>Ship class references</h4>' + (exceeded ? '<p role="status">This fleet has ' +
    escape(classReferencesCount(record)) + ' class references. The image service can use up to ' +
    escape(record.classReferencesLimit) + ' per image. Open a smaller fleet or select a report with fewer classes.</p>' : '') +
    '<div class="dossier-artwork-fields">' +
    record.classReferences.map(reference => {
      const count = Number.isFinite(reference.count) ? reference.count + (reference.count === 1 ? ' ship' : ' ships') : '';
      const name = escape([reference.className, count].filter(Boolean).join(' · '));
      const selected = draft.referenceArtworkIds[reference.classId] ?? reference.artworkId;
      const candidates = reference.candidates ?? [];
      if (Number.isSafeInteger(reference.classId) && candidates.length > 1) {
        return '<label>' + name + '<select name="referenceArtworkId" data-fleet-reference-class="' +
          escape(reference.classId) + '">' + options(candidates.map(item => [item.artworkId,
          [item.artworkName, item.classStandard ? 'Class standard' : item.shipName,
            item.legacy ? 'Matched from older artwork' : ''].filter(Boolean).join(' · ')]),
          selected) + '</select></label>';
      }
      return '<div><strong>' + name + '</strong><p class="dossier-muted">' +
        escape(reference.artworkName || 'No saved class reference') +
        (reference.classStandard ? ' (class standard)' : reference.legacy ? ' (matched from older artwork)' : '') + '</p></div>';
    }).join('') + '</div>';
}

function studio(record, draft) {
  if (record.canPrepareArtwork === false) {
    const message = record.targetKind === 'terraforming' ?
      'Return to Terraforming and calculate a plan to prepare a new illustration.' :
      'A new illustration needs a current snapshot or a saved report.';
    return '<section class="dossier-artwork-studio record-artwork-studio">' +
      '<h3>Artwork source unavailable</h3><p class="dossier-muted">' + message + '</p></section>';
  }
  const model = record.providers?.openai;
  const ready = model?.available && model.imageModel;
  const reports = record.reportSources ?? [];
  const liveSources = snapshotSources.has(record.targetKind) && record.currentSnapshot === false ? [] :
    [['', reportSourceLabels[record.targetKind] ?? 'Record']];
  const source = reports.length ? '<label>Illustration source<select name="sourceReportId">' +
    options([...liveSources, ...reports.map(report => [report.id, report.title])], draft.sourceReportId ?? '') + '</select></label>' : '';
  const context = generationContext(record.targetKind, draft.sourceReportId);
  const style = selectField('style', styleLabel(record), record.styles.map(item => [item.id, item.label]), draft.style);
  const visualStyle = record.visualStyles?.length ? selectField('visualStyle', 'Visual style',
    record.visualStyles.map(item => [item.id, item.label]), draft.visualStyle) : '';
  const navalRoles = navalRoleFields(record.navalRoleGroups, draft.navalRoles);
  const theme = !navalRoles && record.themes?.length ? selectField('theme', themeLabel(record),
    record.themes.map(item => [item.id, item.label]), draft.theme) : '';
  const biosphere = record.biospheres?.length ? selectField('biosphere', 'Biosphere treatment',
    record.biospheres.map(item => [item.id, item.label]), draft.biosphere) : '';
  const imageSettings = selectField('size', 'Image size', sizes, draft.size) + selectField('quality', 'Quality', qualities, draft.quality);
  const hasPresets = visualStyle || theme;
  const fields = hasPresets ? '<div class="dossier-artwork-fields record-artwork-presets">' +
    style + visualStyle + theme + biosphere + '</div>' : '';
  const governorContext = record.targetKind === 'commander' ? governorContextText(draft.portrait) : '';
  return '<section class="dossier-artwork-studio record-artwork-studio" aria-labelledby="record-artwork-studio-title">' +
    '<h3 id="record-artwork-studio-title">' + icon('generate') + ' Prepare artwork</h3>' +
    '<form class="dossier-artwork-form" data-record-artwork-form>' +
    fields + (navalRoles ? '<div class="dossier-artwork-fields record-artwork-presets">' + navalRoles + '</div>' : '') +
    '<div class="dossier-artwork-fields">' + (hasPresets ? '' : style) + imageSettings + '</div>' + source +
    (record.targetKind === 'commander' ? '<p class="dossier-muted" role="status" data-governor-artwork-context' +
      (governorContext ? '' : ' hidden') + '>' + escape(governorContext) + '</p>' : '') +
    (record.targetKind === 'fleet' ? '<section data-fleet-class-references>' + classReferencesMarkup(record, draft) + '</section>' : '') +
    (record.targetKind === 'colony' ? '<p class="dossier-muted" data-survey-biosphere-summary' +
      (record.surveyBiosphereSummary ? '' : ' hidden') + '>' + escape(record.surveyBiosphereSummary) + '</p>' : '') +
    (shipGalleries.has(record.targetKind) ? '<p class="dossier-muted">' +
      (navalRoles ? 'Visual style shapes the hull. Ship roles guide which parts of the design to emphasise.' :
        'Visual style shapes the hull. Finish theme sets the surface details.') + '</p>' +
      '<p class="dossier-muted" data-ship-schematic-note' + (usesDesignPlate(record, draft.style) ? '' : ' hidden') +
      '>The Archive adds recorded class figures and component names to the generated drawing.</p>' : '') +
    '<label>Image prompt<textarea name="prompt" rows="7" maxlength="4000" required>' + escape(draft.prompt) + '</textarea></label>' +
    '<div class="dossier-artwork-actions">' + action('prepare', 'Load prepared prompt', 'generate') +
    (ready ? '<button type="submit" class="dossier-button dossier-primary"' +
      (record.targetKind === 'fleet' && (!classReferencesReady(record, draft) || classReferenceLimitExceeded(record)) ? ' disabled' : '') +
      '>' + icon('generate') + ' Generate image</button>' : '') + '</div>' +
    '<p class="dossier-muted">' + (visualStyle ? 'Visual styles use photorealistic rendering. ' : '') +
    (ready ? 'Generation sends this prompt' + context + ' to ' + escape(model.imageModel) + '.' :
      'Enable OpenAI and save an image model in Settings to generate artwork. Image imports and prepared prompts work offline.') +
    '</p></form></section>';
}

function generationContext(kind, reportId) {
  if (kind === 'event') return ' with the selected event evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'fleet') return ' with the synced fleet evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'ship') return ' with the synced ship and class evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'ship-class') return ' with the class design evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'commander') return ' with the selected career evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'colony') return ' with the selected colony type and facility evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'academy') return ' with the academy’s location and role' + (reportId ? ' and report passage' : '');
  if (kind === 'sector') return ' with the selected headquarters, systems and colony evidence' + (reportId ? ' and report passage' : '');
  if (kind === 'terraforming') return ' with the calculated plan and recorded world conditions';
  if (kind === 'star' || kind === 'system') {
    return reportId ? ' with the selected catalogue details and report passage' : ' with the current catalogue details';
  }
  return '';
}

function approvedImageUrl(value) {
  const url = new URL(value, location.href);
  if (url.protocol !== location.protocol || url.host !== location.host || !url.pathname.startsWith('/artifacts/')) {
    throw new Error('The archive could not verify the artwork preview location.');
  }
  return url.href;
}

export function createArtworkView({ request, pickFile, previewFile, saveFile, openExternal, onBack, onOpenSystem, onUseInReport }) {
  let container, scope, album, draft, selectedId, listeners, notice, noticeError, working;
  let scopeVersion = 0;
  let previewVersion = 0;
  let promptVersion = 0;
  let portraitVersion = 0;
  let classReferenceVersion = 0;
  let creativeSourceVersion = 0;
  const find = selector => container?.querySelector(selector);
  const selected = () => album?.artwork.find(item => item.id === selectedId);
  const target = () => ({ targetKind: scope.targetKind, targetId: scope.targetId });
  const requestTarget = () => scope.targetKind === 'terraforming' ? { ...target(), scenario: scope.scenario } : target();
  const freshDraft = () => ({ style: '', visualStyle: null, theme: null, biosphere: null, navalRoles: null,
    size: '1536x1024', quality: 'medium', prompt: '', previousArtworkId: null,
    sourceReportId: undefined, preparedPrompt: null, portrait: null,
    referenceArtworkIds: {}, explicitTheme: false, explicitBiosphere: false });

  function setPortraitContext(portrait) {
    draft.portrait = portrait ?? null;
    const region = find('[data-governor-artwork-context]');
    if (!region) return;
    const context = governorContextText(draft.portrait);
    region.textContent = context;
    region.hidden = !context;
  }

  function referenceOptions() {
    if (scope.targetKind !== 'fleet' || !Array.isArray(album.classReferences) || !classReferencesReady(album, draft)) return {};
    const choices = {};
    for (const reference of album.classReferences ?? []) {
      const selected = draft.referenceArtworkIds[reference.classId] ?? reference.artworkId;
      if (Number.isSafeInteger(reference.classId) && selected) choices[reference.classId] = selected;
    }
    return { referenceArtworkIds: choices };
  }

  function showClassReferences() {
    const region = find('[data-fleet-class-references]');
    if (!region) return;
    const activeClass = region.contains(document.activeElement) ? document.activeElement.dataset.fleetReferenceClass : null;
    region.innerHTML = classReferencesMarkup(album, draft);
    if (activeClass) region.querySelector('[data-fleet-reference-class="' + activeClass + '"]')?.focus();
    const submit = find('[data-record-artwork-form] button[type="submit"]');
    if (submit) submit.disabled = !classReferencesReady(album, draft) || classReferenceLimitExceeded(album);
  }

  function adoptClassReferences(result) {
    if (!album || !Array.isArray(result.classReferences) || (result.classReferencesSourceReportId ?? null) !== draft.sourceReportId) return;
    album.classReferences = result.classReferences;
    album.classReferencesSourceReportId = result.classReferencesSourceReportId;
    album.classReferencesLimit = result.classReferencesLimit ?? album.classReferencesLimit;
    showClassReferences();
  }

  function refreshClassReferences() {
    if (scope.targetKind !== 'fleet' || !Array.isArray(album.classReferences)) return;
    const attempt = scopeVersion;
    const version = ++classReferenceVersion;
    const sourceReportId = draft.sourceReportId;
    const current = () => attempt === scopeVersion && version === classReferenceVersion && sourceReportId === draft.sourceReportId;
    showClassReferences();
    void request('recordArtwork', { ...target(), sourceReportId }).then(result => {
      if (current()) adoptClassReferences(result);
    }).catch(error => {
      if (current()) feedback(errorText(error), true);
    });
  }

  async function refreshColonyCreativeOptions() {
    const scopeAttempt = scopeVersion;
    const version = ++creativeSourceVersion;
    const sourceReportId = draft.sourceReportId;
    const prepareAgain = !draft.prompt || draft.prompt === draft.preparedPrompt;
    await act('Reading illustration source.', async () => {
      const refreshed = await request('recordArtwork', { ...target(), sourceReportId });
      if (scopeAttempt !== scopeVersion || version !== creativeSourceVersion || sourceReportId !== draft.sourceReportId) return false;
      const theme = draft.explicitTheme ? draft.theme : refreshed.defaultTheme;
      const biosphere = draft.explicitBiosphere ? draft.biosphere : refreshed.defaultBiosphere;
      adopt(refreshed);
      draft.theme = theme;
      draft.biosphere = biosphere;
      draw();
      find('[name="sourceReportId"]')?.focus();
      if (prepareAgain && (!draft.prompt || draft.prompt === draft.preparedPrompt)) prompt({ focus: false });
      return true;
    });
  }

  function feedback(message = '', failed = false) {
    notice = message;
    noticeError = failed;
    const node = find('[data-record-artwork-feedback]');
    if (!node) return;
    node.textContent = message;
    node.hidden = !message;
    node.classList.toggle('is-error', failed);
  }

  function adopt(result, newest = false) {
    const references = album && classReferencesReady(album, draft) ? album.classReferences : null;
    const referenceSource = album?.classReferencesSourceReportId;
    album = result;
    if (draft.sourceReportId === undefined) {
      const preferSnapshot = snapshotSources.has(album.targetKind) && album.currentSnapshot !== false && scope.sourceReportId == null;
      draft.sourceReportId = preferSnapshot ? null : album.sourceReport?.id ?? null;
    }
    if (snapshotSources.has(album.targetKind) && album.currentSnapshot === false &&
        !album.reportSources?.some(report => report.id === draft.sourceReportId)) {
      draft.sourceReportId = album.sourceReport?.id ?? null;
    }
    if (album.targetKind === 'fleet' && references && (referenceSource ?? null) === draft.sourceReportId && !classReferencesReady(album, draft)) {
      album.classReferences = references;
      album.classReferencesSourceReportId = referenceSource;
    }
    if (!album.styles.some(style => style.id === draft.style)) draft.style = album.defaultStyle;
    if (!album.visualStyles?.some(style => style.id === draft.visualStyle)) draft.visualStyle = album.defaultVisualStyle ?? null;
    draft.navalRoles = album.navalRoleGroups?.length ? normaliseNavalRoles(album.navalRoleGroups, draft.navalRoles) : null;
    if (draft.navalRoles) draft.theme = null;
    else if (!album.themes?.some(theme => theme.id === draft.theme)) draft.theme = album.defaultTheme ?? null;
    if (!album.biospheres?.some(option => option.id === draft.biosphere)) draft.biosphere = album.defaultBiosphere ?? null;
    if (newest || !selected()) selectedId = album.artwork[0]?.id ?? null;
  }

  function draw() {
    previewVersion += 1;
    const backTo = { 'event-report': 'event report', 'fleet-report': 'fleet report', 'ship-report': 'ship report',
      'colony-report': 'colony report', 'ship-class-report': 'ship class report', 'commander-report': 'commander report',
      'academy-report': 'academy dossier', 'sector-report': 'sector report', sectors: 'sectors', search: 'search results' }[scope.returnPage] ??
      (scope.targetKind === 'star' && scope.returnPage === 'stellar-report' ? 'star report' : galleryLabels[scope.targetKind] ?? scope.targetKind);
    const back = action('back', 'Back to ' + backTo, 'back', 'dossier-quiet');
    const head = '<div class="dossier-page record-artwork-page"><header class="dossier-shell-top">' + back + '</header>';
    if (!album) {
      container.innerHTML = head + '<section class="dossier-empty"><p role="status">' +
        escape(notice || 'Loading artwork.') + '</p>' + (noticeError ? action('retry', 'Try again', '') : '') + '</section></div>';
      return;
    }
    const entry = selected();
    container.innerHTML = head + overview(album) +
      '<p class="dossier-feedback" role="status" data-record-artwork-feedback hidden></p>' +
      '<div class="dossier-artwork-gallery">' + artworkDisplay(album, entry,
        scope.targetKind !== 'system' && album.canPrepareArtwork !== false && onUseInReport) +
      artworkList(album, entry) + '</div>' +
      classStandardPanel(album) + studio(album, draft) + '<dialog class="dossier-dialog" aria-labelledby="record-artwork-confirm-title" data-record-artwork-confirm></dialog></div>';
    feedback(notice, noticeError);
    if (entry) void showImage(entry);
    const standard = album.targetKind === 'ship' ? album.classStandard : null;
    const details = find('.record-class-standard');
    if (details && standard?.id && Number.isSafeInteger(standard.classId)) {
      function loadStandard() {
        if (!details.open || !details.isConnected) return;
        details.removeEventListener('toggle', loadStandard);
        void showImage(standard, '[data-class-standard-preview]', { targetKind: 'ship-class', targetId: standard.classId });
      }
      if (details.open) loadStandard();
      else details.addEventListener('toggle', loadStandard);
    }
  }

  async function showImage(entry, selector = '[data-record-artwork-preview]', subject = target()) {
    const attempt = previewVersion;
    const panel = find(selector);
    if (!panel) return;
    let rendered;
    const fallback = () => {
      if (attempt !== previewVersion) return;
      const message = document.createElement('p');
      message.textContent = 'Preview unavailable. Export or open the image externally.';
      panel.replaceChildren(message);
    };
    try {
      const artifact = await previewFile({ ...subject, fileId: entry.id });
      if (attempt !== previewVersion) return;
      rendered = document.createElement('img');
      rendered.alt = entry.title ?? entry.name ?? 'Linked artwork';
      rendered.addEventListener('error', fallback, { once: true });
      rendered.src = approvedImageUrl(artifact.url);
      panel.replaceChildren(rendered);
    } catch {
      fallback();
    }
  }

  async function load() {
    const attempt = scopeVersion;
    try {
      const result = await request('recordArtwork', { ...requestTarget(), sourceReportId: scope.sourceReportId });
      if (attempt !== scopeVersion) return;
      adopt(result);
    } catch (error) {
      if (attempt !== scopeVersion) return;
      feedback(errorText(error), true);
    }
    draw();
    if (album && album.canPrepareArtwork !== false && Object.hasOwn(reportSourceLabels, album.targetKind) && !draft.prompt) {
      prompt({ focus: false });
    } else if (album?.targetKind === 'commander' && album.canPrepareArtwork !== false) {
      prompt({ focus: false, contextOnly: true });
    } else if (album?.targetKind === 'fleet' && !classReferencesReady(album, draft)) {
      refreshClassReferences();
    }
  }

  async function act(message, callback, success = '') {
    if (working) return;
    const attempt = scopeVersion;
    working = true;
    container.setAttribute('aria-busy', 'true');
    feedback(message);
    try {
      const result = await callback();
      if (attempt === scopeVersion) feedback(result === false ? '' : success);
    } catch (error) {
      if (attempt === scopeVersion) feedback(errorText(error), true);
    } finally {
      if (attempt === scopeVersion) {
        working = false;
        container.removeAttribute('aria-busy');
      }
    }
  }

  function prompt({ focus = true, contextOnly = false } = {}) {
    const attempt = scopeVersion;
    const version = ++promptVersion;
    const portraitRequest = scope.targetKind === 'commander' ? ++portraitVersion : null;
    const { style, visualStyle, theme, biosphere, navalRoles, sourceReportId } = draft;
    const references = referenceOptions();
    const referenceVersion = classReferenceVersion;
    const field = find('[name="prompt"]');
    if (!focus && !contextOnly && draft.preparedPrompt !== null) {
      draft.prompt = field.value = '';
      draft.preparedPrompt = null;
    }
    const prior = draft.prompt;
    const current = () => attempt === scopeVersion && version === promptVersion &&
      draft.prompt === prior && draft.style === style && draft.visualStyle === visualStyle &&
      draft.theme === theme && draft.biosphere === biosphere && draft.navalRoles === navalRoles && draft.sourceReportId === sourceReportId;
    async function prepare() {
      const result = await request('recordArtworkPrompt', { ...requestTarget(), style, ...(visualStyle ? { visualStyle } : {}), ...(theme ? { theme } : {}),
        ...(biosphere ? { biosphere } : {}), ...(navalRoles ? { navalRoles } : {}), sourceReportId, ...references });
      if (attempt === scopeVersion && referenceVersion === classReferenceVersion) adoptClassReferences(result);
      if (portraitRequest === portraitVersion && attempt === scopeVersion && draft.sourceReportId === sourceReportId) {
        setPortraitContext(result.portrait);
      }
      if (contextOnly) return true;
      if (!current()) return false;
      draft.prompt = draft.preparedPrompt = result.prompt;
      draft.previousArtworkId = null;
      find('[name="prompt"]').value = result.prompt;
      if (focus) find('[name="prompt"]').focus();
      return true;
    }
    if (focus) void act('Preparing prompt.', prepare);
    else void prepare().catch(error => {
      if (current() && !working) feedback(errorText(error), true);
    });
  }

  function update(operation, data, message, success) {
    const attempt = scopeVersion;
    void act(message, async () => {
      const result = await request(operation, { ...requestTarget(), ...data });
      if (attempt === scopeVersion) {
        adopt(result, true);
        draw();
      }
      return true;
    }, success);
  }

  async function importImage() {
    const attempt = scopeVersion;
    const source = scope.targetKind === 'ship' ? { sourceReportId: draft.sourceReportId } : {};
    let filePath;
    await act('Selecting image.', async () => { filePath = await pickFile({ kind: 'artwork' }); });
    if (attempt === scopeVersion && filePath) update('importRecordArtwork', { filePath, ...source }, 'Importing image.', 'Image linked.');
  }

  function confirmGeneration(event) {
    if (!event.target.matches('[data-record-artwork-form]')) return;
    event.preventDefault();
    event.stopPropagation();
    if (working || (scope.targetKind === 'fleet' && (!classReferencesReady(album, draft) || classReferenceLimitExceeded(album)))) return;
    const old = album.artwork.length > 0;
    const dialog = find('[data-record-artwork-confirm]');
    const context = generationContext(scope.targetKind, draft.sourceReportId);
    const referenceCount = scope.targetKind === 'fleet' ? classReferencesCount(album) : 0;
    const referenceText = referenceCount ? ' Include ' + referenceCount + ' saved ship class ' +
      (referenceCount === 1 ? 'image' : 'images') + ' as visual references.' : '';
    const portraitReference = scope.targetKind === 'commander' ? commanderReferenceText(draft.portrait) : '';
    const worldReference = scope.targetKind === 'terraforming' ?
      ' Include the latest usable artwork saved for this world as a reference when available.' : '';
    dialog.innerHTML = '<header><h3 id="record-artwork-confirm-title">' + (old ? 'Generate another image' : 'Generate image') + '</h3></header>' +
      '<div class="dossier-dialog-form"><p>Send the current prompt' + context + ' to OpenAI?' + referenceText + portraitReference + worldReference +
      (old ? ' Earlier artwork stays linked to this record.' : '') + '</p>' +
      '<footer class="dossier-dialog-actions">' + action('cancel', 'Cancel', '') +
      action('confirm', 'Generate image', 'generate', 'dossier-primary') + '</footer></div>';
    dialog.showModal();
  }

  function manageArtwork(deleting, id = selectedId, classPreview = false) {
    const item = classPreview ? album.classStandard : album.artwork.find(entry => entry.id === id);
    if (!item) return;
    const attempt = scopeVersion;
    const classImage = classPreview || (album.targetKind === 'ship-class' && item.id === album.classStandardArtworkId);
    const warning = classImage ? 'Permanently delete this image from the ship class gallery? This clears the class standard for every ship of this class. Individual ship galleries keep their own images.' :
      album.targetKind === 'ship' && item.id === album.classStandardArtworkId ?
        'Permanently delete this image from the ship gallery? The separate class standard stays in the ship class gallery.' : '';
    showArtworkManagementDialog(find('[data-record-artwork-confirm]'), item, deleting, title => {
      if (working || attempt !== scopeVersion || !(classPreview ? album.classStandard === item : album.artwork.includes(item))) return;
      const operation = deleting ? 'deleteRecordArtwork' : 'renameRecordArtwork';
      const data = deleting ? { fileId: item.id, confirm: true } : { fileId: item.id, title };
      const subject = classPreview ? { targetKind: 'ship-class', targetId: item.classId } : requestTarget();
      void act(deleting ? 'Deleting artwork.' : 'Renaming artwork.', async () => {
        const result = await request(operation, { ...subject, ...data });
        if (attempt !== scopeVersion) return;
        if (deleting && draft.previousArtworkId === item.id) draft.previousArtworkId = null;
        if (classPreview) {
          album.classStandard = result.classStandard ?? null;
          album.classStandardArtworkId = null;
        } else adopt(result);
        draw();
        const focus = deleting ? '[data-record-artwork-id][aria-pressed="true"]' : '[data-record-artwork-action="rename"]';
        (find(focus) || find('[data-record-artwork-action="import"]'))?.focus();
      }, deleting ? 'Artwork deleted.' : 'Artwork renamed.');
    }, warning);
  }

  function click(event) {
    const name = event.target.closest('[data-record-artwork-action]')?.dataset.recordArtworkAction;
    if (name === 'back') { onBack?.(target()); return; }
    if (working) return;
    const deletion = event.target.closest('[data-record-artwork-delete-id]');
    if (deletion) {
      manageArtwork(true, deletion.dataset.recordArtworkDeleteId);
      return;
    }
    const chosen = event.target.closest('[data-record-artwork-id]');
    if (chosen) {
      selectedId = chosen.dataset.recordArtworkId;
      draw();
      find('[data-record-artwork-id][aria-pressed="true"]')?.focus();
      return;
    }
    switch (name) {
      case 'retry': feedback(); draw(); void load(); break;
      case 'system':
        if (['colony', 'academy', 'sector', 'terraforming'].includes(scope.targetKind)) onOpenSystem?.(album.systemId, album.bodyId);
        else onOpenSystem?.(album.systemId);
        break;
      case 'import': void importImage(); break;
      case 'prepare': prompt(); break;
      case 'rename': manageArtwork(false); break;
      case 'delete': manageArtwork(true); break;
      case 'delete-standard': manageArtwork(true, null, true); break;
      case 'cancel': find('[data-record-artwork-confirm]').close(); break;
      case 'confirm': {
        find('[data-record-artwork-confirm]').close();
        const { style, visualStyle, theme, biosphere, navalRoles, size, quality, prompt: value, previousArtworkId, sourceReportId } = draft;
        update('generateRecordArtwork', {
          style, ...(visualStyle ? { visualStyle } : {}), ...(theme ? { theme } : {}),
          ...(biosphere ? { biosphere } : {}), ...(navalRoles ? { navalRoles } : {}), size, quality,
          prompt: value, previousArtworkId, sourceReportId, ...referenceOptions(),
          confirmRegeneration: album.artwork.length > 0,
        }, 'Generating image.', 'Image generated and linked.');
        break;
      }
      case 'use-in-report': {
        const item = selected();
        if (scope.targetKind === 'star' && item && Number.isSafeInteger(album.systemId)) {
          onUseInReport?.({ systemId: album.systemId, starId: scope.targetId, artworkId: item.id });
        } else if (scope.targetKind === 'event' && item) {
          onUseInReport?.({ eventId: scope.targetId, artworkId: item.id,
            reportId: item.settings?.sourceReportId ?? scope.sourceReportId ?? album.sourceReport?.id });
        } else if (scope.targetKind === 'fleet' && item) {
          onUseInReport?.({ fleetId: scope.targetId, artworkId: item.id,
            reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'ship' && item) {
          onUseInReport?.({ shipId: scope.targetId, artworkId: item.id,
            reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'colony' && item) {
          onUseInReport?.({ colonyId: scope.targetId, artworkId: item.id,
            reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'ship-class' && item) {
          onUseInReport?.({ classId: scope.targetId, artworkId: item.id, reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'commander' && item) {
          onUseInReport?.({ commanderId: scope.targetId, artworkId: item.id, reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'academy' && item) {
          onUseInReport?.({ academyId: scope.targetId, artworkId: item.id, reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'sector' && item) {
          onUseInReport?.({ sectorId: scope.targetId, artworkId: item.id, reportId: scope.sourceReportId ?? draft.sourceReportId });
        } else if (scope.targetKind === 'terraforming' && item) {
          onUseInReport?.({ terraformingBodyId: scope.targetId, artworkId: item.id });
        }
        break;
      }
      case 'reuse': {
        const entry = selected();
        if (!entry?.prompt) break;
        draft.prompt = entry.prompt;
        draft.preparedPrompt = null;
        const reportId = entry.settings?.sourceReportId;
        if (album.reportSources?.some(report => report.id === reportId)) draft.sourceReportId = reportId;
        else if (album.currentSnapshot !== false) draft.sourceReportId = null;
        if (album.targetKind === 'fleet') draft.referenceArtworkIds = {};
        if (album.targetKind === 'commander') draft.portrait = null;
        draft.previousArtworkId = entry.id;
        const savedStyle = entry.settings?.style;
        const reusableStyle = album.legacyArtworkTypes?.[savedStyle] ?? savedStyle;
        if (album.styles.some(item => item.id === reusableStyle)) draft.style = reusableStyle;
        const savedVisualStyle = entry.settings?.visualStyle;
        draft.visualStyle = album.visualStyles?.some(item => item.id === savedVisualStyle) ?
          savedVisualStyle : album.defaultVisualStyle ?? null;
        if (draft.navalRoles) draft.navalRoles = normaliseNavalRoles(album.navalRoleGroups, entry.settings?.navalRoles);
        else if (album.themes?.some(item => item.id === entry.settings?.theme)) draft.theme = entry.settings.theme;
        if (album.biospheres?.some(item => item.id === entry.settings?.biosphere)) draft.biosphere = entry.settings.biosphere;
        if (album.targetKind === 'colony') {
          draft.explicitTheme = entry.settings?.theme != null;
          draft.explicitBiosphere = entry.settings?.biosphere != null;
          void refreshColonyCreativeOptions();
        }
        if (sizes.some(([id]) => id === entry.settings?.size)) draft.size = entry.settings.size;
        const quality = entry.settings?.requestedQuality || entry.settings?.quality;
        if (qualities.some(([id]) => id === quality)) draft.quality = quality;
        draw();
        if (album.targetKind === 'fleet' && !classReferencesReady(album, draft)) refreshClassReferences();
        if (album.targetKind === 'commander') prompt({ focus: false, contextOnly: true });
        find('[name="prompt"]').focus();
        break;
      }
      case 'export':
      case 'external': {
        const item = selected();
        const destination = name === 'export' ? saveFile : openExternal;
        if (item && destination) void act(name === 'export' ? 'Selecting export location.' : 'Opening image.',
          () => destination({ ...target(), fileId: item.id }), name === 'export' ? 'Image exported.' : '');
        break;
      }
    }
  }

  function edit(event) {
    const field = event.target;
    if (field.matches('[data-class-artwork-standard]') && event.type === 'change') {
      const entry = selected();
      if (!entry || working) { field.checked = album?.classStandardArtworkId === entry?.id; return; }
      const attempt = scopeVersion;
      const enabled = field.checked;
      field.disabled = true;
      void act('Saving class standard.', async () => {
        const result = await request('setShipClassStandard', { ...target(), fileId: entry.id, enabled });
        if (attempt !== scopeVersion) return;
        adopt(result);
        draw();
        find('[data-class-artwork-standard]')?.focus();
      }, enabled ? 'Class standard saved.' : 'Class standard cleared.').finally(() => {
        if (attempt === scopeVersion && field.isConnected) {
          field.disabled = false;
          field.checked = album.classStandardArtworkId === entry.id;
        }
      });
      return;
    }
    if (!field.closest('[data-record-artwork-form]')) return;
    const navalRole = field.dataset.navalRole;
    if (navalRole && draft.navalRoles && event.type === 'change') draft.navalRoles = { ...draft.navalRoles, [navalRole]: field.value };
    if (field.name === 'prompt') promptVersion += 1;
    if (['style', 'visualStyle', 'theme', 'biosphere', 'size', 'quality', 'prompt'].includes(field.name)) draft[field.name] = field.value;
    if (album.targetKind === 'colony' && event.type === 'change') {
      if (field.name === 'theme') draft.explicitTheme = true;
      if (field.name === 'biosphere') draft.explicitBiosphere = true;
    }
    if (field.name === 'style' && shipGalleries.has(album.targetKind)) {
      find('[data-ship-schematic-note]').hidden = !usesDesignPlate(album, draft.style);
    }
    if (field.name === 'sourceReportId' && event.type === 'change') {
      if (working) {
        field.value = draft.sourceReportId ?? '';
        return;
      }
      draft.sourceReportId = field.value || null;
      draft.referenceArtworkIds = {};
      if (album.targetKind === 'fleet') refreshClassReferences();
      if (album.targetKind === 'colony') { void refreshColonyCreativeOptions(); return; }
      if (album.targetKind === 'commander') {
        setPortraitContext(null);
        if (draft.prompt && draft.prompt !== draft.preparedPrompt) {
          prompt({ focus: false, contextOnly: true });
          return;
        }
      }
    }
    if (field.name === 'referenceArtworkId' && event.type === 'change') {
      draft.referenceArtworkIds[field.dataset.fleetReferenceClass] = field.value;
      classReferenceVersion += 1;
    }
    if (event.type === 'change' && Object.hasOwn(reportSourceLabels, album.targetKind) &&
        (navalRole || ['sourceReportId', 'style', 'visualStyle', 'theme', 'biosphere', 'referenceArtworkId'].includes(field.name)) &&
        (!draft.prompt || draft.prompt === draft.preparedPrompt)) prompt({ focus: false });
  }

  function mount(element, { targetKind, targetId, revision = null, returnPage, sourceReportId = null, scenario = null }) {
    const same = scope?.targetKind === targetKind && scope?.targetId === targetId && scope.sourceReportId === sourceReportId &&
      (targetKind !== 'terraforming' || JSON.stringify(scope.scenario) === JSON.stringify(scenario));
    if (element === container && same && scope.revision === revision && scope.returnPage === returnPage) return;
    const previous = { draft, selectedId };
    unmount();
    scope = { targetKind, targetId, revision, returnPage, sourceReportId, scenario };
    container = element;
    draft = same ? previous.draft : freshDraft();
    if (targetKind === 'commander') draft.portrait = null;
    selectedId = same ? previous.selectedId : null;
    listeners = new AbortController();
    const config = { signal: listeners.signal };
    container.addEventListener('click', click, config);
    container.addEventListener('input', edit, config);
    container.addEventListener('change', edit, config);
    container.addEventListener('submit', confirmGeneration, config);
    draw();
    void load();
  }

  function unmount() {
    scopeVersion += 1;
    previewVersion += 1;
    classReferenceVersion += 1;
    creativeSourceVersion += 1;
    listeners?.abort();
    find('[data-record-artwork-confirm]')?.close();
    container?.removeAttribute('aria-busy');
    container = scope = album = selectedId = null;
    notice = '';
    noticeError = working = false;
  }

  return { mount, unmount };
}
