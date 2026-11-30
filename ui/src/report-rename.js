export function reportRenameForm(cancelButton) {
  return '<form class="dossier-dialog-form" data-report-rename-form>' +
    '<label>Report title<input type="text" name="title" required autofocus></label>' +
    '<p class="dossier-muted">This updates the archive title and the suggested export filename. The report content stays as saved.</p>' +
    '<p class="dossier-feedback is-error" data-report-rename-error role="alert" hidden></p>' +
    '<footer class="dossier-dialog-actions">' + cancelButton +
    '<button type="submit" class="dossier-button dossier-primary">Save name</button></footer></form>';
}

export function connectReportRename(dialog, { title, run, save, errorText }) {
  const form = dialog.querySelector('[data-report-rename-form]');
  const field = form.elements.namedItem('title');
  const submit = form.querySelector('button[type="submit"]');
  const notice = form.querySelector('[data-report-rename-error]');

  function feedback(message = '') {
    notice.textContent = message;
    notice.hidden = !message;
    if (message) field.focus();
  }

  field.value = title;
  field.select();
  field.addEventListener('input', () => feedback());
  dialog.oncancel = event => {
    if (form.isConnected && submit.disabled) event.preventDefault();
  };
  form.addEventListener('submit', event => {
    event.preventDefault();
    event.stopPropagation();
    if (submit.disabled) return;
    const nextTitle = field.value.trim().replace(/\s+/gu, ' ');
    if (!nextTitle || [...nextTitle].length > 160) {
      feedback('Enter a report title between 1 and 160 characters.');
      return;
    }
    if (nextTitle === title) {
      dialog.close();
      return;
    }
    void run('Renaming report.', async () => {
      submit.disabled = field.readOnly = true;
      form.setAttribute('aria-busy', 'true');
      feedback();
      try {
        await save(nextTitle);
      } catch (error) {
        if (dialog.open && form.isConnected) feedback(errorText(error));
        return false;
      } finally {
        submit.disabled = field.readOnly = false;
        form.removeAttribute('aria-busy');
      }
    }, 'Report renamed.');
  });
}
