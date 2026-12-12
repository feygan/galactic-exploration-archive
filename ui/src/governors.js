import { commanderLink } from './commanders.js';
import { confirmOutcomeRemoval } from './outcome-removal.js';
import { escapeText as escape, icon } from './views.js';

const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'long', timeZone: 'UTC' });
const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 1 });
const scopes = {
  colony: { kind: 'colony', identity: 'colonyId', preview: 'governorSelection', appoint: 'appointGovernor' },
  sector: { kind: 'sector', identity: 'sectorId', preview: 'sectorGovernorSelection', appoint: 'appointSectorGovernor' },
};
const factorLabels = {
  colonyFit: 'Colony fit', experience: 'Experience', localRoots: 'Local roots',
  civicConfidence: 'Civic confidence', traits: 'Traits', transferCost: 'Transfer cost',
};

function date(value) {
  if (!value) return '';
  const day = new Date(value);
  return Number.isNaN(day.valueOf()) ? String(value) : calendar.format(day);
}

function action(name, label, symbol, { primary = false, disabled = false } = {}) {
  return '<button type="button" class="button' + (primary ? ' button-primary' : '')
    + '" data-governor-action="' + name + '"' + (disabled ? ' disabled' : '') + '>'
    + icon(symbol, 16) + escape(label) + '</button>';
}

function field(name, title, options, selected) {
  return '<label class="form-field"><span>' + escape(title) + '</span><select data-governor-field="' + name + '">'
    + options.map(({ id, label }) => '<option value="' + escape(id) + '"' + (id === selected ? ' selected' : '') + '>'
      + escape(label) + '</option>').join('') + '</select></label>';
}

function summary(appointment) {
  if (!appointment?.name) return '';
  return '<p class="governor-summary"><span>Latest simulated governor</span>'
    + commanderLink(appointment.name, appointment.commanderId) + '</p>';
}

function reasons(values) {
  if (!Array.isArray(values) || !values.length) return '';
  return '<ul class="governor-reasons">' + values.slice(0, 3).map(value => '<li>' + escape(value) + '</li>').join('') + '</ul>';
}

function scoreDetails(factors, traits, kind) {
  if (!factors) return '';
  const values = Object.entries(factorLabels).filter(([key]) => Number.isFinite(factors[key]));
  const matched = (Array.isArray(traits) ? traits : []).map(item => item.name).filter(Boolean);
  return '<details class="governor-score-details"><summary>Score breakdown</summary><dl>'
    + values.map(([key, label]) => '<div><dt>' + escape(kind === 'sector' && key === 'colonyFit' ? 'Sector fit' : label) + '</dt><dd>'
      + escape(number.format(key === 'transferCost' ? -factors[key] || 0 : factors[key])) + '</dd></div>').join('')
    + '</dl>' + (matched.length ? '<p>Traits counted · ' + escape(matched.join(', ')) + '</p>' : '') + '</details>';
}

function appointmentMarkup(appointment, options, kind) {
  if (!appointment?.name) return '';
  const method = options?.methods?.find(item => item.id === appointment.method)?.label;
  const priority = appointment.evidence?.effectivePriority
    || options?.priorities?.find(item => item.id === appointment.priority && item.id !== 'automatic')?.label;
  const details = [date(appointment.date), method, priority].filter(Boolean).join(' · ');
  const source = appointment.sourceColony?.name;
  return '<section class="governor-outcome"><h4>Latest simulated appointment</h4><p>'
    + commanderLink(appointment.name, appointment.commanderId)
    + (details ? ' <span class="colony-muted">' + escape(details) + '</span>' : '') + '</p>'
    + (source ? '<p class="colony-muted">Transfer from ' + escape(source) + '</p>' : '')
    + (appointment.narrative ? '<p class="governor-narrative">' + escape(appointment.narrative) + '</p>' : '')
    + reasons(appointment.reasons) + scoreDetails(appointment.evidence?.factors, appointment.evidence?.traitsInSelection, kind)
    + '</section>';
}

function bonusLabels(bonuses, kind) {
  return (Array.isArray(bonuses) ? bonuses : []).filter(bonus => bonus.name && Number.isFinite(bonus.value))
    .map(bonus => bonus.name + ' ' + number.format(bonus.value) + (bonus.unit || '')
      + (kind === 'sector' && Number.isFinite(bonus.sectorValue) ? ' (' + bonus.sectorValue + (bonus.unit || '') + ' at sector level)' : ''));
}

function candidateMarkup(candidate, selected, kind) {
  const { commanderId, name, administrationRating, score, currentPosting, sourceColony } = candidate;
  const bonuses = bonusLabels(candidate.bonuses, kind);
  const traits = Array.isArray(candidate.traits) ? candidate.traits.filter(Boolean) : [];
  return '<li class="governor-candidate"><div class="governor-candidate-title">'
    + '<input type="radio" name="governor-candidate" data-governor-field="candidate" value="' + commanderId
    + '" aria-label="Choose ' + escape(name) + '"' + (selected === commanderId ? ' checked' : '') + '>'
    + commanderLink(name, commanderId)
    + (Number.isFinite(administrationRating) ? '<span class="governor-rating">A' + escape(administrationRating) + '</span>' : '')
    + (Number.isFinite(score) ? '<span class="governor-score" title="Selection score">' + escape(number.format(score)) + ' / 100</span>' : '') + '</div>'
    + (sourceColony?.name ? '<p class="colony-muted">Would leave ' + escape(sourceColony.name) + '</p>'
      : currentPosting ? '<p class="colony-muted">' + escape(currentPosting) + '</p>' : '')
    + (bonuses.length ? '<p class="governor-bonuses">' + escape(bonuses.join(' · ')) + '</p>' : '')
    + (traits.length ? '<p class="colony-muted">Traits · ' + escape(traits.join(' · ')) + '</p>' : '')
    + reasons(candidate.reasons) + scoreDetails(candidate.factors, candidate.traitsInSelection, kind) + '</li>';
}

function panelMarkup(view, kind, titleId) {
  const { result, appointment, selected, busy, error, notice, settings } = view;
  const disabled = Boolean(busy);
  const ready = result?.status === 'ready';
  const candidates = (ready ? result.candidates ?? [] : []).filter(item =>
    Number.isSafeInteger(item.commanderId) && item.commanderId > 0);
  const minimum = Number.isFinite(result?.requirement) ? 'Minimum administration rating A' + result.requirement : '';
  const priority = result?.effectivePriority;
  const pressures = result?.pressures ?? [];
  const filters = ready ? '<div class="governor-fields">'
    + field('priority', kind === 'sector' ? 'Sector priority' : 'Colony priority', result.options.priorities, settings.priority)
    + field('method', 'Appointment method', result.options.methods, settings.method)
    + '<label class="check-line"><input type="checkbox" data-governor-field="allowTransfers"'
    + (settings.allowTransfers ? ' checked' : '') + '> Allow transfers from eligible colonies</label></div>' : '';
  const shortlist = candidates.length ? '<fieldset class="governor-shortlist"><legend>Shortlist</legend><ul>'
    + candidates.map(item => candidateMarkup(item, selected, kind)).join('') + '</ul></fieldset>'
    + '<div class="colony-actions">' + action('simulate', 'Simulate appointment', 'commanders', { primary: true, disabled })
    + action('record', 'Record selected appointment', 'check', { disabled: disabled || selected == null }) + '</div>' : '';
  const message = ready ? (!candidates.length && !disabled ? 'No eligible administrators match this shortlist.' : '')
    : (result?.message || (result ? 'Governor eligibility is unavailable for this ' + kind + '.' : ''));
  return '<div class="widget-header">' + icon('commanders', 18) + '<h3 id="' + titleId + '" tabindex="-1">'
    + (kind === 'sector' ? 'Sector governor selection' : 'Governor selection') + '</h3></div>'
    + '<p class="colony-muted">Save a simulated appointment here. Make the actual assignment in Aurora.</p>'
    + (minimum ? '<p class="governor-minimum">' + escape(minimum) + '</p>' : '')
    + (priority ? '<p class="colony-muted">Current focus · ' + escape(priority) + '</p>' : '')
    + (pressures.length ? '<p class="colony-muted">Current pressures · ' + escape(pressures.join(' · ')) + '</p>' : '')
    + '<fieldset class="governor-interaction"' + (disabled ? ' disabled' : '') + '>' + filters + shortlist + '</fieldset>'
    + (message ? '<p class="colony-muted" role="status">' + escape(message) + '</p>' : '')
    + (busy ? '<p class="colony-muted" role="status">' + (busy === 'preview' ? 'Building shortlist.'
      : busy === 'deleteAppointment' ? 'Deleting appointment.' : 'Recording appointment.') + '</p>' : '')
    + (error ? '<p class="colony-type-error" role="alert">' + escape(error) + '</p>' : '')
    + (error && !result ? action('retry', 'Try again', 'refresh', { disabled }) : '')
    + (notice ? '<p class="colony-type-notice" role="status">' + escape(notice) + '</p>' : '')
    + appointmentMarkup(appointment, result?.options, kind)
    + (appointment ? action('deleteAppointment', 'Delete appointment', 'trash', { disabled }) : '');
}

export function createGovernorPanel({ request, scope = 'colony' }) {
  const { kind, identity, preview, appoint } = scopes[scope];
  const panelId = kind + '-governor-panel';
  const titleId = kind + '-governor-title';
  let control, panel, view;

  function render() {
    control.innerHTML = '<button type="button" class="button button-text governor-toggle" data-governor-toggle'
      + ' aria-expanded="' + view.open + '" aria-controls="' + panelId + '">'
      + icon('commanders', 15) + (view.open ? 'Hide governor selection' : 'Select governor') + '</button>'
      + summary(view.appointment);
    panel.hidden = !view.open;
    panel.setAttribute('aria-busy', Boolean(view.busy));
    panel.innerHTML = view.open ? panelMarkup(view, kind, titleId) : '';
  }

  function restoreFocus(selector) {
    if (!selector || document.activeElement !== document.body) return;
    const target = control.querySelector(selector) || panel.querySelector(selector);
    const fallback = panel.querySelector('#' + titleId) || control.querySelector('[data-governor-toggle]');
    (target && !target.disabled ? target : fallback)?.focus({ preventScroll: true });
  }

  async function update(kind, commanderId, focus = '') {
    const current = view;
    current.busy = kind;
    current.error = '';
    current.notice = '';
    render();
    try {
      const payload = kind === 'deleteAppointment'
        ? { [identity]: current.id, action: kind, expected: current.appointment, confirmDeletion: true }
        : { [identity]: current.id, ...current.settings };
      if (kind === 'record') payload.commanderId = commanderId;
      const result = await request(kind === 'preview' ? preview : appoint, payload);
      if (current !== view) return;
      current.result = result;
      current.settings = result.settings ?? current.settings;
      current.appointment = result.appointment ?? null;
      current.selected = null;
      if (kind === 'deleteAppointment') current.notice = 'Archive appointment deleted.';
      if (kind !== 'preview' && result.status === 'ready' && result.appointment) current.notice = 'Simulated appointment recorded.';
    } catch (error) {
      if (current !== view) return;
      current.error = String(error?.message || 'The Archive could not complete the governor selection.')
        .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
      if (kind === 'preview') current.result = null;
    } finally {
      if (current === view) {
        current.busy = '';
        render();
        restoreFocus(focus);
      }
    }
  }

  function toggle(event) {
    if (!view || !event.target.closest('[data-governor-toggle]')) return;
    view.open = !view.open;
    if (view.open) {
      if (!view.result && !view.busy) void update('preview', null, '#' + titleId);
      else render();
      panel.querySelector('#' + titleId)?.focus();
      return;
    }
    render();
    control.querySelector('[data-governor-toggle]')?.focus({ preventScroll: true });
  }

  function click(event) {
    const button = event.target.closest('[data-governor-action]');
    if (!view || !button || button.disabled || view.busy) return;
    const kind = button.dataset.governorAction;
    if (kind === 'deleteAppointment') {
      const current = view;
      if (!current.appointment) return;
      confirmOutcomeRemoval(panel, 'Delete appointment', current.appointment.name,
        'Remove this simulated governor and the selection notes for this ' + scope + '.',
        () => { if (current === view && !current.busy) void update(kind, null, '#' + titleId); });
      return;
    }
    void update(kind === 'retry' ? 'preview' : kind, view.selected, '[data-governor-action="' + kind + '"]');
  }

  function change(event) {
    const input = event.target;
    const fieldName = input.dataset.governorField;
    if (!view || !fieldName || view.busy) return;
    if (fieldName === 'candidate') {
      view.selected = Number(input.value);
      panel.querySelector('[data-governor-action="record"]').disabled = false;
      return;
    }
    view.settings[fieldName] = fieldName === 'allowTransfers' ? input.checked : input.value;
    void update('preview', null, '[data-governor-field="' + fieldName + '"]');
  }

  return {
    mount(container, { [identity]: id, type }, appointment) {
      if (view?.id !== id) view = { id, type, appointment, settings: {}, open: false };
      const changed = view.type !== type;
      if (changed) view = { ...view, type, result: null, busy: '', error: '', notice: '', selected: null };
      control = container.querySelector('[data-' + kind + '-governor-control]');
      panel = container.querySelector('[data-' + kind + '-governor-panel]');
      control.addEventListener('click', toggle);
      panel.addEventListener('click', click);
      panel.addEventListener('change', change);
      if (changed && view.open) void update('preview');
      else render();
    },
    reset() {
      view = control = panel = null;
    },
  };
}
