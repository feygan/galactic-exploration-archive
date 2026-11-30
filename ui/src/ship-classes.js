import { componentsCard, designCard } from './ship.js';
import { escapeText as e, icon } from './views.js';

const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const label = parts => parts.filter(Boolean).join(' · ');

function action(id, text, symbol, style = 'button-secondary', attributes = '') {
  return `<button type="button" class="button ${style}" data-class-action="${id}" ${attributes}>${icon(symbol, 16)}<span>${e(text)}</span></button>`;
}

function notice(title, description, retry = '') {
  return `<section class="widget ship-message" role="${retry ? 'alert' : 'status'}"><h2>${e(title)}</h2>
    <p>${e(description)}</p>${retry ? action(retry, 'Try again', 'refresh') : ''}</section>`;
}

function hullLabel(count) {
  return Number.isFinite(count) ? `${number.format(count)} ${count === 1 ? 'hull' : 'hulls'}` : '';
}

function classSummary(design) {
  return label([design.hullType, design.obsolete && 'Obsolete', design.civilianShipping && 'Civilian shipping',
    hullLabel(design.activeHullCount)]);
}

function catalogue(state) {
  const date = state.gameDate && new Date(state.gameDate);
  return `<div class="ship-class-layout">
    <section class="widget ship-class-catalogue" aria-labelledby="ship-class-catalogue-title">
      <div class="widget-header">${icon('fleet', 18)}<h2 id="ship-class-catalogue-title">Design catalogue</h2></div>
      ${date && !Number.isNaN(date.getTime()) ? `<p class="ship-muted">${e(calendar.format(date))}</p>` : ''}
      <label for="ship-class-query">Find a class</label><input id="ship-class-query" type="search" autocomplete="off">
      <div class="ship-class-list" data-class-list></div>
    </section><div class="ship-class-details" data-class-details></div></div>`;
}

function roster(data) {
  const hulls = data.hulls ?? [];
  const entries = hulls.map(hull => `<li>${action('ship', hull.name, 'fleet', 'button-text', `data-ship-id="${e(hull.shipId)}"`)}
    <span>${e(label([hull.fleetName, hull.systemName]))}</span></li>`).join('');
  const empty = data.coverage?.hulls ? 'No hulls of this class appear in the current naval roster.' : 'The naval roster is unavailable.';
  return `<section class="widget ship-card" aria-labelledby="class-roster-heading"><div class="widget-header">${icon('naval', 18)}
    <h3 id="class-roster-heading">Roster${hulls.length ? ` (${number.format(hulls.length)})` : ''}</h3></div>
    ${entries ? `<ul class="ship-class-roster">${entries}</ul>` : `<p class="ship-muted">${e(empty)}</p>`}</section>`;
}

function standardArtwork(standard) {
  return `<section class="widget ship-card" aria-labelledby="class-standard-heading"><div class="widget-header">
    ${icon('image', 18)}<h3 id="class-standard-heading">Class standard artwork</h3></div>
    ${standard ? `<figure class="ship-class-standard"><div data-class-standard-preview role="status">Loading preview…</div>
      <figcaption>${e(standard.title || standard.name)}</figcaption></figure>`
    : '<p class="ship-muted">Set a class standard in Class artwork or from an individual ship’s artwork.</p>'}</section>`;
}

function detailMarkup(data) {
  const design = data.design;
  return `<section class="ship-banner" aria-labelledby="ship-class-title"><div class="ship-banner-title">
    <span class="ship-mark">${icon('fleet', 26)}</span><div><h2 id="ship-class-title">${e(design.name)}</h2>
    <p>${e(label([design.hullType, design.hullAbbreviation, design.obsolete && 'Obsolete']))}</p></div></div><div class="ship-toolbar">
    ${action('report', 'Class reports', 'reports', 'button-primary')}${action('artwork', 'Class artwork', 'image')}</div></section>
    <div class="ship-detail-grid">${designCard(design)}${standardArtwork(data.classStandard)}</div>
    ${componentsCard(data.components ?? [], data.coverage ?? {})}${roster(data)}`;
}

export function createShipClassesView({ request, onOpenClassReport, onOpenArtwork, onOpenShip, onSelectClass, previewArtwork }) {
  let root, directory, revision, campaign, routeId, selectedId, reveal;
  let directoryToken = 0, detailToken = 0, query = '';

  function matchesQuery(design) {
    const search = query.trim().toLowerCase();
    return [design.name, design.hullType, design.hullAbbreviation]
      .some(value => String(value ?? '').toLowerCase().includes(search));
  }

  function paintList() {
    const field = root.querySelector('#ship-class-query');
    if (reveal && !directory.classes.some(design => design.classId === selectedId && matchesQuery(design))) query = '';
    if (field.value !== query) field.value = query;
    const matching = directory.classes.filter(matchesQuery);
    root.querySelector('[data-class-list]').innerHTML = matching.map(design => `<button type="button" data-class-action="select"
      data-class-id="${e(design.classId)}" aria-current="${design.classId === selectedId ? 'true' : 'false'}"><strong>${e(design.name)}</strong>
      <span>${e(classSummary(design))}</span></button>`).join('') || '<p class="ship-muted">No matching classes.</p>';
    if (reveal) {
      root.querySelector('[data-class-list] [aria-current="true"]')?.scrollIntoView({ block: 'nearest' });
      reveal = false;
    }
  }

  async function preview(standard, panel, task) {
    if (!standard || !panel) return;
    try {
      const { url } = await previewArtwork({ targetKind: 'ship-class', targetId: standard.classId, fileId: standard.id });
      if (task !== detailToken) return;
      const previewUrl = new URL(url, location.href);
      if (previewUrl.origin !== location.origin || !previewUrl.pathname.startsWith('/artifacts/')) throw new Error('Invalid preview');
      const image = document.createElement('img');
      image.alt = standard.title || standard.name || 'Class standard artwork';
      image.addEventListener('error', () => { panel.textContent = 'Artwork preview unavailable.'; }, { once: true });
      image.src = previewUrl.href;
      panel.replaceChildren(image);
    } catch {
      if (task === detailToken) panel.textContent = 'Artwork preview unavailable.';
    }
  }

  async function loadClass() {
    const task = ++detailToken;
    const panel = root.querySelector('[data-class-details]');
    if (!selectedId || !panel) return;
    panel.innerHTML = notice('Loading design', 'Reading the selected class.');
    try {
      const data = await request('shipClass', { classId: selectedId });
      if (task !== detailToken) return;
      if (data?.status !== 'ready' || !data.design) {
        panel.innerHTML = notice('Class unavailable', 'Sync Aurora to refresh the ship class catalogue.');
        return;
      }
      panel.innerHTML = detailMarkup(data);
      void preview(data.classStandard, panel.querySelector('[data-class-standard-preview]'), task);
    } catch (error) {
      if (task === detailToken) panel.innerHTML = notice('Unable to load the class', error?.message || 'The class could not be read.', 'retry-class');
    }
  }

  async function loadDirectory() {
    const task = ++directoryToken;
    detailToken++;
    directory = null;
    root.innerHTML = notice('Loading ship classes', 'Reading the synced design catalogue.');
    try {
      const data = await request('shipClasses');
      if (task !== directoryToken) return;
      if (data?.status === 'syncRequired') {
        root.innerHTML = notice('Awaiting ship classes', 'Save in Aurora and select Sync to import the design catalogue.');
        return;
      }
      if (data?.status !== 'ready' || !data.classes?.length) {
        root.innerHTML = notice('No ship classes available', 'No designs are available for the selected civilisation.');
        return;
      }
      directory = data;
      selectedId = [routeId, selectedId].find(id => data.classes.some(design => design.classId === id)) ?? data.classes[0].classId;
      root.innerHTML = catalogue(data);
      paintList();
      void loadClass();
    } catch (error) {
      if (task === directoryToken) root.innerHTML = notice('Unable to load ship classes', error?.message || 'The design catalogue could not be read.', 'retry');
    }
  }

  function click(event) {
    const target = event.target.closest('[data-class-action]');
    switch (target?.dataset.classAction) {
      case 'retry': void loadDirectory(); break;
      case 'retry-class': void loadClass(); break;
      case 'report': onOpenClassReport?.(selectedId); break;
      case 'artwork': onOpenArtwork?.('ship-class', selectedId); break;
      case 'ship': onOpenShip?.(Number(target.dataset.shipId)); break;
      case 'select': {
        const id = Number(target.dataset.classId);
        if (selectedId === id) return;
        selectedId = id;
        root.querySelector('[data-class-list] [aria-current="true"]')?.setAttribute('aria-current', 'false');
        target.setAttribute('aria-current', 'true');
        onSelectClass?.(selectedId);
        void loadClass();
        break;
      }
    }
  }

  function input(event) {
    if (event.target.id !== 'ship-class-query') return;
    query = event.target.value;
    paintList();
  }

  function mount(element, { classId, revision: nextRevision, campaignKey, revealClass = false }) {
    if (element === root && nextRevision === revision && campaignKey === campaign) {
      routeId = classId;
      reveal ||= revealClass;
      if (directory && classId !== selectedId && directory.classes.some(design => design.classId === classId)) {
        selectedId = classId;
        paintList();
        void loadClass();
      } else if (directory && reveal) paintList();
      return;
    }
    unmount();
    if (campaignKey !== campaign) { query = ''; selectedId = null; }
    root = element;
    revision = nextRevision;
    campaign = campaignKey;
    routeId = classId;
    reveal = revealClass;
    root.addEventListener('click', click);
    root.addEventListener('input', input);
    void loadDirectory();
  }

  function unmount() {
    directoryToken++;
    detailToken++;
    root?.removeEventListener('click', click);
    root?.removeEventListener('input', input);
    root = directory = null;
  }

  return { mount, unmount };
}
