import { escapeText as escape, icon } from './views.js';
import { confirmOutcomeRemoval } from './outcome-removal.js';

const academyTypes = [
  ['military', 'Military'], ['science', 'Science'], ['civic', 'Civic'],
];
const nameSources = [
  ['balanced', 'Local and imagined'], ['local', 'Recorded place name'], ['imagined', 'Original name'],
];
const nameCharacters = [
  ['formal', 'Formal'], ['frontier', 'Frontier'], ['heritage', 'Heritage'],
];
const nameFormats = [
  ['academy', 'Academy'], ['college', 'College'], ['institute', 'Institute'],
];
const order = new Intl.Collator('en-GB', { sensitivity: 'base', numeric: true });
const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });

function action(name, label, glyph, style = '') {
  const type = name === 'save' ? 'submit' : 'button';
  return '<button type="' + type + '" class="button ' + style + '" data-academy-action="' + name + '">'
    + icon(glyph, 16) + '<span>' + escape(label) + '</span></button>';
}

function select(name, label, options, value) {
  return '<label class="form-field"><span>' + escape(label) + '</span><select name="' + name + '">'
    + options.map(([key, title]) => '<option value="' + key + '"' + (key === value ? ' selected' : '') + '>'
      + escape(title) + '</option>').join('') + '</select></label>';
}

function requirement(academy, type) {
  const count = academy.installationCount;
  if (type === 'military') return 'Naval officers need a rank grade of at least ' + count + '.';
  if (type === 'science' && Number.isFinite(academy.scienceRequirement)) {
    return 'Scientists need a research administration rating of at least ' + academy.scienceRequirement + '.';
  }
  if (type === 'civic') return 'Administrators need a colonial administration rating of at least ' + count + '.';
  return '';
}

function date(value) {
  if (!value) return '';
  const parsed = new Date(value);
  return Number.isNaN(parsed.valueOf()) ? String(value) : calendar.format(parsed);
}

function commander(person) {
  if (!person?.name) return 'Vacant';
  if (!Number.isSafeInteger(person.commanderId) || person.commanderId <= 0) return escape(person.name);
  return '<button type="button" class="commander-link" data-academy-action="commander" data-commander-id="'
    + person.commanderId + '">' + escape(person.name) + icon('chevron', 13) + '</button>';
}

function appointmentMarkup(appointment) {
  if (!appointment?.name) return '<p class="commander-muted">No simulated appointment recorded.</p>';
  const details = [date(appointment.date), appointment.previousAssignment].filter(Boolean).join(' · ');
  const reasons = (Array.isArray(appointment.reasons) ? appointment.reasons : [])
    .filter(reason => typeof reason === 'string' && reason.trim());
  return '<div class="academy-appointment"><h4>Latest simulated appointment</h4><p>'
    + commander(appointment) + '</p>'
    + (details ? '<p class="academy-location">' + escape(details) + '</p>' : '')
    + (appointment.narrative ? '<p class="academy-narrative">' + escape(appointment.narrative) + '</p>' : '')
    + (reasons.length ? '<details><summary>Selection factors</summary><ul>'
      + reasons.map(reason => '<li>' + escape(reason) + '</li>').join('') + '</ul></details>' : '')
    + action('deleteAppointment', 'Delete appointment', 'trash', 'button-text') + '</div>';
}

function cardContents(academy, profile, expanded = false) {
  const defaultName = academy.auroraName || academy.colonyName + ' Academy';
  const location = [...new Set([academy.colonyName, academy.bodyName, academy.systemName].filter(Boolean))].join(' · ');
  const factor = profile.factors ?? {};
  const count = academy.installationCount;
  return '<header class="academy-card-heading">' + icon('colonies', 20)
    + '<div><h3>' + escape(profile.name || defaultName) + '</h3><p class="academy-location">' + escape(location)
    + '</p></div></header><dl class="commander-facts academy-facts">'
    + '<div><dt>Academy installations</dt><dd>' + escape(count) + '</dd></div>'
    + '<div><dt>Aurora commandant</dt><dd>' + commander(academy.auroraCommandant) + '</dd></div></dl>'
    + '<form data-academy-form><fieldset class="academy-fields"><div class="academy-field-row">'
    + select('academyType', 'Academy type', [['', 'Choose a type'], ...academyTypes], profile.academyType ?? '')
    + '<label class="form-field"><span>Academy name</span><input name="name" type="text" maxlength="120" autocomplete="off"'
    + ' value="' + escape(profile.name ?? '') + '" placeholder="' + escape(defaultName) + '"></label></div>'
    + '<p class="academy-location" data-academy-requirement>' + escape(requirement(academy, profile.academyType)) + '</p>'
    + '<details class="academy-name-factors"' + (expanded ? ' open' : '') + '><summary>Name generator</summary>'
    + '<div class="academy-field-row">'
    + select('source', 'Name source', nameSources, factor.source ?? 'balanced')
    + select('character', 'Character', nameCharacters, factor.character ?? 'formal')
    + select('format', 'Institution', nameFormats, factor.format ?? 'academy')
    + '</div>' + action('name', 'Generate name', 'stars') + '</details>'
    + '<div class="commander-actions">'
    + action('save', 'Save academy', 'check')
    + action('appoint', 'Simulate appointment', 'commanders', 'button-primary')
    + (profile.name && profile.name !== defaultName ? action('deleteName', 'Delete academy name', 'trash', 'button-text') : '')
    + '</div></fieldset></form>'
    + '<p class="academy-notice" role="status" data-academy-notice hidden></p>'
    + appointmentMarkup(profile.appointment)
    + '<div class="commander-actions academy-media">'
    + action('report', 'Academy reports', 'reports', 'button-text')
    + action('artwork', 'Academy artwork', 'image', 'button-text') + '</div>';
}

function errorText(error, fallback) {
  return String(error?.message || fallback).replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
}

export function createAcademiesView({ request, onOpenReport, onOpenArtwork, onOpenCommander }) {
  let root;
  let records = {};
  let profiles = {};
  let version = 0;
  const pending = new Set();

  function message(title, body, retry = false) {
    root.innerHTML = '<section class="widget commander-card"><h2>' + escape(title) + '</h2>'
      + '<p class="commander-muted" role="' + (retry ? 'alert' : 'status') + '">' + escape(body) + '</p>'
      + (retry ? action('retry', 'Try again', 'refresh', 'button-text') : '') + '</section>';
  }

  async function load() {
    const attempt = ++version;
    message('Loading academies', 'Reading the latest colony snapshot.');
    try {
      const result = await request('academyProfiles');
      if (attempt !== version) return;
      if (!result.directory?.available) {
        message('Awaiting academy sync', 'Save your game in Aurora, then select Sync to import the academy installations.');
        return;
      }
      records = result.directory.records ?? {};
      profiles = result.profiles ?? {};
      const academies = Object.values(records).filter(academy => Number.isSafeInteger(academy.colonyId) && academy.colonyId > 0)
        .sort((left, right) => order.compare(left.colonyName, right.colonyName)
          || order.compare(left.systemName, right.systemName) || left.colonyId - right.colonyId);
      if (!academies.length) {
        message('No academies found', 'The synced civilisation has no colonies with academy installations.');
        return;
      }
      root.innerHTML = '<p class="academy-intro">Appointments are recorded in the Archive. Assign your chosen commandant'
        + ' in Aurora when you want the change in your game.</p><div class="academy-grid">'
        + academies.map(academy => '<article class="widget commander-card academy-card" data-academy-id="' + academy.colonyId
          + '">' + cardContents(academy, profiles[academy.colonyId] ?? {}) + '</article>').join('') + '</div>';
    } catch (error) {
      if (attempt === version) message('Unable to load academies',
        errorText(error, 'The Archive could not read the academy directory.'), true);
    }
  }

  function notice(card, text, failed = false) {
    const line = card.querySelector('[data-academy-notice]');
    line.setAttribute('role', failed ? 'alert' : 'status');
    line.classList.toggle('academy-error', failed);
    line.textContent = text;
    line.hidden = !text;
  }

  async function update(card, kind, expected) {
    const colonyId = Number(card.dataset.academyId);
    if (pending.has(colonyId)) return;
    const form = card.querySelector('[data-academy-form]');
    const value = name => form.elements.namedItem(name).value;
    const academyType = value('academyType');
    const deleting = kind === 'deleteName' || kind === 'deleteAppointment';
    if (!deleting && !academyType) {
      notice(card, 'Choose an academy type first.');
      form.elements.namedItem('academyType').focus();
      return;
    }
    const initiatingControl = card.querySelector('[data-academy-action="' + kind + '"]');
    const focused = document.activeElement === initiatingControl;
    const attempt = version;
    const inProgress = { save: 'Saving academy details.', name: 'Generating an academy name.', appoint: 'Checking eligible commanders.',
      deleteName: 'Restoring the academy name.', deleteAppointment: 'Deleting appointment.' };
    pending.add(colonyId);
    form.querySelector('fieldset').disabled = true;
    card.setAttribute('aria-busy', 'true');
    notice(card, inProgress[kind]);
    try {
      const result = await request('updateAcademy', deleting ? { colonyId, action: kind, expected, confirmDeletion: true } : {
        colonyId, action: kind, academyType, name: value('name').trim(),
        factors: { source: value('source'), character: value('character'), format: value('format') },
      });
      if (attempt !== version) return;
      if (kind === 'appoint' && result.candidateCount === 0) {
        notice(card, 'No currently assigned commanders meet this academy’s requirements and posting protections.');
        return;
      }
      profiles[colonyId] = result.profile;
      card.innerHTML = cardContents(records[colonyId], result.profile, card.querySelector('.academy-name-factors').open);
      if (deleting) {
        // Keep unrelated edits in progress without saving them as part of the deletion.
        const replacement = card.querySelector('[data-academy-form]');
        for (const name of ['academyType', 'name', 'source', 'character', 'format']) {
          if (kind !== 'deleteName' || name !== 'name') replacement.elements.namedItem(name).value = value(name);
        }
        card.querySelector('[data-academy-requirement]').textContent = requirement(records[colonyId], academyType);
      }
      const success = { save: 'Academy details saved.', name: 'Academy name generated and saved.', appoint: 'Simulated appointment recorded.',
        deleteName: 'Default academy name restored.', deleteAppointment: 'Archive appointment deleted.' };
      notice(card, success[kind]);
    } catch (error) {
      if (attempt === version) notice(card, errorText(error, 'The Archive could not update this academy.'), true);
    } finally {
      if (attempt === version) {
        pending.delete(colonyId);
        card.removeAttribute('aria-busy');
        card.querySelector('fieldset').disabled = false;
        if (focused && document.activeElement === document.body) {
          const target = kind === 'deleteName' ? 'save' : kind === 'deleteAppointment' ? 'appoint' : kind;
          card.querySelector('[data-academy-action="' + target + '"]')?.focus({ preventScroll: true });
        }
      }
    }
  }

  function click(event) {
    const control = event.target.closest('[data-academy-action]');
    if (!control) return;
    const kind = control.dataset.academyAction;
    if (kind === 'retry') {
      void load();
      return;
    }
    const card = control.closest('[data-academy-id]');
    if (!card) return;
    if (kind === 'deleteName' || kind === 'deleteAppointment') {
      const id = Number(card.dataset.academyId);
      const profile = profiles[id];
      if (!profile || pending.has(id)) return;
      const name = kind === 'deleteName';
      const expected = name ? profile.name : profile.appointment;
      const fallback = records[id].auroraName || records[id].colonyName + ' Academy';
      confirmOutcomeRemoval(card, name ? 'Delete academy name' : 'Delete appointment',
        name ? expected : expected.name, name ? 'Restore the default name “' + fallback + '”.'
          : 'Remove the simulated commandant and the selection notes for ' + profile.name + '.',
        () => { if (profiles[id] === profile) void update(card, kind, expected); });
      return;
    }
    switch (kind) {
      case 'name':
      case 'appoint': void update(card, kind); break;
      case 'report': onOpenReport?.(card.dataset.academyId); break;
      case 'artwork': onOpenArtwork?.('academy', card.dataset.academyId); break;
      case 'commander': onOpenCommander?.(Number(control.dataset.commanderId)); break;
    }
  }

  function submit(event) {
    if (!event.target.matches('[data-academy-form]')) return;
    event.preventDefault();
    void update(event.target.closest('[data-academy-id]'), 'save');
  }

  function change(event) {
    if (!event.target.matches('[data-academy-form] [name="academyType"]')) return;
    const card = event.target.closest('[data-academy-id]');
    card.querySelector('[data-academy-requirement]').textContent = requirement(records[card.dataset.academyId], event.target.value);
  }

  function unmount() {
    version++;
    pending.clear();
    root?.removeEventListener('click', click);
    root?.removeEventListener('submit', submit);
    root?.removeEventListener('change', change);
    root = null;
  }

  function mount(element) {
    unmount();
    root = element;
    root.addEventListener('click', click);
    root.addEventListener('submit', submit);
    root.addEventListener('change', change);
    void load();
  }

  return { mount, unmount };
}
