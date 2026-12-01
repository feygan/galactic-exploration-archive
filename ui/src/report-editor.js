const SECTION_LIMIT = 128;

function paragraphs(value) {
  return value.split(/\n[ \t]*\n/u).map(paragraph => paragraph.trim()).filter(Boolean);
}

export async function openReportEditor(dialog, { headingId, editing = false, load, save, errorText }) {
  const heading = document.createElement('h3');
  heading.id = headingId;
  heading.textContent = editing ? 'Edit report' : 'Write report';
  dialog.innerHTML = '<header></header>' +
    '<form class="dossier-dialog-form" data-report-editor-form>' +
    '<p data-report-editor-status role="status">Loading report editor.</p>' +
    '<div class="report-editor-fields" hidden>' +
    '<label>Report title<input name="title" type="text" required></label>' +
    '<p class="dossier-muted" data-report-editor-notice hidden></p>' +
    '<p class="dossier-muted">Use a blank line between paragraphs.</p>' +
    '<div class="report-editor-sections" data-report-editor-sections></div>' +
    '<button type="button" class="dossier-button" data-report-editor-add>Add section</button></div>' +
    '<p class="dossier-feedback is-error" data-report-editor-error role="alert" hidden></p>' +
    '<footer class="dossier-dialog-actions report-editor-actions">' +
    '<div class="dossier-dialog-actions" data-report-editor-discard hidden>' +
    '<span>Discard your unsaved changes?</span>' +
    '<button type="button" class="dossier-button" data-report-editor-keep>Keep editing</button>' +
    '<button type="button" class="dossier-button" data-report-editor-close>Discard changes</button></div>' +
    '<div class="dossier-dialog-actions" data-report-editor-save-actions>' +
    '<button type="button" class="dossier-button dossier-quiet" data-report-editor-cancel>Cancel</button>' +
    '<button type="submit" class="dossier-button dossier-primary" disabled>' +
    (editing ? 'Save revision' : 'Save report') + '</button></div></footer></form>';
  dialog.querySelector('header').append(heading);
  const form = dialog.querySelector('[data-report-editor-form]');
  const find = selector => form.querySelector(selector);
  const fields = find('.report-editor-fields');
  const title = form.elements.namedItem('title');
  const sections = find('[data-report-editor-sections]');
  const add = find('[data-report-editor-add]');
  const status = find('[data-report-editor-status]');
  const error = find('[data-report-editor-error]');
  const submit = find('button[type="submit"]');
  const cancel = find('[data-report-editor-cancel]');
  const discard = find('[data-report-editor-discard]');
  const keep = find('[data-report-editor-keep]');
  const saveActions = find('[data-report-editor-save-actions]');
  const originals = new WeakMap();
  const active = () => dialog.open && form.isConnected;
  let dirty = false;
  let saving = false;

  function feedback(message = '') {
    error.textContent = message;
    error.hidden = !message;
  }

  function change() {
    dirty = true;
    feedback();
  }

  function discardPrompt(show) {
    discard.hidden = !show;
    saveActions.hidden = show;
    if (show) keep.focus();
    else cancel.focus();
  }

  function dismiss() {
    if (saving) return;
    if (dirty) discardPrompt(true);
    else dialog.close();
  }

  function updateSectionButtons() {
    add.disabled = sections.children.length >= SECTION_LIMIT;
    for (const remove of sections.querySelectorAll('[data-report-editor-remove]')) {
      remove.disabled = sections.children.length === 1;
    }
  }

  function addSection(section = {}, focus = false) {
    const group = document.createElement('fieldset');
    group.className = 'report-editor-section';
    group.innerHTML = '<legend class="dossier-screen-reader">Report section</legend>' +
      '<div class="report-editor-section-heading"><label>Section heading <input type="text" data-section-title></label>' +
      '<button type="button" class="dossier-button dossier-quiet" data-report-editor-remove>Remove section</button></div>' +
      '<label>Section text<textarea rows="6" data-section-text></textarea></label>';
    const sectionTitle = group.querySelector('[data-section-title]');
    const body = group.querySelector('[data-section-text]');
    sectionTitle.value = section.title || '';
    const originalParagraphs = section.paragraphs || [];
    body.value = originalParagraphs.join('\n\n');
    originals.set(body, { value: body.value, paragraphs: originalParagraphs, kind: section.kind || 'account' });
    group.querySelector('[data-report-editor-remove]').addEventListener('click', () => {
      const adjacent = group.nextElementSibling || group.previousElementSibling;
      group.remove();
      change();
      updateSectionButtons();
      adjacent?.querySelector('[data-section-title]').focus();
    });
    sections.append(group);
    updateSectionButtons();
    if (focus) sectionTitle.focus();
  }

  add.addEventListener('click', () => {
    change();
    addSection({}, true);
  });
  cancel.addEventListener('click', dismiss);
  keep.addEventListener('click', () => discardPrompt(false));
  find('[data-report-editor-close]').addEventListener('click', () => dialog.close());
  form.addEventListener('input', change);
  dialog.oncancel = event => {
    if (!active()) return;
    event.preventDefault();
    if (discard.hidden) dismiss();
    else discardPrompt(false);
  };

  form.addEventListener('submit', async event => {
    event.preventDefault();
    event.stopPropagation();
    if (saving || submit.disabled || !discard.hidden) return;
    const draft = { title: title.value, sections: [...sections.children].flatMap(group => {
      const heading = group.querySelector('[data-section-title]').value;
      const body = group.querySelector('[data-section-text]');
      const original = originals.get(body);
      const content = body.value === original.value ? original.paragraphs : paragraphs(body.value);
      if (!heading.trim() && !content.length) return [];
      return [{ title: heading, paragraphs: content, kind: original.kind }];
    }) };
    if (!draft.sections.some(section => section.paragraphs.length)) {
      feedback('Enter some report text before saving.');
      sections.querySelector('textarea').focus();
      return;
    }
    saving = submit.disabled = cancel.disabled = true;
    form.setAttribute('aria-busy', 'true');
    status.textContent = 'Saving report.';
    status.hidden = false;
    feedback();
    const disabled = [...fields.querySelectorAll('input, textarea, button')].filter(control => !control.disabled);
    for (const control of disabled) control.disabled = true;
    try {
      await save(draft);
      if (active()) dialog.close();
    } catch (problem) {
      if (active()) feedback(errorText(problem));
    } finally {
      saving = submit.disabled = cancel.disabled = false;
      form.removeAttribute('aria-busy');
      status.hidden = true;
      for (const control of disabled) control.disabled = false;
    }
  });

  dialog.showModal();
  cancel.focus();
  try {
    const { draft } = await load();
    if (!active()) return;
    title.value = draft.title || '';
    const initialSections = draft.sections || [];
    for (const section of initialSections.length ? initialSections : [{}]) addSection(section);
    const notice = draft.notice ||
      (editing && !initialSections.length ? 'The original report stays in history. Enter text for the new revision.' : '');
    const note = find('[data-report-editor-notice]');
    note.textContent = notice;
    note.hidden = !notice;
    fields.hidden = false;
    status.hidden = true;
    submit.disabled = false;
    title.focus();
  } catch (problem) {
    if (!active()) return;
    status.hidden = true;
    feedback(errorText(problem));
  }
}
