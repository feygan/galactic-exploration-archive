import { app, apiCreditDisplay, customise, dashboardWidgets, defaultWidgets, loading, navigationEntryId, navigationLayout,
  reorderNavigation, restoreDialog, setup, sidebar, syncSummary } from './views.js';
import { createGalaxyView } from './galaxy.js';
import { createGovernmentRecords } from './government-records.js';
import { createGroupOverviewView } from './group-overviews.js';
import { createScienceView } from './science.js';
import { createXenologyView } from './xenology.js';
import { createSystemView } from './system.js';
import { createNavalView } from './naval.js';
import { createColoniesView } from './colonies.js';
import { createSectorsView } from './sectors.js';
import { createTerraformingView } from './terraforming.js';
import { createShipView } from './ship.js';
import { createShipClassesView } from './ship-classes.js';
import { createCommandersView } from './commanders.js';
import { createDossierView } from './dossier.js';
import { createEventsView } from './events.js';
import { createHistoryView } from './history.js';
import { createAcademyReportView, createColonyReportView, createCommanderReportView, createEventReportView, createFleetReportView,
  createSectorReportView, createShipClassReportView, createShipReportView, createStellarReportView } from './event-report.js';
import { createSearchView } from './search.js';
import { createArtworkView } from './artwork.js';
import { createNotificationsView } from './notifications.js';

const root = document.querySelector('#root');
const dialog = document.querySelector('#archive-dialog');
const emptyBranding = {
  name: '', shortName: '', species: '', motto: '', organisation: '', department: '', accentColor: '', flagFile: '',
};

let state = null;
let mountedSystemKey = null;
let creditReadSequence = 0;
let draggedNavigationId = null;
const generationOperations = new Set([
  'generateXenoLore', 'saveXenoReport', 'saveXenoArtwork',
  'generateDossier', 'generateEventReport', 'generateFleetReport', 'generateShipReport', 'generateStellarReport',
  'generateArtwork', 'generateRecordArtwork',
  'generateColonyReport', 'suggestColonyType', 'generateCommanderReport', 'generateShipClassReport',
  'createTerraformingReport', 'generateAcademyReport', 'generateSectorReport',
]);
const alertOperations = new Set([
  'updateXenology', 'importXenoReport', 'importXenoArtwork', 'deleteXenoReport', 'deleteXenoArtwork',
  'updateScience', 'deleteSurveyOutcome',
  ...generationOperations, 'importDossier', 'deleteDossier', 'deleteEventReport', 'deleteFleetReport', 'deleteShipReport', 'deleteStellarReport',
  'deleteColonyReport', 'deleteCommanderReport', 'deleteShipClassReport', 'deleteAcademyReport', 'deleteSectorReport', 'saveManualReport', 'importManualReport',
]);
const shipBackLabels = {
  naval: 'Back to ship roster', 'ship-class': 'Back to ship class', commanders: 'Back to commander',
  search: 'Back to search', notifications: 'Back to notifications',
};
const view = {
  page: 'dashboard',
  systemId: null,
  starId: null,
  bodyId: null,
  focusMapSystemId: null,
  eventId: null,
  eventTypeSearch: '',
  historyEventId: null,
  milestoneId: null,
  focusNote: false,
  eventReportId: null,
  eventReportArtworkId: null,
  dossierReportId: null,
  dossierReturn: 'system',
  eventReportReturn: 'events',
  stellarReportId: null,
  stellarReportArtworkId: null,
  stellarReportReturn: 'system',
  fleetReportFleetId: null,
  fleetReportId: null,
  fleetReportArtworkId: null,
  fleetReportReturn: 'naval',
  navalTargetKey: null,
  shipId: null,
  shipReturn: 'naval',
  shipReportId: null,
  shipReportArtworkId: null,
  shipReportReturn: 'ship',
  classId: null,
  revealClass: false,
  shipClassReportId: null,
  shipClassReportArtworkId: null,
  shipClassReportReturn: 'ship-class',
  commanderId: null,
  revealCommander: false,
  commanderReportId: null,
  commanderReportArtworkId: null,
  commanderReportReturn: 'commanders',
  academyId: null,
  academyReportId: null,
  academyReportArtworkId: null,
  academyReportReturn: 'commanders',
  revealAcademies: false,
  colonyId: null,
  revealColony: false,
  colonyReportId: null,
  colonyReportArtworkId: null,
  colonyReportReturn: 'colonies',
  sectorId: null,
  revealSector: false,
  sectorReportId: null,
  sectorReportArtworkId: null,
  sectorReportReturn: 'sectors',
  searchQuery: null,
  artworkKind: null,
  artworkId: null,
  artworkReturn: null,
  artworkScenario: null,
  terraformingScope: null,
  backups: null,
  backupSelection: null,
  backupReview: null,
  step: 1,
  probe: null,
  databasePath: null,
  dossierPreferences: null,
  apiCredits: null,
  apiCreditAmount: '',
  gameId: null,
  raceId: null,
  branding: null,
  busy: '',
  error: '',
  message: '',
  dialogType: '',
  dialogError: '',
  widgets: [],
  navigationLayout: [],
};

function exceptionMessage(error) {
  const text = error?.message || (typeof error === 'string' ? error : '');
  return text.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '') ||
    'The archive could not complete the operation.';
}

async function request(operation, payload = {}) {
  if (!window.archive?.request) {
    throw new Error('Open the archive through its Windows desktop launcher.');
  }
  try {
    return await window.archive.request(operation, payload);
  } finally {
    if (generationOperations.has(operation)) void refreshApiCredits();
    if (alertOperations.has(operation)) await refreshArchiveState();
  }
}

async function refreshApiCredits() {
  const sequence = ++creditReadSequence;
  try {
    const balance = await request('apiCreditBalance');
    if (sequence !== creditReadSequence) return;
    view.apiCredits = balance;
    const display = apiCreditDisplay(balance);
    const panel = root.querySelector('[data-api-credit-panel]');
    const label = root.querySelector('[data-api-credit-label]');
    const value = root.querySelector('[data-api-credit-value]');
    const summary = root.querySelector('[data-api-credit-summary]');
    if (panel) panel.title = display.title;
    if (label && label.textContent !== display.label) label.textContent = display.label;
    if (value && value.textContent !== display.value) value.textContent = display.value;
    if (summary && summary.textContent !== display.summary) summary.textContent = display.summary;
  } catch {
    // Keep the last recorded estimate available if the tracker is temporarily busy.
  }
}

async function refreshArchiveState() {
  try {
    state = await request('state');
    if (view.page === 'dashboard') render();
    else updateNotificationBadge(state.unreadNotifications);
  } catch {
    // The write succeeded. The latest view will reload its own record.
  }
}

const reportFiles = {
  pickFile: options => window.archive.pickFile(options),
  previewFile: options => window.archive.previewFile(options),
  saveFile: options => window.archive.saveFile(options),
  openExternal: options => window.archive.openExternal(options),
  printPdf: options => window.archive.printPdf(options),
};
const galaxy = createGalaxyView({ request, onOpenSystem: openSystem });
const groupOverview = createGroupOverviewView({ request, onOpenSection: navigate, onOpenItem: openArchiveItem });
const science = createScienceView({ request, onOpenItem: openArchiveItem, onOpenSection: navigate, onOpenDossier: openDossier, onOpenSystem: openSystem });
const dossierBackLabels = {
  xenology: 'Back to Xenology',
  terraforming: 'Back to terraforming', science: 'Back to Science',
  archaeology: 'Back to Archaeology', xenotechnology: 'Back to Xenotechnology',
};
const system = createSystemView({
  request, onOpenSystem: openSystem, onOpenDossier: openDossier, onBack: openSystemMap, onOpenArtwork: openArtwork,
  onOpenStellarReport: openStellarReport, onOpenColony: openColony, onOpenTerraforming: openTerraforming,
});
const naval = createNavalView({
  request, onOpenSystem: openSystem, onOpenReport: openFleetReport, onOpenArtwork: openArtwork, onOpenShip: openShip,
  onOpenCommander: openCommander,
});
const ship = createShipView({
  request, onBack: () => navigate(view.shipReturn), onOpenReport: openShipReport, onOpenArtwork: openArtwork, onOpenSystem: openSystem,
  onOpenClass: openShipClass, onOpenCommander: openCommander,
});
const shipClasses = createShipClassesView({
  request, onOpenClassReport: openShipClassReport, onOpenArtwork: openArtwork, onOpenShip: openShip,
  previewArtwork: reportFiles.previewFile, onSelectClass: classId => { view.classId = classId; },
});
const commanders = createCommandersView({
  request, onOpenReport: openCommanderReport, onOpenArtwork: openArtwork, onOpenPosting: openCommanderPosting,
  onOpenAcademyReport: openAcademyReport, onOpenCommander: openCommander,
  onSelect: commanderId => { view.commanderId = commanderId; },
});
const colonies = createColoniesView({
  request, onOpenSystem: openSystem, onOpenReport: openColonyReport, onOpenArtwork: openArtwork,
  onOpenCommander: openCommander, onOpenSector: openSector, onOpenTerraforming: openTerraforming, onSelect: colonyId => { view.colonyId = colonyId; },
});
const sectors = createSectorsView({
  request, onOpenSystem: openSystem, onOpenColony: openColony, onOpenCommander: openCommander,
  onOpenReport: openSectorReport, onOpenArtwork: openArtwork, onSelect: sectorId => { view.sectorId = sectorId; },
});
const terraforming = createTerraformingView({ request, onOpenReport: openDossier, onOpenArtwork: openArtwork });
const dossier = createDossierView({
  request,
  ...reportFiles,
  onClose: ({ systemId = view.systemId, bodyId = view.bodyId } = {}) => {
    if (Object.hasOwn(dossierBackLabels, view.dossierReturn)) navigate(view.dossierReturn);
    else openSystem(systemId, bodyId);
  },
});
const events = createEventsView({
  request, onOpenSystem: openSystem, onOpenEventReport: openEventReport,
  onOpenHistory: openHistory, onOpenEventSettings: openEventSettings, onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const history = createHistoryView({
  request, onOpenSystem: openSystem, onOpenEvent: openEvent, onOpenEventReport: openEventReport,
  onChanged: refreshArchiveState,
});
const eventReport = createEventReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: backFromEventReport,
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const stellarReport = createStellarReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: backFromStellarReport,
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const fleetReport = createFleetReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: backFromFleetReport,
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const shipReport = createShipReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: () => navigate(view.shipReportReturn),
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const colonyReport = createColonyReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: () => navigate(view.colonyReportReturn),
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const sectorReport = createSectorReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: () => navigate(view.sectorReportReturn),
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const commanderReport = createCommanderReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: () => navigate(view.commanderReportReturn),
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const academyReport = createAcademyReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: backFromAcademyReport,
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const shipClassReport = createShipClassReportView({
  request, ...reportFiles, onOpenSystem: openSystem, onBack: () => navigate(view.shipClassReportReturn),
  onChanged: refreshArchiveState, onOpenArtwork: openArtwork,
});
const artwork = createArtworkView({
  request, ...reportFiles,
  onBack: backFromArtwork, onOpenSystem: openSystem, onUseInReport: useArtworkInReport,
});
const archiveSearch = createSearchView({ request, onNavigate: openArchiveItem });
const notifications = createNotificationsView({ request, onNavigate: openArchiveItem, onChanged: updateNotificationBadge });
const governmentRecords = createGovernmentRecords({ request, ...reportFiles });
const xenology = createXenologyView({ request, ...reportFiles, onOpenSection: navigate, onOpenDossier: openDossier, onOpenSystem: openSystem });
const archiveViews = {
  'government-records-view': governmentRecords,
  'galaxy-view': galaxy, 'dossier-view': dossier, 'events-view': events,
  'cartography-view': groupOverview, 'government-view': groupOverview,
  'science-view': science, 'archaeology-view': science, 'xenotechnology-view': science,
  'xenology-view': xenology,
  'naval-view': naval, 'fleet-report-view': fleetReport, 'ship-view': ship, 'ship-report-view': shipReport,
  'ship-class-view': shipClasses, 'ship-class-report-view': shipClassReport,
  'commanders-view': commanders, 'commander-report-view': commanderReport, 'academy-report-view': academyReport,
  'colonies-view': colonies, 'colony-report-view': colonyReport,
  'sectors-view': sectors, 'sector-report-view': sectorReport,
  'terraforming-view': terraforming,
  'history-view': history, 'event-report-view': eventReport, 'stellar-report-view': stellarReport,
  'search-view': archiveSearch, 'artwork-view': artwork, 'notifications-view': notifications,
};

function navigate(page) {
  if (view.page === 'search' && page !== 'search') view.searchQuery = root.querySelector('#archive-search-query')?.value ?? null;
  view.page = page;
  view.branding = null;
  view.databasePath = null;
  view.dossierPreferences = null;
  view.modelStatus = '';
  clearFeedback();
  render({ focusHeading: true });
}

function updateNotificationBadge(unread = 0) {
  if (state) state.unreadNotifications = unread;
  const button = root.querySelector('.sidebar [data-page="notifications"]');
  if (!button) return;
  button.querySelector('.notification-count')?.remove();
  button.setAttribute('aria-label', unread ? `Notifications, ${unread} unread` : 'Notifications');
  if (unread) {
    const badge = document.createElement('span');
    badge.className = 'notification-count';
    badge.setAttribute('aria-hidden', 'true');
    badge.textContent = new Intl.NumberFormat('en-GB').format(unread);
    button.append(badge);
  }
}

function openSystem(systemId, bodyId = null, focusNote = false, starId = null) {
  view.systemId = systemId;
  view.bodyId = bodyId;
  view.starId = starId;
  view.focusNote = focusNote;
  navigate('system');
}

function openSystemMap() {
  view.focusMapSystemId = view.systemId;
  navigate('map');
}

function openDossier(systemId, bodyId, reportId = null) {
  view.dossierReturn = Object.hasOwn(dossierBackLabels, view.page) ? view.page : 'system';
  view.systemId = systemId;
  view.bodyId = bodyId;
  view.dossierReportId = reportId;
  navigate('dossier');
}

function openTerraforming(systemId, bodyId, starId = null) {
  view.terraformingScope = { systemId, bodyId, starId };
  navigate('terraforming');
}

function openEvent(eventId = null, focusNote = false) {
  view.eventId = eventId;
  view.focusNote = focusNote;
  navigate('events');
}

function openHistory(eventId = null, milestoneId = null) {
  view.historyEventId = eventId;
  view.milestoneId = milestoneId;
  navigate('history');
}

function openEventReport(eventId, reportId = null, artworkId = null) {
  view.eventReportReturn = ['history', 'search', 'notifications'].includes(view.page) ? view.page : 'events';
  view.eventId = eventId;
  view.eventReportId = reportId;
  view.eventReportArtworkId = artworkId;
  navigate('event-report');
}

function backFromEventReport() {
  if (view.eventReportReturn === 'history') openHistory(view.eventId);
  else if (view.eventReportReturn === 'events') openEvent(view.eventId);
  else navigate(view.eventReportReturn);
}

function openStellarReport(systemId, starId = null, reportId = null, artworkId = null) {
  view.stellarReportReturn = ['search', 'notifications'].includes(view.page) ? view.page : 'system';
  view.systemId = systemId;
  view.starId = starId;
  view.stellarReportId = reportId;
  view.stellarReportArtworkId = artworkId;
  navigate('stellar-report');
}

function backFromStellarReport({ systemId = view.systemId, starId = view.starId } = {}) {
  if (view.stellarReportReturn === 'system') openSystem(systemId, null, false, starId);
  else navigate(view.stellarReportReturn);
}

function openFleetReport(fleetId, reportId = null, artworkId = null) {
  view.fleetReportReturn = ['search', 'notifications'].includes(view.page) ? view.page : 'naval';
  view.fleetReportFleetId = fleetId;
  view.fleetReportId = reportId;
  view.fleetReportArtworkId = artworkId;
  navigate('fleet-report');
}

function backFromFleetReport() {
  navigate(view.fleetReportReturn);
}

function openShip(shipId) {
  view.shipReturn = Object.hasOwn(shipBackLabels, view.page) ? view.page : 'naval';
  view.shipId = shipId;
  navigate('ship');
}

function openShipReport(shipId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'ship-report' || view.shipId !== shipId) {
    view.shipReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'ship';
  }
  view.shipId = shipId;
  view.shipReportId = reportId;
  view.shipReportArtworkId = artworkId;
  navigate('ship-report');
}

function openColony(colonyId) {
  view.colonyId = colonyId;
  view.revealColony = true;
  navigate('colonies');
}

function openSector(sectorId) {
  view.sectorId = sectorId;
  view.revealSector = true;
  navigate('sectors');
}

function openShipClass(classId) {
  view.classId = classId;
  view.revealClass = true;
  navigate('ship-class');
}

function openShipClassReport(classId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'ship-class-report' || view.classId !== classId) {
    view.shipClassReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'ship-class';
  }
  view.classId = classId;
  view.shipClassReportId = reportId;
  view.shipClassReportArtworkId = artworkId;
  navigate('ship-class-report');
}

function openCommander(commanderId) {
  view.commanderId = commanderId;
  view.revealCommander = true;
  navigate('commanders');
}

function openCommanderReport(commanderId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'commander-report' || view.commanderId !== commanderId) {
    view.commanderReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'commanders';
  }
  view.commanderId = commanderId;
  view.commanderReportId = reportId;
  view.commanderReportArtworkId = artworkId;
  navigate('commander-report');
}

function openAcademyReport(academyId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'academy-report' || view.academyId !== academyId) {
    view.academyReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'commanders';
  }
  view.academyId = academyId;
  view.academyReportId = reportId;
  view.academyReportArtworkId = artworkId;
  navigate('academy-report');
}

function backFromAcademyReport() {
  if (view.academyReportReturn === 'commanders') view.revealAcademies = true;
  navigate(view.academyReportReturn);
}

function openCommanderPosting(posting) {
  switch (posting.kind) {
    case 'ship': openShip(posting.shipId); break;
    case 'colony': openColony(posting.colonyId); break;
    case 'sector': openSector(posting.sectorId); break;
    case 'system': openSystem(posting.systemId); break;
    case 'fleet':
    case 'naval-command':
      view.navalTargetKey = posting.kind === 'fleet' ? String(posting.fleetId) : 'command:' + posting.commandId;
      navigate('naval');
      break;
  }
}

function openColonyReport(colonyId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'colony-report' || view.colonyId !== colonyId) {
    view.colonyReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'colonies';
  }
  view.colonyId = colonyId;
  view.colonyReportId = reportId;
  view.colonyReportArtworkId = artworkId;
  navigate('colony-report');
}

function openSectorReport(sectorId, reportId = null, artworkId = null) {
  const origin = view.page === 'artwork' ? view.artworkReturn?.page : view.page;
  if (origin !== 'sector-report' || view.sectorId !== sectorId) {
    view.sectorReportReturn = ['search', 'notifications'].includes(origin) ? origin : 'sectors';
  }
  view.sectorId = sectorId;
  view.sectorReportId = reportId;
  view.sectorReportArtworkId = artworkId;
  navigate('sector-report');
}

function openArtwork(kind, id, { reportId = null, scenario = null } = {}) {
  view.artworkReturn = { page: view.page, reportId };
  view.artworkKind = kind;
  view.artworkId = id;
  view.artworkScenario = kind === 'terraforming' ? scenario : null;
  navigate('artwork');
}

function backFromArtwork() {
  const origin = view.artworkReturn;
  if (!origin) return navigate('dashboard');
  if (origin.page === 'system' && view.artworkKind === 'star') {
    return openSystem(view.systemId, null, false, view.artworkId);
  }
  if (origin.page === 'event-report') view.eventReportId = origin.reportId;
  if (origin.page === 'stellar-report') view.stellarReportId = origin.reportId;
  if (origin.page === 'fleet-report') view.fleetReportId = origin.reportId;
  if (origin.page === 'ship-report') view.shipReportId = origin.reportId;
  if (origin.page === 'colony-report') view.colonyReportId = origin.reportId;
  if (origin.page === 'sector-report') view.sectorReportId = origin.reportId;
  if (origin.page === 'commander-report') view.commanderReportId = origin.reportId;
  if (origin.page === 'academy-report') view.academyReportId = origin.reportId;
  if (origin.page === 'ship-class-report') view.shipClassReportId = origin.reportId;
  navigate(origin.page);
}

function useArtworkInReport({ eventId, fleetId, shipId, colonyId, sectorId, commanderId, academyId, classId, reportId, systemId, starId,
  artworkId, terraformingBodyId }) {
  if (Number.isSafeInteger(terraformingBodyId) && view.artworkReturn?.page === 'terraforming') {
    terraforming.useArtwork(terraformingBodyId, artworkId);
    backFromArtwork();
    return;
  }
  if (academyId) {
    openAcademyReport(academyId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (Number.isSafeInteger(commanderId)) {
    openCommanderReport(commanderId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (Number.isSafeInteger(classId)) {
    openShipClassReport(classId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (Number.isSafeInteger(colonyId)) {
    openColonyReport(colonyId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (Number.isSafeInteger(sectorId)) {
    openSectorReport(sectorId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (Number.isSafeInteger(shipId)) {
    openShipReport(shipId, reportId ?? view.artworkReturn?.reportId, artworkId);
    return;
  }
  if (fleetId) {
    if (view.artworkReturn?.page === 'fleet-report' && view.fleetReportFleetId === fleetId) {
      view.fleetReportId = reportId ?? view.artworkReturn.reportId;
      view.fleetReportArtworkId = artworkId;
      navigate('fleet-report');
    } else openFleetReport(fleetId, reportId, artworkId);
    return;
  }
  if (eventId) {
    if (view.artworkReturn?.page === 'event-report') {
      view.eventReportId = reportId ?? view.artworkReturn.reportId;
      view.eventReportArtworkId = artworkId;
      navigate('event-report');
    } else openEventReport(eventId, reportId, artworkId);
    return;
  }
  if (view.artworkReturn?.page === 'stellar-report' && view.systemId === systemId && view.starId === starId) {
    view.stellarReportArtworkId = artworkId;
    backFromArtwork();
  } else {
    openStellarReport(systemId, starId, null, artworkId);
  }
}

function openArchiveItem(item) {
  const focusNote = item.focus === 'note';
  switch (item.kind) {
    case 'system': openSystem(item.systemId, null, focusNote); break;
    case 'body': openSystem(item.systemId, item.bodyId, focusNote); break;
    case 'event': openEvent(item.eventId, focusNote); break;
    case 'event-report': openEventReport(item.eventId, item.reportId); break;
    case 'fleet-report': openFleetReport(item.fleetId, item.reportId); break;
    case 'ship-report': openShipReport(item.shipId, item.reportId); break;
    case 'colony': openColony(item.colonyId); break;
    case 'colony-report': openColonyReport(item.colonyId, item.reportId); break;
    case 'sector': openSector(item.sectorId); break;
    case 'sector-report': openSectorReport(item.sectorId, item.reportId); break;
    case 'commander': openCommander(item.commanderId); break;
    case 'commander-report': openCommanderReport(item.commanderId, item.reportId); break;
    case 'academy-report': openAcademyReport(item.academyId, item.reportId); break;
    case 'ship-class': openShipClass(item.classId); break;
    case 'ship-class-report': openShipClassReport(item.classId, item.reportId); break;
    case 'stellar-report': openStellarReport(item.systemId, item.starId, item.reportId); break;
    case 'dossier': openDossier(item.systemId, item.bodyId, item.reportId); break;
    case 'artwork': openArtwork(item.targetKind, item.targetId); break;
    case 'xenology':
      view.xenoEntryId = item.entryId;
      view.xenoReportId = item.reportId;
      navigate('xenology');
      break;
    case 'history-event': openHistory(item.eventId); break;
    case 'milestone': openHistory(null, item.milestoneId); break;
    case 'settings':
      navigate('settings');
      if (item.focus === 'ai') root.querySelector('#settings-ai')?.scrollIntoView({ block: 'start' });
      break;
    case 'sync-summary': openDialog('summary'); break;
  }
}

function openEventSettings() {
  navigate('settings');
  const heading = root.querySelector('#event-settings-heading');
  heading?.scrollIntoView({ block: 'start' });
  heading?.focus({ preventScroll: true });
}

function renderExploration(previousMount) {
  const mount = root.querySelector('.exploration-mount');
  if (previousMount?.id !== mount?.id) {
    archiveViews[previousMount?.id]?.unmount();
    if (previousMount?.id === 'system-view') {
      system.destroy();
      mountedSystemKey = null;
    }
  }
  if (!mount) return;
  const preserve = previousMount?.id === mount.id;
  if (preserve) mount.replaceWith(previousMount);
  if (view.busy === 'sync') return;

  const target = preserve ? previousMount : mount;
  const revision = state.dashboard?.lastSyncedAt ?? null;
  const component = archiveViews[target.id];
  if (component) {
    const reportIds = { dossier: view.dossierReportId, 'event-report': view.eventReportId,
      'stellar-report': view.stellarReportId, 'fleet-report': view.fleetReportId, 'ship-report': view.shipReportId,
      'colony-report': view.colonyReportId, 'commander-report': view.commanderReportId, 'academy-report': view.academyReportId,
      'ship-class-report': view.shipClassReportId, 'sector-report': view.sectorReportId };
    const draftArtworkIds = { 'event-report': view.eventReportArtworkId, 'stellar-report': view.stellarReportArtworkId,
      'fleet-report': view.fleetReportArtworkId, 'ship-report': view.shipReportArtworkId, 'colony-report': view.colonyReportArtworkId,
      'commander-report': view.commanderReportArtworkId, 'academy-report': view.academyReportArtworkId,
      'ship-class-report': view.shipClassReportArtworkId, 'sector-report': view.sectorReportArtworkId };
    const narrative = state.settings.dossier;
    component.mount(target, {
      civilisation: state.settings.branding?.name || state.identity?.raceTitle || state.identity?.raceName,
      revision, group: view.page, systemId: view.systemId, bodyId: view.bodyId, starId: view.starId,
      campaignKey: ['naval', 'colonies', 'commanders', 'ship-class', 'terraforming', 'sectors', 'cartography', 'government', 'government-records',
        'science', 'archaeology', 'xenotechnology', 'xenology'].includes(view.page)
        ? JSON.stringify([state.settings.gameId, state.settings.raceId]) : undefined,
      showCivilianShipping: state.settings.naval?.showCivilianShipping === true,
      showEmptyColonies: state.settings.colonies?.showEmptyColonies === true,
      allowTypeSuggestion: Boolean(narrative?.useOpenAI && narrative.openAIKeyAvailable && narrative.textModel),
      eventId: view.page === 'history' ? view.historyEventId : view.eventId,
      fleetId: view.fleetReportFleetId,
      targetKey: view.navalTargetKey,
      shipId: view.shipId,
      backLabel: view.page === 'ship' ? shipBackLabels[view.shipReturn]
        : view.page === 'dossier' ? dossierBackLabels[view.dossierReturn] : undefined,
      classId: view.classId,
      revealClass: view.revealClass,
      commanderId: view.commanderId,
      revealCommander: view.revealCommander,
      academyId: view.academyId,
      revealAcademies: view.revealAcademies,
      colonyId: view.colonyId,
      revealColony: view.revealColony,
      sectorId: view.sectorId,
      revealSector: view.revealSector,
      entryId: view.xenoEntryId,
      reportId: view.page === 'xenology' ? view.xenoReportId : reportIds[view.page],
      draftArtworkId: draftArtworkIds[view.page],
      milestoneId: view.milestoneId,
      focusSystemId: view.focusMapSystemId,
      targetKind: view.artworkKind, targetId: view.artworkId,
      scenario: view.page === 'artwork' ? view.artworkScenario : null,
      start: view.page === 'terraforming' ? view.terraformingScope : null,
      sourceReportId: ['event-report', 'stellar-report', 'fleet-report', 'ship-report', 'colony-report', 'commander-report', 'academy-report', 'ship-class-report', 'sector-report']
        .includes(view.artworkReturn?.page) ? view.artworkReturn.reportId : null,
      returnPage: view.artworkReturn?.page,
      query: view.searchQuery,
      focusNote: view.focusNote,
    });
    if (view.page === 'map') view.focusMapSystemId = null;
    if (view.page === 'xenology') view.xenoEntryId = view.xenoReportId = null;
    if (view.page === 'events') view.focusNote = false;
    if (view.page === 'event-report') view.eventReportArtworkId = null;
    if (view.page === 'stellar-report') view.stellarReportArtworkId = null;
    if (view.page === 'fleet-report') view.fleetReportArtworkId = null;
    if (view.page === 'ship-report') view.shipReportArtworkId = null;
    if (view.page === 'colony-report') view.colonyReportArtworkId = null;
    if (view.page === 'sector-report') view.sectorReportArtworkId = null;
    if (view.page === 'commander-report') view.commanderReportArtworkId = null;
    if (view.page === 'academy-report') view.academyReportArtworkId = null;
    if (view.page === 'ship-class-report') view.shipClassReportArtworkId = null;
    if (view.page === 'colonies') view.revealColony = false;
    if (view.page === 'sectors') view.revealSector = false;
    if (view.page === 'terraforming') view.terraformingScope = null;
    if (view.page === 'commanders') {
      view.revealCommander = false;
      view.revealAcademies = false;
    }
    if (view.page === 'ship-class') view.revealClass = false;
    if (view.page === 'naval') view.navalTargetKey = null;
    return;
  }
  const systemKey = JSON.stringify([view.systemId, view.bodyId, view.starId, revision]);
  if (!preserve || mountedSystemKey !== systemKey) {
    system.mount(target, { systemId: view.systemId, bodyId: view.bodyId, starId: view.starId, focusNote: view.focusNote });
    view.focusNote = false;
    mountedSystemKey = systemKey;
  }
}

function render({ focusHeading = false } = {}) {
  const previousMount = root.querySelector('.exploration-mount');
  if (!state) {
    root.innerHTML = loading(undefined, view.error);
  } else if (state.configured && state.settings) {
    root.innerHTML = app(state, view);
    document.documentElement.toggleAttribute('data-reduced-motion', Boolean(state.settings.appearance?.reduceMotion));
    const accent = state.settings.branding?.accentColor;
    document.documentElement.style.setProperty('--campaign-accent', /^#[0-9a-f]{6}$/i.test(accent ?? '') ? accent : '#55d6df');
  } else {
    root.innerHTML = setup(view);
  }
  renderExploration(previousMount);
  if (focusHeading && view.page !== 'search') root.querySelector('h1[tabindex]')?.focus();
}

function renderDialog() {
  if (view.dialogType === 'summary' && state?.syncSummary) {
    dialog.innerHTML = syncSummary(state.syncSummary);
  } else if (view.dialogType === 'widgets') {
    dialog.innerHTML = customise(view.widgets, view.busy, view.dialogError);
  } else if (view.dialogType === 'navigation') {
    dialog.innerHTML = reorderNavigation(view.navigationLayout, view.busy, view.dialogError);
  } else if (view.dialogType === 'backup-restore') {
    dialog.innerHTML = restoreDialog(view.backupReview, view.busy, view.dialogError);
  }
}

function openDialog(type) {
  if (view.busy || dialog.open) return;
  if (type === 'summary' && !state?.syncSummary) return;
  view.dialogError = '';
  view.dialogType = type;
  if (type === 'widgets') view.widgets = dashboardWidgets(state.settings.widgets);
  if (type === 'navigation') view.navigationLayout = navigationLayout(state.settings);
  renderDialog();
  dialog.showModal();
}

function endDialog() {
  dialog.close();
  view.dialogType = '';
  view.dialogError = '';
  view.backupSelection = null;
  view.backupReview = null;
}

function clearFeedback() {
  view.error = '';
  view.message = '';
}

async function initialise() {
  if (view.busy) return;
  view.busy = 'state';
  clearFeedback();
  render();
  try {
    state = await request('state');
  } catch (error) {
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
  }
  if (state) void refreshApiCredits();
}

function activeGame() {
  return view.probe?.games.find(game => game.gameId === view.gameId);
}

function activePlayer() {
  return activeGame()?.players.find(player => player.raceId === view.raceId);
}

function resetProbe() {
  view.probe = null;
  view.gameId = null;
  view.raceId = null;
  view.branding = null;
}

function changePath(value, isSetup) {
  if (isSetup && value !== view.databasePath) resetProbe();
  view.databasePath = value;
}

async function chooseDatabase() {
  if (view.busy) return;
  try {
    const chosen = await window.archive.pickDatabase();
    if (chosen) {
      changePath(chosen, !state.configured);
      clearFeedback();
      render();
      root.querySelector('[name="databasePath"]')?.focus();
    }
  } catch (error) {
    view.error = exceptionMessage(error);
    render();
  }
}

function fromIdentity(identity, game) {
  return {
    ...emptyBranding,
    name: identity.raceTitle || identity.raceName || game.gameName,
    shortName: identity.raceName || '',
    species: identity.species || '',
    flagFile: identity.flagFile || '',
    accentColor: identity.accentColor || '',
  };
}

function selectGame(gameId) {
  const changed = view.gameId !== gameId;
  view.gameId = gameId;
  if (changed || !activePlayer()) {
    view.raceId = activeGame()?.players[0]?.raceId ?? null;
    view.branding = null;
  }
}

function readBranding(form) {
  const fields = Object.fromEntries(new FormData(form));
  return { ...emptyBranding, ...view.branding, ...fields };
}

function validBranding(branding) {
  if (!branding.name.trim()) throw new Error('Enter a civilisation name.');
  if (branding.accentColor && !/^#[0-9a-f]{6}$/i.test(branding.accentColor)) {
    throw new Error('Enter a six-digit hex accent colour such as #55d6df, or leave it blank.');
  }
  return branding;
}

async function probeDatabase(path) {
  view.busy = 'probe';
  clearFeedback();
  render();
  try {
    const probe = await request('probe', { databasePath: path });
    if (!Array.isArray(probe.games) || !probe.games.length) throw new Error('The save contains no supported games.');
    view.probe = probe;
    view.databasePath = probe.databasePath;
    const selectedGame = activeGame() || probe.games.find(game => game.players.length) || probe.games[0];
    selectGame(selectedGame.gameId);
  } catch (error) {
    resetProbe();
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    root.querySelector(view.probe ? '#setup-game' : '[name="databasePath"]')?.focus();
  }
}

async function importCampaign(form) {
  const branding = readBranding(form);
  view.branding = branding;
  clearFeedback();
  try {
    validBranding(branding);
    view.busy = 'setup';
    render();
    state = await request('setup', {
      databasePath: view.databasePath,
      gameId: view.gameId,
      raceId: view.raceId,
      branding,
    });
    view.message = 'Campaign imported.';
    view.databasePath = null;
    view.branding = null;
  } catch (error) {
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render({ focusHeading: state.configured });
  }
}

async function sync() {
  view.busy = 'sync';
  clearFeedback();
  render();
  try {
    state = await request('sync');
    view.backups = null;
    view.message = 'Sync complete. Details are in the latest sync summary.';
  } catch (error) {
    view.error = exceptionMessage(error);
    await refreshArchiveState();
  } finally {
    view.busy = '';
    render();
  }
}

async function saveSettings(payload, message) {
  view.busy = 'settings';
  clearFeedback();
  render();
  try {
    state = await request('settings', payload);
    if (Object.hasOwn(payload, 'databasePath')) view.databasePath = null;
    if (Object.hasOwn(payload, 'branding')) view.branding = null;
    if (Object.hasOwn(payload, 'dossier')) view.dossierPreferences = null;
    if (Object.hasOwn(payload, 'backups')) view.backups = null;
    view.message = message;
  } catch (error) {
    view.error = exceptionMessage(error);
    await refreshArchiveState();
  } finally {
    view.busy = '';
    render();
  }
}

function modelPreferences(values) {
  return {
    useOpenAI: values.has('useOpenAI'),
    textModel: String(values.get('textModel') ?? '').trim(),
    imageModel: String(values.get('imageModel') ?? '').trim(),
  };
}

async function refreshModels(form) {
  view.dossierPreferences = modelPreferences(new FormData(form));
  view.modelStatus = '';
  view.busy = 'models';
  clearFeedback();
  render();
  root.querySelector('#settings-ai')?.scrollIntoView({ block: 'nearest' });
  try {
    const models = await request('refreshModels');
    state.settings.modelChoices = models;
    view.modelStatus = `OpenAI listed ${models.text.length} recognised text and ${models.image.length} image models. Your selections are unchanged.`;
  } catch (error) {
    view.modelStatus = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    root.querySelector('[data-action="refresh-models"]')?.focus();
  }
}

async function saveApiCredits(amountUsd) {
  ++creditReadSequence;
  view.apiCreditAmount = amountUsd;
  view.busy = 'api-credits';
  clearFeedback();
  render();
  try {
    view.apiCredits = await request('saveApiCreditBalance', { amountUsd });
    view.apiCreditAmount = '';
    view.message = 'API credit balance saved.';
  } catch (error) {
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    root.querySelector('[name="amountUsd"]')?.focus();
    void refreshApiCredits();
  }
}

async function backupAction(operation, argument) {
  view.busy = operation;
  clearFeedback();
  try {
    if (operation === 'backup-list') view.backups = await request('backupList');
    if (operation === 'backup-create') {
      await request('backupCreate');
      view.backups = await request('backupList');
      view.message = 'Archive backup saved.';
    }
    if (operation === 'backup-export') {
      if (await window.archive.exportBackup(argument)) view.message = 'Archive backup exported.';
    }
    if (operation === 'backup-pick' || operation === 'backup-inspect') {
      const selector = operation === 'backup-pick' ? { selectionToken: await window.archive.pickBackup() } : { backupId: argument };
      if (selector.selectionToken || selector.backupId) {
        view.backupReview = await request('backupInspect', selector);
        view.backupSelection = selector;
        view.dialogType = 'backup-restore';
      }
    }
  } catch (error) {
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    if (view.dialogType === 'backup-restore') {
      renderDialog();
      dialog.showModal();
    }
  }
}

async function restoreBackup() {
  if (!view.backupReview || !view.backupSelection) return;
  view.busy = 'backup-restore';
  view.dialogError = '';
  renderDialog();
  try {
    const result = await request('backupRestore', {
      ...view.backupSelection, expectedSha256: view.backupReview.sha256, confirmRestore: true,
    });
    state = result.state;
    view.backups = null;
    view.systemId = null;
    view.bodyId = null;
    view.starId = null;
    view.commanderId = null;
    view.academyId = null;
    view.sectorId = null;
    view.classId = null;
    view.eventId = null;
    view.historyEventId = null;
    view.milestoneId = null;
    view.searchQuery = null;
    endDialog();
    navigate('dashboard');
    view.message = 'Archive backup restored.';
    if (result.warning) view.error = result.warning;
  } catch (error) {
    view.dialogError = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    if (dialog.open) renderDialog();
  }
}

async function chooseEmblem() {
  try {
    const selected = await window.archive.pickFile({ kind: 'emblem' });
    if (selected) await saveSettings({ brandingEmblemPath: selected }, 'Civilisation emblem saved.');
  } catch (error) {
    view.error = exceptionMessage(error);
    render();
  }
}

function reviewIdentity(field, decision) {
  const proposal = state.identityReview?.find(item => item.field === field);
  if (proposal) void saveSettings({ identityReview: { decision, changes: [proposal] } }, 'Identity review saved.');
}

async function saveEventCategory(kind, ignored) {
  view.busy = 'eventPreferences';
  clearFeedback();
  render();
  try {
    const result = await request('eventPreferences', { kind, ignored, categoriesOnly: true });
    state = { ...state, eventCategories: result.categories };
    await refreshArchiveState();
    view.message = 'Event suggestions updated.';
  } catch (error) {
    view.error = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    [...root.querySelectorAll('[data-event-kind]')].find(item => item.dataset.eventKind === kind)?.focus();
  }
}

async function saveWidgetLayout() {
  view.busy = 'widgets';
  view.dialogError = '';
  clearFeedback();
  renderDialog();
  try {
    state = await request('settings', { widgets: view.widgets });
    endDialog();
    view.message = 'Dashboard layout saved.';
  } catch (error) {
    view.dialogError = exceptionMessage(error);
  } finally {
    view.busy = '';
    render();
    if (dialog.open) renderDialog();
    else root.querySelector('[data-action="customise"]')?.focus();
  }
}

function moveWidget(id, offset) {
  const position = view.widgets.findIndex(item => item.id === id);
  const destination = position + offset;
  if (position < 0 || destination < 0 || destination >= view.widgets.length) return;
  [view.widgets[position], view.widgets[destination]] = [view.widgets[destination], view.widgets[position]];
  renderDialog();
  const buttons = [...dialog.querySelectorAll('button[data-id]')].filter(control => control.dataset.id === id);
  const action = offset > 0 ? 'widget-down' : 'widget-up';
  (buttons.find(control => control.dataset.action === action && !control.disabled) ||
    buttons.find(control => !control.disabled))?.focus();
}

function closeNavigationDialog() {
  clearNavigationDrag();
  endDialog();
  root.querySelector('[data-action="reorder-navigation"]')?.focus({ preventScroll: true });
}

async function saveNavigationLayout() {
  const unnamed = view.navigationLayout.find(item => typeof item !== 'string' && !item.name.trim());
  if (unnamed) {
    view.dialogError = 'Enter a name for every sidebar section.';
    renderNavigationMove(unnamed.id, 'navigation-rename');
    return;
  }
  view.busy = 'navigation';
  view.dialogError = '';
  renderDialog();
  try {
    state = await request('settings', { navigationLayout: view.navigationLayout });
    const previous = root.querySelector('.sidebar');
    if (previous) {
      const active = previous.querySelector('.nav-item[aria-current="page"]')?.dataset.page;
      const scroll = previous.scrollTop;
      previous.outerHTML = sidebar(state, active, view.apiCredits);
      root.querySelector('.sidebar').scrollTop = scroll;
    }
    closeNavigationDialog();
  } catch (error) {
    view.dialogError = exceptionMessage(error);
  } finally {
    view.busy = '';
    if (view.dialogType === 'navigation') {
      renderDialog();
      dialog.querySelector('[data-action="navigation-save"]')?.focus();
    }
  }
}

function renderNavigationMove(id, action) {
  const scroll = dialog.scrollTop;
  renderDialog();
  dialog.scrollTop = scroll;
  const row = dialog.querySelector(`[data-nav-order-id="${id}"]`);
  (row?.querySelector(`[data-action="${action}"]:not(:disabled)`) ||
    row?.querySelector('button:not(:disabled)'))?.focus();
}

function navigationSiblings(id) {
  const rootEntries = view.navigationLayout;
  if (rootEntries.some(entry => navigationEntryId(entry) === id)) return rootEntries;
  return rootEntries.find(entry => typeof entry !== 'string' && entry.pages.includes(id))?.pages;
}

function moveNavigationSection(id, offset) {
  const siblings = navigationSiblings(id);
  const position = siblings?.findIndex(entry => navigationEntryId(entry) === id) ?? -1;
  const destination = position + offset;
  if (position < 0 || destination < 0 || destination >= siblings.length) return;
  [siblings[position], siblings[destination]] = [siblings[destination], siblings[position]];
  renderNavigationMove(id, offset < 0 ? 'navigation-up' : 'navigation-down');
}

function moveNavigationPage(id, parent) {
  const siblings = navigationSiblings(id);
  const layout = view.navigationLayout;
  const destination = parent ? layout.find(entry => navigationEntryId(entry) === parent)?.pages : layout;
  if (!siblings || !destination || destination === siblings) return;
  const origin = layout.findIndex(entry => entry.pages === siblings);
  siblings.splice(siblings.indexOf(id), 1);
  destination.splice(parent ? destination.length : origin + 1, 0, id);
  renderNavigationMove(id, 'navigation-parent');
}

function addNavigationSection(name) {
  const ids = new Set(view.navigationLayout.map(navigationEntryId));
  let sequence = 1;
  while (ids.has(`section-${sequence}`)) sequence += 1;
  const id = `section-${sequence}`;
  view.navigationLayout.push({ id, name, pages: [], collapsed: false });
  renderNavigationMove(id, 'navigation-rename');
}

function deleteNavigationSection(id) {
  const position = view.navigationLayout.findIndex(entry => navigationEntryId(entry) === id);
  const section = view.navigationLayout[position];
  if (!section || !/^section-[1-9][0-9]*$/.test(section.id)) return;
  view.navigationLayout.splice(position, 1, ...section.pages);
  renderNavigationMove(navigationEntryId(view.navigationLayout[position] ?? view.navigationLayout.at(-1)), 'navigation-up');
}

async function toggleNavigationSection(control) {
  const layout = navigationLayout(state.settings);
  const section = layout.find(entry => navigationEntryId(entry) === control.dataset.navSection);
  if (!section) return;
  const previouslyCollapsed = section.collapsed;
  const members = document.getElementById(control.getAttribute('aria-controls'));
  const errorLine = root.querySelector('[data-navigation-error]');
  section.collapsed = !previouslyCollapsed;
  control.setAttribute('aria-expanded', String(!section.collapsed));
  members.hidden = section.collapsed;
  errorLine.hidden = true;
  view.busy = 'navigation';
  try {
    state = await request('settings', { navigationLayout: layout });
  } catch (error) {
    control.setAttribute('aria-expanded', String(!previouslyCollapsed));
    members.hidden = previouslyCollapsed;
    errorLine.hidden = false;
    errorLine.textContent = exceptionMessage(error);
  } finally {
    view.busy = '';
  }
}

function clearNavigationDrag() {
  draggedNavigationId = null;
  dialog.querySelector('[data-nav-dragging]')?.removeAttribute('data-nav-dragging');
  dialog.querySelector('[data-nav-drop]')?.removeAttribute('data-nav-drop');
}

function navigationDropTarget(event) {
  if (view.dialogType !== 'navigation' || view.busy || !draggedNavigationId) return null;
  const row = event.target.closest('[data-nav-order-id]');
  if (!row || row.dataset.navOrderId === draggedNavigationId) return null;
  const origin = dialog.querySelector('[data-nav-dragging]');
  if (row.dataset.navParent !== origin?.dataset.navParent) return null;
  const bounds = row.getBoundingClientRect();
  return { row, after: event.clientY > bounds.top + bounds.height / 2 };
}

root.addEventListener('input', event => {
  const control = event.target;
  if (!(control instanceof HTMLInputElement)) return;
  if (control.hasAttribute('data-event-preference-search')) {
    view.eventTypeSearch = control.value;
    const query = control.value.trim().toLocaleLowerCase();
    let matched = false;
    for (const row of root.querySelectorAll('[data-event-type-option]')) {
      row.hidden = !row.textContent.toLocaleLowerCase().includes(query);
      matched ||= !row.hidden;
    }
    root.querySelector('[data-event-type-empty]').hidden = matched;
    return;
  }
  const form = control.form?.dataset.form;
  if (control.name === 'databasePath') {
    const isSetup = form === 'probe-database';
    const hadProbe = Boolean(view.probe);
    changePath(control.value, isSetup);
    if (isSetup && hadProbe && !view.probe) {
      const caret = control.selectionStart;
      render();
      const field = root.querySelector('[name="databasePath"]');
      field?.focus();
      field?.setSelectionRange(caret, caret);
    }
  } else if (form === 'save-api-credits') {
    view.apiCreditAmount = control.value;
  } else if (form === 'import-campaign' || form === 'save-branding') {
    view.branding = { ...emptyBranding, ...state.settings?.branding, ...view.branding, [control.name]: control.value };
  }
});

root.addEventListener('change', event => {
  const control = event.target;
  if (view.busy || !control.dataset?.change) return;
  switch (control.dataset.change) {
    case 'setup-game':
      selectGame(Number(control.value));
      render();
      root.querySelector('#setup-game')?.focus();
      break;
    case 'setup-race':
      view.raceId = Number(control.value);
      view.branding = null;
      break;
    case 'model-choice':
      view.dossierPreferences = modelPreferences(new FormData(control.form));
      root.querySelector(`#${control.name}-detail`).textContent = control.selectedOptions[0]?.dataset.modelDetail || '';
      break;
    case 'motion':
      void saveSettings({ appearance: { reduceMotion: control.checked } }, 'Appearance saved.');
      break;
    case 'event-category':
      void saveEventCategory(control.dataset.eventKind, !control.checked);
      break;
    case 'hide-unassigned-personnel':
      void saveSettings({ events: { hideUnassignedPersonnel: control.checked } }, 'Event suggestions updated.')
        .then(() => root.querySelector('[data-change="hide-unassigned-personnel"]')?.focus());
      break;
    case 'show-civilian-shipping':
      void saveSettings({ naval: { showCivilianShipping: control.checked } }, 'Naval Organisation preferences saved.')
        .then(() => root.querySelector('[data-change="show-civilian-shipping"]')?.focus());
      break;
    case 'show-empty-colonies':
      void saveSettings({ colonies: { showEmptyColonies: control.checked } }, 'Colony preferences saved.')
        .then(() => root.querySelector('[data-change="show-empty-colonies"]')?.focus());
      break;
    case 'sync-notifications':
      void saveSettings({ notifications: { syncResults: control.checked } }, 'Notification preferences saved.');
      break;
  }
});

root.addEventListener('submit', event => {
  if (event.target.closest('.exploration-mount')) return;
  event.preventDefault();
  if (view.busy) return;
  const form = event.target;
  const values = new FormData(form);
  switch (form.dataset.form) {
    case 'probe-database':
      void probeDatabase(String(values.get('databasePath')).trim());
      break;
    case 'import-campaign':
      void importCampaign(form);
      break;
    case 'save-database':
      void saveSettings({ databasePath: String(values.get('databasePath')).trim() }, 'Database location saved. Select Sync when you want to import it.');
      break;
    case 'save-dossier-settings':
      view.dossierPreferences = modelPreferences(values);
      view.modelStatus = '';
      void saveSettings({ dossier: view.dossierPreferences }, 'Dossier and artwork settings saved.');
      break;
    case 'save-api-credits':
      void saveApiCredits(String(values.get('amountUsd') ?? '').trim());
      break;
    case 'save-branding': {
      view.branding = readBranding(form);
      try {
        void saveSettings({ branding: validBranding(view.branding) }, 'Civilisation identity saved.');
      } catch (error) {
        view.error = exceptionMessage(error);
        view.message = '';
        render();
      }
      break;
    }
    case 'save-report-settings': {
      const classifications = {};
      for (const [name, value] of values) {
        if (name.startsWith('classification-')) classifications[name.slice('classification-'.length)] = String(value).trim();
      }
      void saveSettings({ branding: { classifications, letterhead: String(values.get('letterhead') ?? '').trim(),
        reportPrefix: String(values.get('reportPrefix') ?? '').trim(), reportNumberWidth: Number(values.get('reportNumberWidth')),
        reportNextNumber: Number(values.get('reportNextNumber')) } }, 'Report settings saved.');
      break;
    }
    case 'save-backup-settings':
      void saveSettings({ backups: { automatic: values.has('automatic'), retention: Number(values.get('retention')) } }, 'Backup preferences saved.');
      break;
  }
});

root.addEventListener('click', event => {
  const section = event.target.closest('[data-settings-section]');
  if (section) {
    event.preventDefault();
    document.getElementById(`settings-${section.dataset.settingsSection}`)?.scrollIntoView({ block: 'start' });
    return;
  }
  const control = event.target.closest('button[data-action]');
  if (!control || view.busy || control.closest('.exploration-mount')) return;
  switch (control.dataset.action) {
    case 'retry':
      void initialise();
      break;
    case 'browse-setup':
    case 'browse-settings':
      void chooseDatabase();
      break;
    case 'refresh-models':
      void refreshModels(control.form);
      break;
    case 'open-api-billing':
      void window.archive.openApiBilling().catch(error => {
        view.error = exceptionMessage(error);
        render();
      });
      break;
    case 'setup-next':
      if (!activePlayer()) return;
      view.branding ??= fromIdentity(activePlayer(), activeGame());
      view.step = 2;
      clearFeedback();
      render({ focusHeading: true });
      break;
    case 'setup-back':
      view.step = 1;
      clearFeedback();
      render({ focusHeading: true });
      break;
    case 'navigate':
      if (control.dataset.page === 'history') openHistory();
      else if (control.dataset.page === 'events') openEvent();
      else navigate(control.dataset.page);
      break;
    case 'sync':
      void sync();
      break;
    case 'summary':
      openDialog('summary');
      break;
    case 'customise':
      openDialog('widgets');
      break;
    case 'reorder-navigation':
      openDialog('navigation');
      break;
    case 'navigation-toggle':
      void toggleNavigationSection(control);
      break;
    case 'backup-list':
    case 'backup-create':
    case 'backup-pick':
    case 'backup-inspect':
    case 'backup-export':
      void backupAction(control.dataset.action, control.dataset.backupId);
      break;
    case 'choose-emblem':
      void chooseEmblem();
      break;
    case 'remove-emblem':
      void saveSettings({ brandingEmblemPath: null }, 'Civilisation emblem removed.');
      break;
    case 'identity-approve':
    case 'identity-reject':
      reviewIdentity(control.dataset.identityField, control.dataset.action.slice('identity-'.length));
      break;
  }
});

document.addEventListener('keydown', event => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && state?.configured && !view.busy && !dialog.open) {
    event.preventDefault();
    if (view.page === 'search') root.querySelector('#archive-search-query')?.focus();
    else navigate('search');
  }
});

dialog.addEventListener('change', event => {
  const control = event.target;
  if (control.dataset?.action === 'navigation-parent' && !view.busy && view.dialogType === 'navigation') {
    moveNavigationPage(control.closest('[data-nav-order-id]').dataset.navOrderId, control.value);
    return;
  }
  if (control.dataset?.change !== 'widget-visibility' || view.busy) return;
  const widget = view.widgets.find(item => item.id === control.dataset.id);
  if (widget) widget.visible = control.checked;
});

dialog.addEventListener('input', event => {
  const control = event.target;
  if (!control.matches('[data-nav-rename]') || view.dialogType !== 'navigation' || view.busy) return;
  const id = control.closest('[data-nav-order-id]').dataset.navOrderId;
  const section = view.navigationLayout.find(entry => navigationEntryId(entry) === id);
  section.name = control.value;
  for (const option of dialog.querySelectorAll('select[data-action="navigation-parent"] option')) {
    if (option.value === id) option.textContent = section.name.trim() || 'Unnamed section';
  }
});

dialog.addEventListener('submit', event => {
  const form = event.target;
  if (form.dataset.form !== 'navigation-add' || view.dialogType !== 'navigation') return;
  event.preventDefault();
  if (view.busy) return;
  const field = form.elements.sectionName;
  const name = field.value.trim();
  if (!name) {
    field.value = '';
    field.reportValidity();
    return;
  }
  addNavigationSection(name);
});

dialog.addEventListener('click', event => {
  const control = event.target.closest('button[data-action]');
  if (!control || view.busy) return;
  switch (control.dataset.action) {
    case 'close-dialog':
      if (view.dialogType === 'navigation') closeNavigationDialog();
      else endDialog();
      break;
    case 'backup-restore':
      void restoreBackup();
      break;
    case 'open-review-dossier':
      endDialog();
      openDossier(Number(control.dataset.systemId), Number(control.dataset.bodyId));
      break;
    case 'open-sync-event':
      endDialog();
      openEvent(control.dataset.eventId);
      break;
    case 'widget-up':
      moveWidget(control.dataset.id, -1);
      break;
    case 'widget-down':
      moveWidget(control.dataset.id, 1);
      break;
    case 'widgets-reset':
      view.widgets = defaultWidgets();
      renderDialog();
      dialog.querySelector('[data-action="widgets-reset"]')?.focus();
      break;
    case 'widgets-save':
      void saveWidgetLayout();
      break;
    case 'navigation-up':
    case 'navigation-down':
      moveNavigationSection(control.closest('[data-nav-order-id]').dataset.navOrderId,
        control.dataset.action === 'navigation-up' ? -1 : 1);
      break;
    case 'navigation-reset':
      view.navigationLayout = navigationLayout();
      renderDialog();
      dialog.querySelector('[data-action="navigation-reset"]')?.focus();
      break;
    case 'navigation-delete':
      deleteNavigationSection(control.closest('[data-nav-order-id]').dataset.navOrderId);
      break;
    case 'navigation-save':
      void saveNavigationLayout();
      break;
  }
});

dialog.addEventListener('dragstart', event => {
  const row = event.target.closest('[data-nav-order-id]');
  if (!row || view.dialogType !== 'navigation' || view.busy || !event.dataTransfer ||
      event.target.closest('input, select, button')) return;
  draggedNavigationId = row.dataset.navOrderId;
  event.dataTransfer.setData('text/plain', draggedNavigationId);
  event.dataTransfer.effectAllowed = 'move';
  row.setAttribute('data-nav-dragging', '');
});

dialog.addEventListener('dragover', event => {
  dialog.querySelector('[data-nav-drop]')?.removeAttribute('data-nav-drop');
  const target = navigationDropTarget(event);
  if (!target) return;
  event.preventDefault();
  event.dataTransfer.dropEffect = 'move';
  target.row.dataset.navDrop = target.after ? 'after' : 'before';
});

dialog.addEventListener('drop', event => {
  const target = navigationDropTarget(event);
  if (!target) return;
  event.preventDefault();
  const id = draggedNavigationId;
  const siblings = navigationSiblings(id);
  const [entry] = siblings.splice(siblings.findIndex(item => navigationEntryId(item) === id), 1);
  siblings.splice(siblings.findIndex(item => navigationEntryId(item) === target.row.dataset.navOrderId)
    + Number(target.after), 0, entry);
  clearNavigationDrag();
  renderNavigationMove(id, target.after ? 'navigation-down' : 'navigation-up');
});

dialog.addEventListener('dragend', clearNavigationDrag);

dialog.addEventListener('cancel', event => {
  if (view.busy) {
    event.preventDefault();
  } else if (view.dialogType === 'navigation') {
    event.preventDefault();
    closeNavigationDialog();
  }
});

void initialise();
