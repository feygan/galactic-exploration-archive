const escape = value => String(value ?? '').replace(/[&<>"']/g, character =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);
const artworkNameLimit = 160;

export function showArtworkManagementDialog(dialog, item, deleting, submit) {
  if (!dialog || dialog.open || !item) return;
  const titleId = escape(dialog.getAttribute('aria-labelledby'));
  const originalName = (item.name || '').replace(/\.(png|jpe?g|webp)$/i, '');
  const title = (item.title ?? originalName).slice(0, artworkNameLimit);
  dialog.innerHTML = '<header><h3 id="' + titleId + '">' +
    (deleting ? 'Delete artwork?' : 'Rename artwork') + '</h3></header>' +
    '<form class="dossier-dialog-form">' +
    (deleting ?
      '<p>Permanently remove <strong>' + escape(item.title ?? item.name) + '</strong> from this gallery? ' +
      'Existing report PDFs keep their embedded artwork.</p>' :
      '<label><span>Artwork name</span><input name="title" type="text" maxlength="' + artworkNameLimit + '" value="' +
      escape(title) + '" required autofocus></label>') +
    '<footer class="dossier-dialog-actions"><button type="button" class="dossier-button"' +
    (deleting ? ' autofocus' : '') + '>Cancel</button>' +
    '<button type="submit" class="dossier-button' + (deleting ? '' : ' dossier-primary') + '">' +
    (deleting ? 'Delete artwork' : 'Save name') + '</button></footer></form>';
  const form = dialog.querySelector('form');
  const field = form.elements.namedItem('title');
  form.querySelector('button[type="button"]').addEventListener('click', () => dialog.close());
  field?.addEventListener('input', () => field.setCustomValidity(''));
  form.addEventListener('submit', event => {
    event.preventDefault();
    event.stopPropagation();
    if (!dialog.open) return;
    const name = field?.value.trim();
    if (field && !name) {
      field.setCustomValidity('Enter an artwork name.');
      field.reportValidity();
      return;
    }
    dialog.close();
    submit(name);
  });
  dialog.showModal();
  field?.select();
}
