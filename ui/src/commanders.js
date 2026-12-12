import { escapeText as escape, icon } from './views.js';
import { createAcademiesView } from './academies.js';

const branches = new Map([
  ['naval', 'Naval Commanders'], ['ground', 'Ground Force Commanders'],
  ['scientist', 'Scientists'], ['administrator', 'Administrators'],
  ['other', 'Other Personnel'], ['retired', 'Retired and deceased'],
]);
const statuses = { active: 'Active', retired: 'Retired', deceased: 'Deceased' };
const postingIcons = { 'naval-command': 'naval', fleet: 'fleet', ship: 'fleet', colony: 'colonies', system: 'system', sector: 'sectors' };
const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 });
const order = new Intl.Collator('en-GB', { sensitivity: 'base', numeric: true });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });

function validId(id) {
  return Number.isSafeInteger(id) && id > 0;
}

export function commanderLink(name, commanderId) {
  return name && validId(commanderId)
    ? '<button type="button" class="commander-link" data-commander-link="' + commanderId + '">'
      + escape(name) + icon('chevron', 13) + '</button>'
    : escape(name);
}

function date(value) {
  if (!value) return '';
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? String(value) : calendar.format(parsed);
}

function groupFor(commander) {
  if (['retired', 'deceased'].includes(commander.status)) return 'retired';
  return branches.has(commander.branch) ? commander.branch : 'other';
}

function groupTitle(commander, branch) {
  if (branch === 'scientist') return commander.specialty || 'Unspecified speciality';
  if (branch === 'administrator') return Number.isFinite(commander.administrationRating)
    ? 'Administration rating ' + number.format(commander.administrationRating) : 'Unspecified administration rating';
  if (branch === 'retired') return statuses[commander.status];
  return commander.rank || 'Unspecified rank';
}

function groupBy(items, getKey) {
  const groups = new Map();
  for (const item of items) {
    const key = getKey(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return groups;
}

function sortRank(left, right, branch) {
  if (branch === 'administrator') return (right.administrationRating ?? -1) - (left.administrationRating ?? -1);
  if (branch === 'naval' || branch === 'ground') {
    return (left.rankPriority ?? Number.MAX_SAFE_INTEGER) - (right.rankPriority ?? Number.MAX_SAFE_INTEGER);
  }
  return 0;
}

function button(action, label, glyph, attributes = '', style = '') {
  return '<button type="button" class="button ' + style + '" data-commanders-action="' + action + '"' + attributes + '>'
    + icon(glyph, 16) + '<span>' + escape(label) + '</span></button>';
}

function facts(rows) {
  const entries = rows.filter(([, value]) => value !== '' && value != null);
  return entries.length ? '<dl class="commander-facts">' + entries.map(([label, value]) => '<div><dt>'
    + escape(label) + '</dt><dd>' + escape(value) + '</dd></div>').join('') + '</dl>' : '';
}

function card(title, glyph, content, emptyText, wide = false) {
  return '<section class="widget commander-card' + (wide ? ' commander-card-wide' : '') + '">'
    + '<div class="widget-header">' + icon(glyph, 16) + '<h3>' + escape(title) + '</h3></div>'
    + (content || '<p class="commander-muted">' + escape(emptyText) + '</p>') + '</section>';
}

function skillValue(skill) {
  return Number.isFinite(skill.value) ? number.format(skill.value) + (skill.unit || '') : skill.value;
}

function timeline(items) {
  if (!items.length) return '';
  return '<ol class="commander-timeline">' + items.map(item =>
    '<li><span>' + escape(date(item.date) || 'Date unavailable') + '</span><p>' + escape(item.description) + '</p></li>',
  ).join('') + '</ol>';
}

function medals(items) {
  if (!items.length) return '';
  return '<ul class="commander-medals">' + items.map(item => '<li>' + icon('shield', 18)
    + '<div><strong>' + escape(item.name) + (item.count > 1 ? ' × ' + number.format(item.count) : '') + '</strong>'
    + (item.date ? '<span>' + escape(date(item.date)) + '</span>' : '')
    + (item.reason ? '<p>' + escape(item.reason) + '</p>' : '')
    + (item.description ? '<p>' + escape(item.description) + '</p>' : '') + '</div></li>').join('') + '</ul>';
}

function postings(profile) {
  return (profile?.links ?? []).filter(link => Object.hasOwn(postingIcons, link.kind));
}

function origins(profile) {
  const origin = profile.origin;
  const editable = profile.status === 'active' && (origin?.source === 'archive-lore' || profile.originDeleted);
  return facts([
    ['Homeworld · Archive lore', origin?.world ?? (profile.originDeleted ? 'Deleted' : 'Unavailable')],
    ['Graduation world', profile.graduationWorld ?? 'Unavailable'],
    ['Academy', profile.education],
    ['Aurora origin record', profile.homeworld === profile.graduationWorld ? '' : profile.homeworld],
  ]) + (origin?.biography ? '<p class="commander-muted">' + escape(origin.biography) + '</p>' : '')
    + (editable ? '<div class="commander-actions">'
      + button('regenerate-origin', 'Regenerate origin', 'refresh')
      + (origin ? button('delete-origin', 'Delete origin', 'close', '', 'button-text') : '')
      + '</div><dialog data-origin-dialog aria-labelledby="origin-title"></dialog>' : '');
}

function traits(profile) {
  const names = profile.traits ?? [];
  if (!names.length) return '';
  const lore = new Map((profile.traitLore ?? []).filter(item => typeof item?.narrative === 'string' && item.narrative.trim())
    .map(item => [item.trait, item.narrative]));
  const hasLore = names.some(name => lore.has(name));
  return (hasLore ? '<p class="commander-muted">Trait names come from Aurora. The vignettes are Archive lore.</p>' : '')
    + '<ul class="commander-traits' + (hasLore ? ' commander-traits-with-lore' : '') + '">'
    + names.map(name => {
      const narrative = lore.get(name);
      return '<li><strong>' + escape(name) + '</strong>'
        + (narrative ? '<p>' + escape(narrative) + '</p>' : '') + '</li>';
    }).join('') + '</ul>';
}

function commanderCard(record) {
  const profile = record.commander;
  const branch = branches.get(profile.branch);
  const role = [profile.rank || profile.specialty, branch, statuses[profile.status]].filter(Boolean).join(' · ');
  const careerNotes = [profile.storyCharacter ? 'Story character' : '', profile.doNotPromote ? 'Do not promote' : ''].filter(Boolean);
  const links = postings(profile);
  const postingButtons = links.length ? '<div class="commander-actions">' + links.map((link, index) =>
    button('posting', link.label, postingIcons[link.kind], ' data-link-index="' + index + '"', 'button-text'),
  ).join('') + '</div>' : '';
  return '<article class="commander-record"><header class="widget commander-hero"><div class="commander-identity">'
    + '<div class="commander-insignia" aria-hidden="true">' + icon('commanders', 26) + '</div>'
    + '<div><p class="commander-role">' + escape(role) + '</p><h2 id="commander-name" tabindex="-1">' + escape(profile.name) + '</h2>'
    + (profile.assignment ? '<p class="commander-posting">' + escape(profile.assignment) + '</p>' : '') + '</div></div>'
    + '<div class="commander-actions">' + button('report', 'Commander reports', 'history')
    + button('artwork', 'Commander artwork', 'image') + '</div></header>'
    + '<div class="commander-card-grid">'
    + card('Service record', 'commanders', facts([
      ['Assignment', profile.assignment || (profile.assigned === false && profile.status === 'active' ? 'Unassigned' : '')],
      ['Speciality', profile.specialty], ['Administration rating', profile.administrationRating],
      ['Age', Number.isFinite(profile.ageYears) ? number.format(profile.ageYears) + ' years' : ''],
      ['Health', profile.health], ['Career start', date(profile.careerStartDate)], ['Retirement', date(profile.retirementDate)],
      ['Death', date(profile.deathDate)], ['Personnel flags', careerNotes.join(', ')],
    ]) + postingButtons, 'No service details were recorded.')
    + card('Origins and backstory', 'system', origins(profile), 'No origin details are available.')
    + card('Skills and bonuses', 'sliders', facts((profile.skills ?? []).map(skill => [skill.name, skillValue(skill)])), 'No skills were recorded.')
    + card('Traits', 'search', traits(profile), 'No traits were recorded.')
    + card('Medals', 'shield', medals(profile.medals ?? []), 'No medals were recorded.')
    + card('Career history', 'history', timeline(profile.timeline ?? []), 'No career entries were recorded.', true)
    + '</div></article>';
}

export function createCommandersView({
  request, onSelect, onOpenReport, onOpenArtwork, onOpenPosting, onOpenAcademyReport, onOpenCommander,
}) {
  const academies = createAcademiesView({
    request, onOpenReport: onOpenAcademyReport, onOpenArtwork, onOpenCommander,
  });
  let root, panel, people, list, detail, profile, selected, revision, campaignKey;
  let section = 'personnel';
  let indexSequence = 0;
  let profileSequence = 0;
  let query = '';
  let branch = '';
  const groupState = new Map();

  function message(title, text, retry = '') {
    return '<section class="widget commander-card" role="' + (retry ? 'alert' : 'status') + '"><h2>'
      + escape(title) + '</h2><p class="commander-muted">' + escape(text) + '</p>'
      + (retry ? button(retry, 'Try again', 'refresh', '', 'button-text') : '') + '</section>';
  }

  function drawDirectory() {
    const search = query.toLowerCase().trim();
    const matches = people.filter(person => (branch ? groupFor(person) === branch : person.status === 'active') && (!search
      || [person.name, person.rank, person.rankAbbreviation, person.specialty, person.assignment, statuses[person.status]]
        .filter(Boolean).join(' ').toLowerCase().includes(search)));
    const grouped = groupBy(matches, groupFor);
    list.innerHTML = '<p class="commander-directory-count" role="status">' + number.format(matches.length)
      + (matches.length === 1 ? ' commander' : ' commanders') + '</p>'
      + ([...branches].map(([key, label]) => {
        if (!grouped.has(key)) return '';
        const groups = [...groupBy(grouped.get(key), person => groupTitle(person, key))];
        groups.sort(([a, first], [b, second]) => sortRank(first[0], second[0], key) || order.compare(a, b));
        const markup = groups.map(([title, members], index) => {
          const groupKey = key + ':' + title;
          const active = members.some(person => person.commanderId === selected);
          const expanded = Boolean(search) || active || (groupState.get(groupKey) ?? (Boolean(branch) && index === 0));
          return '<details class="commander-group" data-commanders-group="' + escape(groupKey) + '"' + (expanded ? ' open' : '') + '>'
            + '<summary>' + escape(title) + '<span>' + number.format(members.length) + '</span></summary><ul>'
            + members.map(person => '<li><button type="button" class="commander-entry" data-commanders-action="select" data-commander-id="'
              + person.commanderId + '"' + (person.commanderId === selected ? ' aria-current="true"' : '') + '><span>'
              + escape(person.name) + '</span>' + (person.assignment ? '<small>' + escape(person.assignment) + '</small>' : '')
              + '</button></li>').join('') + '</ul></details>';
        }).join('');
        return '<section class="commander-branch"><h3>' + escape(label) + '</h3>' + markup + '</section>';
      }).join('') || '<p class="commander-muted">' + (!branch && !search ? 'No active commanders.' : 'No commanders match the filters.') + '</p>');
  }

  function clearSelection() {
    profileSequence++;
    profile = selected = null;
    onSelect?.(null);
    detail.innerHTML = message('Select a commander', 'Choose a personnel record to view the commander’s service, skills and career history.');
  }

  async function select(commanderId, focus = false) {
    const token = ++profileSequence;
    selected = commanderId;
    profile = null;
    onSelect?.(selected);
    drawDirectory();
    if (focus) list.querySelector('[data-commander-id="' + selected + '"]')?.focus({ preventScroll: true });
    detail.innerHTML = message('Loading commander', 'Reading the latest personnel snapshot.');
    try {
      const result = await request('commander', { commanderId });
      if (token !== profileSequence) return;
      profile = result.commander ?? null;
      detail.innerHTML = profile ? commanderCard(result)
        : message('Commander unavailable', 'This record is unavailable in the current personnel snapshot.');
    } catch (error) {
      if (token === profileSequence) detail.innerHTML = message('Unable to load commander',
        error?.message || 'The Archive could not read this personnel record.', 'retry-profile');
    }
  }

  async function load(revealCommander = false) {
    const token = ++indexSequence;
    panel.innerHTML = message('Loading commanders', 'Reading the latest personnel snapshot.');
    try {
      const result = await request('commanders', { includeFormer: true });
      if (token !== indexSequence) return;
      if (result.status === 'syncRequired') {
        panel.innerHTML = message('Awaiting commander sync', 'Save your game in Aurora, then select Sync to import the personnel directory.');
        return;
      }
      if (result.status !== 'ready') {
        panel.innerHTML = message('Personnel data unavailable', 'The synced save has no supported personnel directory.');
        return;
      }
      people = (result.commanders ?? []).filter(person => validId(person.commanderId))
        .sort((left, right) => order.compare(left.name, right.name));
      if (!people.length) {
        panel.innerHTML = message('No commanders available', 'The synced save has no personnel records to display.');
        return;
      }
      const selectedPerson = people.find(person => person.commanderId === selected);
      if (revealCommander && selectedPerson && groupFor(selectedPerson) === 'retired') branch = 'retired';
      panel.innerHTML = (result.gameDate ? '<p class="commander-snapshot">' + icon('history', 16)
        + ' Snapshot dated ' + escape(date(result.gameDate)) + '</p>' : '')
        + '<div class="commander-layout"><section class="widget commander-directory" aria-labelledby="commander-directory-heading">'
        + '<div class="widget-header">' + icon('commanders', 18) + '<h2 id="commander-directory-heading">Personnel directory</h2></div>'
        + '<div class="commander-filters"><label class="form-field"><span>Find a commander</span>'
        + '<input type="search" data-commanders-search spellcheck="false" autocomplete="off" placeholder="Name, rank or assignment" value="'
        + escape(query) + '"></label><label class="form-field"><span>Service branch</span><select data-commanders-branch>'
        + '<option value="">All active branches</option>' + [...branches].map(([key, label]) => '<option value="' + key + '"'
          + (key === branch ? ' selected' : '') + '>' + escape(label) + '</option>').join('') + '</select></label></div>'
        + '<div class="commander-directory-list" data-commanders-list></div></section><div data-commanders-detail></div></div>';
      list = panel.querySelector('[data-commanders-list]');
      detail = panel.querySelector('[data-commanders-detail]');
      if (selectedPerson && (groupFor(selectedPerson) === 'retired') === (branch === 'retired')) void select(selected);
      else {
        clearSelection();
        drawDirectory();
      }
    } catch (error) {
      if (token === indexSequence) panel.innerHTML = message('Unable to load commanders',
        error?.message || 'The Archive could not read the personnel directory.', 'retry-directory');
    }
  }

  function filter(event) {
    if (event.target.matches('[data-commanders-search]')) query = event.target.value;
    else if (event.target.matches('[data-commanders-branch]')) {
      const next = event.target.value;
      if ((branch === 'retired') !== (next === 'retired')) clearSelection();
      branch = next;
    }
    else return;
    list.scrollTop = 0;
    drawDirectory();
  }

  function showSection(next, revealCommander = false) {
    indexSequence++;
    profileSequence++;
    academies.unmount();
    section = next;
    root.querySelectorAll('[data-commanders-section]').forEach(control => {
      control.setAttribute('aria-pressed', String(control.dataset.commandersSection === section));
    });
    if (section === 'academies') academies.mount(panel);
    else void load(revealCommander);
  }

  function confirmOrigin(action) {
    const dialog = detail.querySelector('[data-origin-dialog]');
    if (!dialog || dialog.open || profile?.commanderId !== selected) return;
    const token = profileSequence;
    const commanderId = selected;
    const deleting = action === 'delete';
    const label = deleting ? 'Delete origin' : 'Regenerate origin';
    const description = deleting
      ? 'Remove the generated homeworld and backstory. They will stay deleted through Sync until you regenerate them.'
      : 'Write a new backstory and choose a different eligible inhabited world if one is available.';
    dialog.innerHTML = '<header class="dialog-header"><h2 id="origin-title">' + label + '?</h2></header>'
      + '<div class="dialog-content"><p><strong>' + escape(profile.name) + '</strong></p><p>' + description + '</p>'
      + '<p>Aurora, service records, saved reports and artwork stay unchanged.</p><p hidden role="alert"></p></div>'
      + '<footer class="dialog-actions"><button type="button" class="button" autofocus>Cancel</button>'
      + '<button type="button" class="button" data-origin-confirm>' + label + '</button></footer>';
    const cancel = dialog.querySelector('[autofocus]');
    const submit = dialog.querySelector('[data-origin-confirm]');
    cancel.onclick = () => dialog.close();
    dialog.oncancel = event => { if (submit.disabled) event.preventDefault(); };
    submit.onclick = async () => {
      if (!dialog.open || submit.disabled || token !== profileSequence) return;
      cancel.disabled = submit.disabled = true;
      try {
        const result = await request('updateCommanderOrigin', { commanderId, action, confirmDeletion: true });
        if (token !== profileSequence) return;
        dialog.close();
        profile = result.commander;
        detail.innerHTML = commanderCard(result);
        detail.querySelector('[data-commanders-action="regenerate-origin"]')?.focus();
      } catch (error) {
        if (token !== profileSequence) return;
        const alert = dialog.querySelector('[role="alert"]');
        alert.textContent = error?.message || 'Could not save this origin.';
        alert.hidden = false;
        cancel.disabled = submit.disabled = false;
        cancel.focus();
      }
    };
    dialog.showModal();
  }

  function click(event) {
    const next = event.target.closest('[data-commanders-section]')?.dataset.commandersSection;
    if (next) {
      if (section !== next) showSection(next);
      return;
    }
    const group = event.target.closest('summary')?.parentElement;
    if (group?.dataset.commandersGroup) groupState.set(group.dataset.commandersGroup, !group.open);
    const control = event.target.closest('[data-commanders-action]');
    if (!control) return;
    switch (control.dataset.commandersAction) {
      case 'select': void select(Number(control.dataset.commanderId), true); break;
      case 'retry-profile': void select(selected); break;
      case 'retry-directory': void load(); break;
      case 'report': onOpenReport?.(selected); break;
      case 'artwork': onOpenArtwork?.('commander', selected); break;
      case 'regenerate-origin': confirmOrigin('regenerate'); break;
      case 'delete-origin': confirmOrigin('delete'); break;
      case 'posting': {
        const link = postings(profile)[Number(control.dataset.linkIndex)];
        if (link) onOpenPosting?.(link);
        break;
      }
    }
  }

  function unmount() {
    root?.removeEventListener('click', click);
    root?.removeEventListener('input', filter);
    academies.unmount();
    root = panel = list = detail = people = profile = null;
    indexSequence++;
    profileSequence++;
  }

  function mount(element, {
    revision: nextRevision, campaignKey: nextCampaign, commanderId, revealCommander, revealAcademies,
  } = {}) {
    if (element === root && revision === nextRevision && campaignKey === nextCampaign && !revealCommander && !revealAcademies) return;
    unmount();
    root = element;
    revision = nextRevision;
    selected = commanderId;
    if (campaignKey !== nextCampaign || revealCommander) {
      section = 'personnel';
      query = '';
      branch = '';
      groupState.clear();
    }
    if (revealAcademies) section = 'academies';
    campaignKey = nextCampaign;
    root.innerHTML = '<div class="commander-sections" role="group" aria-label="Commanders views">'
      + '<button type="button" class="button" data-commanders-section="personnel">'
      + icon('commanders', 16) + ' Personnel directory</button>'
      + '<button type="button" class="button" data-commanders-section="academies">'
      + icon('colonies', 16) + ' Academies</button></div><div data-commanders-panel></div>';
    panel = root.querySelector('[data-commanders-panel]');
    root.addEventListener('click', click);
    root.addEventListener('input', filter);
    showSection(section, revealCommander);
  }

  return { mount, unmount };
}
