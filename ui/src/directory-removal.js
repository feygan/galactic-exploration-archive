import { escapeText as escape } from './views.js';

export function confirmDirectoryRemoval(dialog, { item, showRemovedLabel, name }, onConfirm) {
  if (!dialog || dialog.open) return;
  const title = escape(dialog.getAttribute('aria-labelledby'));
  const itemName = escape(item);
  dialog.innerHTML = `<form method="dialog">
    <header class="dialog-header"><h2 id="${title}">Delete ${itemName} from directory?</h2></header>
    <div class="dialog-content"><p><strong>${escape(name)}</strong> will stay hidden after Sync.
      You can restore it with <strong>${escape(showRemovedLabel)}</strong>. Saved reports and artwork remain in the Archive.</p></div>
    <footer class="dialog-actions"><button type="submit" class="button" value="cancel" autofocus>Cancel</button>
      <button type="submit" class="button" value="delete">Delete ${itemName}</button></footer></form>`;
  dialog.returnValue = '';
  dialog.addEventListener('close', () => {
    if (dialog.returnValue === 'delete') onConfirm();
  }, { once: true });
  dialog.showModal();
}
