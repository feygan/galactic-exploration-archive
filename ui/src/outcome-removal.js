import { escapeText as escape, icon } from './views.js';

export function confirmOutcomeRemoval(container, label, subject, detail, onConfirm) {
  if (!container?.isConnected || container.querySelector('dialog[open]')) return;
  const dialog = document.createElement('dialog');
  dialog.className = 'dossier-dialog';
  dialog.setAttribute('aria-label', label);
  dialog.innerHTML = `<form method="dialog">
    <header class="dialog-header"><h2>${escape(label)}?</h2></header>
    <div class="dialog-content"><p><strong>${escape(subject)}</strong></p>
      <p>${escape(detail)} Saved reports, artwork and Aurora records stay unchanged.</p></div>
    <footer class="dialog-actions"><button type="submit" class="button" value="cancel" autofocus>Cancel</button>
      <button type="submit" class="dossier-button dossier-delete" value="delete">${icon('trash', 16)}${escape(label)}</button>
    </footer></form>`;
  dialog.addEventListener('close', () => {
    const confirmed = dialog.isConnected && dialog.returnValue === 'delete';
    dialog.remove();
    if (confirmed) onConfirm();
  }, { once: true });
  container.append(dialog);
  dialog.showModal();
}
