import { escapeText as e, icon } from './views.js';
import { briefing, metrics, openPages } from './group-overviews.js';

const group = {
  title: 'Science', icon: 'science', brief: 'Research briefing',
  pages: [
    ['terraforming', 'Terraforming', 'Plan an atmosphere, workforce and final terrain.'],
    ['archaeology', 'Archaeology', 'Trace civilisations across ruins and recovered fragments.'],
    ['xenotechnology', 'Xenotechnology', 'Follow ancient constructs from discovery to activation.'],
  ],
};
const registers = {
  science: {
    key: 'biospheres', title: 'Biosphere field guide', icon: 'biosphere', filter: 'Biochemistry',
    hint: 'Search worlds and organisms',
    empty: 'Generate an initial survey in a planetary dossier. New surveys with native organisms appear here. Existing ecological baselines stay unchanged.',
  },
  archaeology: {
    key: 'ruins', title: 'Archaeological sites', filter: 'Investigation stage',
    hint: 'Search sites, civilisations and fragments',
    empty: 'Your civilisation has no recorded sites yet. Complete geological surveys in Aurora, save the game and select Sync.',
  },
  xenotechnology: {
    key: 'constructs', title: 'Construct register', filter: 'Construct status',
    hint: 'Search constructs, worlds and research',
    empty: 'No ancient constructs have been recorded. Save in Aurora and select Sync after a discovery.',
  },
};
const labels = {
  discovered: 'Discovered', identified: 'Identified', recovering: 'Recovery underway',
  completed: 'Recovery complete', dormant: 'Dormant', active: 'Active', unknown: 'Unconfirmed',
};
const loreFields = {
  motif: 'Design and symbols', culture: 'Society', technology: 'Technology', physiology: 'Physiology',
  custom: 'Daily life', industry: 'Industry', history: 'History', legacy: 'Legacy', form: 'Physical form',
  detail: 'Field observations', interpretation: 'Interpretation', test: 'Investigation',
};
const notesFor = item => item.stage === 'active' ? { ...loreFields, response: 'Activation' } : loreFields;
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const pageSize = 8;

function date(value) {
  const day = String(value ?? '').match(/^\d{4}-\d{2}-\d{2}/)?.[0];
  const parsed = new Date(day);
  return Number.isFinite(parsed.getTime()) ? calendar.format(parsed) : '';
}
const location = item => item.bodyName || `Body ${item.bodyId}`;
const identity = item => JSON.stringify([item.systemId, item.bodyId, item.constructId]);
const builders = item => item.civilisationKey || item.civilisation;
const latest = item => item.lastProgress || item.gameDate || item.firstSeen || '';
const chronological = (a, b) => String(latest(b)).localeCompare(String(latest(a))) ||
  location(a).localeCompare(location(b), 'en-GB', { numeric: true });
const stage = item => item.chemistry || labels[item.stage] || labels.unknown;

function summary(item) {
  if (item.chemistry) return item.complexity;
  if (item.kind === 'construct') return item.lore?.designation || 'Ancient construct';
  return item.civilisation || item.description || 'Unidentified site';
}

function thumbnail(item, index, attributes = '') {
  return `<button type="button" class="sci-entry" data-sci-index="${index}" ${attributes}>
    <span class="sci-line"><strong>${e(location(item))}</strong><small>${e(stage(item))}</small></span>
    <span>${e([item.systemName, summary(item)].filter(Boolean).join(' · '))}</span>
    ${item.assigned ? '<small class="sci-assigned">Assigned in GEA</small>' : ''}
    ${item.fragments?.length ? `<small>${icon('reports', 13)} ${item.fragments.length} recovered fragment${item.fragments.length === 1 ? '' : 's'}</small>` : ''}
  </button>`;
}

function headline(data) {
  const ruins = data.ruins;
  const constructs = data.constructs;
  const active = constructs.filter(item => item.stage === 'active' && item.present !== false).length;
  const names = new Set(ruins.map(builders).filter(Boolean));
  const sites = [...ruins, ...constructs].sort(chronological);
  const focus = sites.find(site => site.present !== false || site.stage === 'completed');
  const life = data.biospheres[0];
  let text = 'Survey a world in System Explorer to build its natural history. Save in Aurora and select Sync to bring back evidence of ruins and ancient constructs.';
  if (focus) {
    const progress = focus.timeline?.at(-1)?.text || stage(focus);
    text = `${location(focus)} · ${progress}`;
  }
  if (life) {
    const subject = life.organisms?.find(o => o.role === 'Apex predator' || o.role === 'Colonial grazer') || life.organisms?.[0];
    const observation = subject ? `The ${subject.name} measures ${subject.size} and has ${subject.appearance}.` : '';
    text = [focus && text, `The field guide proposes ${life.chemistry.toLowerCase()} chemistry on ${location(life)}.`, observation]
      .filter(Boolean).join(' ');
  }
  const recovered = sites.reduce((n, site) => n + (site.fragments?.length || 0), 0);
  const stats = [
    { label: 'Living worlds', value: data.biospheres.length, detail: 'In the field guide' },
    { label: 'Ruin sites', value: ruins.length, detail: `${names.size} identified civilisation${names.size === 1 ? '' : 's'}` },
    { label: 'Ancient constructs', value: constructs.length, detail: `${active} confirmed active` },
    { label: 'Recovered fragments', value: recovered, detail: 'In the two registers' },
  ];
  const highlights = ['archaeology', 'xenotechnology'].map(page => {
    const { key, title } = registers[page];
    if (!data[key].length) return '';
    return `<section class="widget sci-highlights">
      <div class="widget-header">${icon(page, 18)}<h2>${title} · Latest progress</h2></div>
      ${data[key].slice(0, 3).map((item, i) => thumbnail(item, i, `data-sci-page="${page}"`)).join('')}
    </section>`;
  }).join('');
  return `${briefing(group, data, { text })}${metrics(stats)}${openPages(group)}
    ${highlights ? `<div class="sci-highlights-grid">${highlights}</div>` : ''}`;
}

function facts(rows) {
  return `<dl class="sci-facts">${rows.filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([label, value]) => `<div><dt>${label}</dt><dd>${e(value)}</dd></div>`).join('')}</dl>`;
}

function fieldGuide(item) {
  return `${facts([['Biochemistry', item.chemistry], ['Complexity', item.complexity],
    ['Habitat', item.habitat], ['Initial survey', date(item.initialDate || item.gameDate)]])}
    <section class="sci-notes"><h3>Natural history <small>Archive lore</small></h3>
      <p>${e(item.naturalHistory)}</p>
      ${(item.organisms || []).map(o => `<article class="sci-organism">
        <h4>${e(o.name)}</h4><small>${e([o.role, o.size].filter(Boolean).join(' · '))}</small>
        <p>It has ${e(o.appearance)}. ${e(o.behaviour)}</p>
      </article>`).join('')}
    </section>`;
}

function assignment(site, civilisations, sites) {
  const original = site.auroraCivilisation || 'Unidentified';
  const choices = civilisations.filter(c => c.civilisationKey !== site.auroraCivilisationKey);
  if (!choices.length && !site.assigned) {
    return '<p class="field-note">When Aurora identifies another civilisation, you can assign these ruins to it in GEA.</p>';
  }
  const options = choices.map(c => {
    const level = c.civilisationTechLevel != null ? ` · TL ${c.civilisationTechLevel}` : '';
    const sameName = civilisations.some(other => other !== c && other.civilisation === c.civilisation);
    const origin = sameName && sites.find(other => other.auroraCivilisationKey === c.civilisationKey);
    const suffix = sameName ? ` · ${origin ? location(origin) + ' · ' + origin.systemName : c.civilisationKey.slice(0, 6)}` : '';
    const label = `${c.civilisation}${level} · ${c.siteCount} site${c.siteCount === 1 ? '' : 's'}${suffix}`;
    return `<option value="${e(c.civilisationKey)}" ${c.civilisationKey === site.civilisationKey ? 'selected' : ''}>${e(label)}</option>`;
  });
  return `<section class="sci-assignment">
    <div class="sci-line">
      <h3>Civilisation in GEA</h3>
      ${site.assigned ? '<small class="sci-assigned">Assigned in GEA</small>' : ''}
    </div>
    <p class="field-note">Aurora records <strong>${e(original)}${site.auroraCivilisationTechLevel != null ? ` · TL ${e(site.auroraCivilisationTechLevel)}` : ''}</strong></p>
    <div class="sci-actions">
      <label class="form-field">
        <select aria-label="Civilisation in GEA" data-sci-civilisation>
          ${site.assigned ? '' : `<option value="" selected>Use Aurora · ${e(original)}</option>`}
          ${options.join('')}
        </select>
      </label>
      <button type="button" class="button" data-sci-assign disabled>Assign</button>
      ${site.assigned ? '<button type="button" class="button button-text" data-sci-restore>Restore Aurora</button>' : ''}
    </div>
    <p class="field-note">Sites assigned to the same civilisation share its history. Your choice survives Sync. Aurora and saved reports stay unchanged.</p>
  </section>`;
}

function loreTools(target, name, deleted, fragmentIndex = '') {
  const button = (action, title) => `<button type="button" class="button button-text${action === 'delete' ? ' sci-delete' : ''}"
    aria-label="${title} ${e(name)}" data-sci-edit="${action}${target}" data-sci-fragment="${fragmentIndex}">${title}</button>`;
  return `<div class="sci-actions sci-tools">
    ${button('regenerate', 'Regenerate')}
    ${deleted ? '' : button('delete', 'Delete')}
  </div>`;
}

function notes(target, title, fields, deleted, editable) {
  if (!fields.length && !deleted) return '';
  return `<section class="sci-notes" data-sci-block="${target}" tabindex="-1">
    <h3>${e(title)} <small>Archive lore</small></h3>
    ${deleted ? '<p class="field-note">This entry was deleted. Select Regenerate for a new interpretation.</p>' :
      fields.map(([label, value]) => `<p><strong>${label}</strong> ${e(value)}</p>`).join('')}
    ${editable ? loreTools(target, title, deleted) : ''}
  </section>`;
}

function siteRecord(site, items, data) {
  const ruin = site.kind === 'ruin';
  const editable = site.siteKey && !data.syncRequired;
  const absent = site.present === false && site.stage !== 'completed';
  const fields = [['First recorded', date(site.firstSeen)], ['Last progress', date(site.lastProgress)]];
  if (ruin) fields.push(['Site', site.description], [site.assigned ? 'GEA civilisation' : 'Civilisation', site.civilisation || 'Unidentified'],
    ['Technological era', site.civilisationTechLevel], ['Remaining sites', site.remainingRecoverySites]);
  else if (site.stage === 'active') fields.push(['Research field', site.researchField || 'Unrecorded'],
    ['Research bonus', Number.isFinite(site.researchBonusPercent) ? `${site.researchBonusPercent}%` : 'Unrecorded']);
  const related = ruin && site.civilisation ? items.map((candidate, i) => {
    if (candidate === site || builders(candidate) !== builders(site)) return '';
    return `<button type="button" class="button" data-sci-related="${i}">${e(location(candidate))} · ${e(candidate.systemName)} ${icon('arrow', 14)}</button>`;
  }).join('') : '';
  const lore = Object.entries(notesFor(site)).map(([key, label]) => [label, site.lore?.[key]])
    .filter(([, value]) => value);
  return `${absent ? '<p class="sci-caution">Absent from the current record. The last known evidence is preserved below.</p>' : ''}
    ${facts(fields)}
    ${ruin && editable ? assignment(site, data.civilisations || [], items) : ''}
    ${!ruin && site.stage !== 'active' ? '<p class="field-note">Research details remain sealed until Aurora confirms activation.</p>' : ''}
    ${site.timeline?.length ? `<section><h3>Discovery history${site.assigned ? ' <small>Aurora</small>' : ''}</h3><ol class="sci-log">
      ${site.timeline.map(item => `<li><time>${date(item.date)}</time><span>${e(item.text)}</span></li>`).join('')}
    </ol></section>` : ''}
    ${related ? `<section><h3>Other sites of ${e(site.civilisation)}</h3><div class="sci-actions">${related}</div></section>` : ''}
    ${notes('SiteLore', ruin ? 'Archaeological interpretation' : 'Expedition notes',
      ruin ? (site.appearance ? [['Site appearance', site.appearance]] : []) : lore, site.siteLoreDeleted, editable)}
    ${ruin && site.civilisationKey ? '<button type="button" class="button" data-sci-xeno>Open civilisation in Xenology</button>' : ''}
    ${ruin && site.civilisationKey ? notes('CivilisationLore', `${site.civilisation} · Shared history`,
      lore, site.civilisationLoreDeleted, editable) : ''}
    ${site.fragments?.length ? `<section data-sci-block="Fragment" tabindex="-1"><h3>Recovered fragments <small>Archive lore</small></h3>
      ${site.fragments.map((item, i) => `<article class="sci-fragment" data-sci-entry="${i}" tabindex="-1">
        <small>${date(item.date)}</small><h4>${e(item.title)}</h4><p>${e(item.text)}</p>
        ${editable && item.fragmentId ? loreTools('Fragment', item.title, false, i) : ''}
      </article>`).join('')}</section>` : ''}`;
}

function detail(page, item, items, data) {
  return `<header>
    <div class="sci-line"><small>${e(item.systemName)}</small><span class="sci-stage">${e(stage(item))}</span></div>
    <h2 tabindex="-1">${e(location(item))}</h2>
    ${item.kind === 'construct' ? `<p>${e(summary(item))}</p>` : ''}
    <div class="sci-actions">
      <button type="button" class="button" data-sci-dossier>${icon('reports', 16)}Planetary dossier</button>
      <button type="button" class="button button-text" data-sci-system>${icon('system', 16)}System Explorer</button>
      ${page === 'science' && item.baselineReportId ? '<button type="button" class="button sci-delete" data-sci-edit="deleteSurveyOutcome">Delete survey outcome</button>' : ''}
    </div>
  </header>
  ${page === 'science' ? fieldGuide(item) : siteRecord(item, items, data)}`;
}

function searchText(item) {
  return [location(item), item.systemName, summary(item), stage(item), item.habitat, item.naturalHistory,
    item.description, item.appearance, item.civilisationTechLevel, item.auroraCivilisation,
    item.stage === 'active' ? item.researchField : '', date(latest(item)),
    ...Object.keys(notesFor(item)).map(key => item.lore?.[key]),
    ...(item.timeline || []).map(t => t.text), ...(item.fragments || []).map(f => `${f.title} ${f.text}`),
    ...(item.organisms || []).map(o => `${o.name} ${o.role} ${o.size} ${o.appearance} ${o.behaviour}`)]
    .join(' ').toLocaleLowerCase();
}

function register(page, items, state) {
  const { title, icon: name, filter, hint, empty } = registers[page];
  const choices = [...new Set(items.map(stage))].sort();
  if (!choices.includes(state.filter)) state.filter = '';
  return `<section class="sci-register" aria-label="${title}">
    <div class="sci-heading">
      <div class="widget-header">${icon(name || page, 20)}<h2>${title}</h2></div>
      ${page !== 'science' ? `<button type="button" class="button button-text" data-group-page="science">${icon('back', 16)}Science</button>` : ''}
    </div>
    ${items.length ? `<div class="sci-controls">
      <label class="form-field"><span>Search</span><input type="search" data-sci-search placeholder="${hint}" value="${e(state.query)}"></label>
      <label class="form-field"><span>${filter}</span><select data-sci-filter><option value="">All</option>
        ${choices.map(name => `<option value="${e(name)}" ${state.filter === name ? 'selected' : ''}>${e(name)}</option>`).join('')}
      </select></label>
      <button type="button" class="button" data-sci-reset>Clear filters</button>
    </div>
    <div class="sci-layout">
      <div><p class="field-note" role="status" data-sci-count></p><div data-sci-results></div></div>
      <article class="widget sci-reader" data-sci-detail></article>
    </div>` : `<div class="widget sci-blank"><p>${empty}</p>
      <button type="button" class="button" data-group-page="system">${icon('system', 16)}System Explorer</button></div>`}
  </section>`;
}

const fresh = () => ({ query: '', filter: '', selected: null, offset: 0 });

function editChoice(site, action, fragmentIndex) {
  if (action === 'deleteSurveyOutcome') {
    return {
      operation: action, input: { bodyId: site.bodyId, reportId: site.baselineReportId, confirmDeletion: true },
      deleting: true, verb: 'Delete', name: 'survey outcome',
      scope: `Clear the current biosphere assessment for ${location(site)} in ${site.systemName}? This removes the world from the field guide. A fresh initial survey in its planetary dossier will set a new assessment for future comparisons.`,
    };
  }
  const input = { siteKey: site.siteKey, action, confirmDeletion: true };
  const deleting = action.startsWith('delete');
  const verb = deleting ? 'Delete' : 'Regenerate';
  const world = location(site);
  const target = action.slice(verb.length);
  let name, scope, focus = `[data-sci-block="${target}"]`;
  if (target === 'Fragment') {
    const fragment = site.fragments[fragmentIndex];
    input.fragmentId = fragment.fragmentId;
    name = 'fragment';
    scope = deleting
      ? `Permanently remove “${fragment.title}” from ${world}? Sync cannot recover it. Regenerate instead if you want a different fragment.`
      : `Replace “${fragment.title}” on ${world} with a new fragment for the same discovery?`;
    if (!deleting) focus = `[data-sci-entry="${fragmentIndex}"]`;
  } else if (target === 'CivilisationLore') {
    input.civilisationKey = site.civilisationKey;
    name = 'shared history';
    scope = `${verb} the shared history of ${site.civilisation} across all its sites? Site descriptions and fragments stay intact.`;
  } else {
    name = site.kind === 'ruin' ? 'site appearance' : 'construct notes';
    scope = `${verb} the ${name} for ${site.kind === 'construct' ? summary(site) + ' on ' : ''}${world}? This affects only this site. Discovery history and fragments stay intact.`;
    if (site.kind === 'construct') scope += ' This includes the expedition designation and physical description.';
  }
  return { input, deleting, verb, name, scope, focus };
}

export function createScienceView({ request, onOpenItem, onOpenSection, onOpenDossier, onOpenSystem }) {
  let root, page, key, campaign, data, state, items, index, current, listeners;
  let version = 0, saving = false, pending = null, cleared = null;
  const memory = new Map();
  const find = selector => root?.querySelector(selector);

  function showPage(focus = false) {
    const needle = state.query.trim().toLocaleLowerCase();
    const matching = index.filter(entry => (!state.filter || stage(entry.item) === state.filter) && entry.text.includes(needle));
    const position = matching.findIndex(entry => identity(entry.item) === state.selected);
    if (position >= 0) state.offset = Math.floor(position / pageSize) * pageSize;
    else if (state.offset >= matching.length) state.offset = 0;
    const visible = matching.slice(state.offset, state.offset + pageSize);
    current = (matching[position] || visible[0])?.item;
    state.selected = current ? identity(current) : null;
    find('[data-sci-count]').textContent = matching.length
      ? `${state.offset + 1}–${state.offset + visible.length} of ${matching.length}` : 'No matching records. Try another search or clear the filters.';
    find('[data-sci-results]').innerHTML = visible.map(({ item, i }) =>
      thumbnail(item, i, `aria-pressed="${item === current}"`)).join('') +
      (matching.length > pageSize ? `<div class="sci-actions">
        <button type="button" class="button" data-sci-step="-1" ${state.offset === 0 ? 'disabled' : ''}>Previous</button>
        <button type="button" class="button" data-sci-step="1" ${state.offset + pageSize >= matching.length ? 'disabled' : ''}>Next</button>
      </div>` : '');
    const reader = find('[data-sci-detail]');
    reader.hidden = !current;
    reader.innerHTML = current ? detail(page, current, items, data) : '';
    if (focus && current) reader.querySelector('h2').focus();
  }

  function draw(result, keepSelection = false) {
    data = { ...result };
    for (const { key } of Object.values(registers)) data[key] = [...(result[key] || [])].sort(chronological);
    items = data[registers[page].key];
    index = items.map((item, i) => ({ i, item, text: searchText(item) }));
    if (keepSelection) {
      const updated = index.find(entry => identity(entry.item) === state.selected);
      if (updated && !updated.text.includes(state.query.trim().toLocaleLowerCase())) state.query = '';
      if (updated && stage(updated.item) !== state.filter) state.filter = '';
    }
    const note = data.syncRequired
      ? '<p class="sci-caution" role="status">Save in Aurora and select Sync to start tracking scientific discoveries for this campaign.</p>' : '';
    root.innerHTML = `<div class="group-overview group-overview-science sci-${page}">
      ${note}${page === 'science' ? headline(data) : ''}
      ${cleared ? `<section class="widget sci-line"><p role="status">Survey outcome deleted for ${e(location(cleared))}. You can generate a fresh initial survey.</p>
        <button type="button" class="button" data-sci-cleared>Open planetary dossier</button></section>` : ''}
      ${register(page, items, state)}
      <dialog data-sci-dialog aria-labelledby="sci-confirm-title"></dialog>
    </div>`;
    if (items.length) showPage();
  }

  async function load() {
    const token = ++version;
    root.innerHTML = '<p class="widget" role="status">Reading the science records.</p>';
    try {
      const result = await request('science', {});
      if (token !== version) return;
      draw(result);
      if (cleared) find('[data-sci-cleared]')?.focus();
    } catch (error) {
      if (token !== version) return;
      const message = error?.message?.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
      root.innerHTML = `<section class="widget sci-blank" role="alert">
        ${cleared ? '<p>The survey outcome was deleted. The field guide could not refresh.</p>' : ''}
        <p>${e(message || 'The Archive could not read the science records.')}</p>
        <button type="button" class="button" data-sci-retry>Try again</button></section>`;
    }
  }

  function confirmEdit(action, fragmentIndex) {
    pending = editChoice(current, action, fragmentIndex);
    const { name, scope, verb, deleting } = pending;
    const dialog = find('[data-sci-dialog]');
    dialog.innerHTML = `<header class="dialog-header"><h2 id="sci-confirm-title">${verb} ${name}?</h2></header>
      <div class="dialog-content"><p>${e(scope)}</p><p>Aurora, saved reports and artwork stay unchanged.</p></div>
      <footer class="dialog-actions">
        <button type="button" class="button" data-sci-cancel autofocus>Cancel</button>
        <button type="button" class="button ${deleting ? 'sci-delete' : 'button-primary'}" data-sci-confirm>${verb} ${name}</button>
      </footer>`;
    dialog.showModal();
  }

  async function update({ input, focus, operation = 'updateScience' }) {
    const token = version;
    const register = find('.sci-register');
    register.inert = saving = true;
    try {
      const result = await request(operation, input);
      if (token !== version) return;
      if (operation === 'deleteSurveyOutcome') {
        cleared = { bodyId: input.bodyId, systemId: current.systemId, bodyName: current.bodyName };
        saving = false;
        return load();
      }
      draw(result, true);
      (find(focus) || find('.sci-reader h2'))?.focus();
    } catch (error) {
      if (token !== version) return;
      register.inert = false;
      const message = error?.message?.replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
      const dialog = find('[data-sci-dialog]');
      dialog.innerHTML = `<header class="dialog-header"><h2 id="sci-confirm-title">Could not save changes</h2></header>
        <div class="dialog-content" role="alert">${e(message || 'Try again after Sync.')}</div>
        <footer class="dialog-actions"><button type="button" class="button" data-sci-cancel autofocus>Close</button></footer>`;
      dialog.showModal();
    } finally {
      if (token === version) saving = false;
    }
  }

  function applyFilter(event) {
    if (event.target.matches('[data-sci-civilisation]')) {
      const apply = find('[data-sci-assign]');
      apply.disabled = event.target.value === (current.assigned ? current.civilisationKey : '');
      return;
    }
    if (event.target.matches('[data-sci-search]')) state.query = event.target.value;
    else if (event.target.matches('[data-sci-filter]')) state.filter = event.target.value;
    else return;
    state.selected = null;
    state.offset = 0;
    showPage();
  }

  function click(event) {
    const button = event.target.closest('button');
    if (!button || saving) return;
    const d = button.dataset;
    if (d.sciAssign != null || d.sciRestore != null) {
      const civilisationKey = d.sciRestore != null ? '' : find('[data-sci-civilisation]').value;
      return update({ input: { siteKey: current.siteKey, action: 'assign', civilisationKey }, focus: '[data-sci-civilisation]' });
    }
    if (d.sciEdit) return confirmEdit(d.sciEdit, d.sciFragment);
    if (d.sciCancel != null || d.sciConfirm != null) {
      const dialog = find('[data-sci-dialog]');
      if (!dialog.open) return;
      const choice = pending;
      pending = null;
      dialog.close();
      if (choice && d.sciConfirm != null) return update(choice);
      return;
    }
    if (d.sciRetry != null) return void load();
    if (d.sciCleared != null && cleared) return onOpenDossier(cleared.systemId, cleared.bodyId, null);
    if (d.groupPage) return onOpenSection(d.groupPage);
    if (d.sciDossier != null) return onOpenDossier(current.systemId, current.bodyId, current.reportId ?? null);
    if (d.sciXeno != null && current.civilisationKey) return onOpenItem({ kind: 'xenology', entryId: 'ruin:' + current.civilisationKey });
    if (d.sciSystem != null) return onOpenSystem(current.systemId, current.bodyId);
    if (d.sciPage) {
      const item = data[registers[d.sciPage].key][Number(d.sciIndex)];
      memory.set(d.sciPage, { ...fresh(), selected: identity(item) });
      return onOpenSection(d.sciPage);
    }
    if (d.sciStep) {
      state.offset = Math.max(0, state.offset + Number(d.sciStep) * pageSize);
      state.selected = null;
      showPage();
      find('[aria-pressed="true"]')?.focus();
    } else if (d.sciIndex != null) {
      state.selected = identity(items[Number(d.sciIndex)]);
      showPage(true);
    } else if (d.sciReset != null || d.sciRelated != null) {
      Object.assign(state, fresh());
      find('[data-sci-search]').value = '';
      find('[data-sci-filter]').value = '';
      if (d.sciRelated != null) state.selected = identity(items[Number(d.sciRelated)]);
      showPage(d.sciRelated != null);
      if (d.sciReset != null) find('[data-sci-search]').focus();
    }
  }

  function unmount() {
    listeners?.abort();
    version++;
    saving = false;
    pending = null;
    cleared = null;
    root = key = data = items = index = current = null;
  }

  return {
    mount(container, { group, revision, campaignKey }) {
      const next = JSON.stringify([campaignKey, revision, group]);
      if (root === container && key === next) return;
      unmount();
      if (campaign !== campaignKey) memory.clear();
      campaign = campaignKey;
      page = group;
      key = next;
      root = container;
      state = memory.get(page) || fresh();
      memory.set(page, state);
      listeners = new AbortController();
      root.addEventListener('click', click, { signal: listeners.signal });
      root.addEventListener('input', applyFilter, { signal: listeners.signal });
      void load();
    },
    unmount,
  };
}
