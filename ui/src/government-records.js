import { escapeText as e, icon } from './views.js';
import { approvedPreview, pdfLibrary } from './event-report.js';

const calendar = new Intl.DateTimeFormat('en-GB', { dateStyle: 'medium', timeZone: 'UTC' });
const pageSize = 15;
function date(value) {
  if (!value) return '';
  const parsed = new Date(value);
  return Number.isFinite(parsed.getTime()) ? calendar.format(parsed) : String(value);
}
const label = value => String(value || '').replace(/[-_]/g, ' ').replace(/^./, first => first.toUpperCase());
const format = file => ({ 'application/pdf': 'PDF', 'application/json': 'JSON' })[file.mimeType] ||
  file.mimeType?.split('/')[1]?.toUpperCase() || 'File';
const errorText = error => String(error?.message || 'This record could not be opened.')
  .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');

function action(name, text, id = '', extra = '') {
  return `<button type="button" class="button" data-reg-action="${name}" data-reg-id="${e(id)}" ${extra}>${e(text)}</button>`;
}

function eventSheet(event) {
  if (!event) return '';
  const facts = (event.evidence?.recordDetails || []).filter(item => item?.label && item?.value != null);
  const log = event.evidence?.logText;
  return `<section class="register-content"><h3>Event record</h3>
    ${event.summary ? `<p>${e(event.summary)}</p>` : ''}
    ${facts.length ? `<dl class="register-facts">${facts.map(item => `<div><dt>${e(item.label)}</dt><dd>${e(item.value)}</dd></div>`).join('')}</dl>` : ''}
    ${log && log !== event.summary ? `<blockquote><small>Aurora event log</small>${e(log)}</blockquote>` : ''}
    ${event.note ? `<h4>Personal note</h4><p>${e(event.note)}</p>` : ''}
  </section>`;
}

function fileActions(file) {
  const type = format(file);
  return `<span class="register-file-actions">${action('preview', 'View ' + type, file.id, `aria-label="View ${e(file.name || type)}"`)}
    ${action('export', 'Export', file.id, `aria-label="Export ${e(file.name || type)}"`)}</span>`;
}

function deleteAttachment(kind, item) {
  const title = 'Delete filed ' + kind;
  return `<span class="register-file-actions">${action('remove-' + kind, title, item.id,
    `aria-label="${title} · ${e(item.title || item.name || 'Untitled')}"`)}</span>`;
}

function content(entry) {
  const reports = entry.reports || [];
  const art = entry.artwork || [];
  return `<div class="register-stationery">
    <header class="register-heading"><div>${icon(entry.recordType === 'event' ? 'events' : 'reports', 17)} ${entry.recordType === 'event' ? 'Event file' : 'Report file'}</div>
    <h2>${e(entry.title)}</h2></header>
    <dl class="register-facts">
      ${[['Subject', entry.subject], ['Game date', date(entry.gameDate)], ['Filed', date(entry.filedAt)], ['Location', entry.event?.systemName]]
        .filter(([, value]) => value).map(([key, value]) => `<div><dt>${key}</dt><dd>${e(value)}</dd></div>`).join('')}
    </dl>
    ${eventSheet(entry.event)}
    ${reports.length ? `<section class="register-content"><h3>Filed reports</h3>${reports.map(report => `<article class="register-attachment">
      <strong>${e(report.title || 'Report')}</strong>
      <small>${e([report.reportIdentifier, date(report.gameDate)].filter(Boolean).join(' · '))}</small>
      <div>${(report.files || []).map(fileActions).join('')}${entry.recordType === 'event' ? deleteAttachment('report', report) : ''}</div></article>`).join('')}</section>` : ''}
    ${art.length ? `<section class="register-content"><h3>Artwork</h3>${art.map(file => `<article class="register-attachment">
      <strong>${e(file.title || file.name || 'Artwork')}</strong><div>${fileActions(file)}${deleteAttachment('artwork', file)}</div></article>`).join('')}</section>` : ''}
    <footer class="register-footer">${action('remove', 'Remove from register', entry.id)}</footer>
  </div>`;
}

function row(entry, selected) {
  const type = entry.recordType === 'event' ? 'Event' :
    (entry.sourceKind === 'xeno' ? 'Xenology' : label(entry.sourceKind)) + ' report';
  return `<li><button type="button" class="register-row" data-reg-action="select" data-reg-id="${e(entry.id)}" aria-pressed="${entry.id === selected}">
    <small>${e(type)}<time>${e(date(entry.gameDate))}</time></small><strong>${e(entry.title)}</strong>
    ${entry.subject && entry.subject !== entry.title ? `<span>${e(entry.subject)}</span>` : ''}</button></li>`;
}

export function createGovernmentRecords({ request, previewFile, saveFile }) {
  let root, key, entries, selected, entry, filter = '', query = '', page = 0;
  let listSequence = 0, detailSequence = 0, previewSequence = 0, pdfTask, fetcher;
  let pdf, pdfPage, pageSequence = 0, listeners, busy = false;
  const find = selector => root?.querySelector(selector);

  function feedback(message = '', error = false) {
    const node = find('[data-reg-feedback]');
    if (!node) return;
    node.textContent = message;
    node.hidden = !message;
    node.setAttribute('role', error ? 'alert' : 'status');
  }

  function shell(civilisation) {
    root.innerHTML = `<section class="government-register">
      <header class="register-masthead"><div class="register-seal" aria-hidden="true">${icon('government', 36)}</div>
        <div><div class="register-authority">${e(civilisation || 'Civil administration')}</div><h2>Historical register</h2>
        <p>Events, reports and artwork selected for the government archive.</p></div></header>
      <div class="register-layout"><section class="register-catalogue" aria-label="Filed records">
        <label class="register-search">${icon('search', 17)}<input type="search" data-reg-search placeholder="Find a filed record" aria-label="Search filed records by title, subject or date"></label>
        <div class="register-filters" role="group" aria-label="Record type">${[['', 'All'], ['event', 'Events'], ['report', 'Reports']]
          .map(([value, text]) => action('filter', text, value, `aria-pressed="${value === filter}"`)).join('')}</div>
        <div data-reg-list><p class="register-empty" role="status">Reading the register…</p></div></section>
        <section class="register-reader" aria-label="Filed record details" data-reg-detail></section></div>
      <p class="register-feedback" data-reg-feedback role="status" hidden></p>
      <dialog class="register-dialog" data-reg-dialog aria-labelledby="register-dialog-title"></dialog></section>`;
  }

  function renderList() {
    const list = find('[data-reg-list]');
    if (!list || !entries) return;
    const needle = query.trim().toLocaleLowerCase();
    const matching = entries.filter(item => (!filter || item.recordType === filter) && (!needle ||
      [item.title, item.subject, item.gameDate, date(item.gameDate), item.sourceKind]
        .some(value => String(value || '').toLocaleLowerCase().includes(needle))));
    const pages = Math.max(1, Math.ceil(matching.length / pageSize));
    page = Math.min(page, pages - 1);
    const visible = matching.slice(page * pageSize, (page + 1) * pageSize);
    const next = visible.some(item => item.id === selected) ? selected : visible[0]?.id;
    list.innerHTML = visible.length ? `<ul>${visible.map(item => row(item, next)).join('')}</ul>
      <footer class="register-paging"><span>${page * pageSize + 1}–${page * pageSize + visible.length} of ${matching.length}</span>
      ${pages > 1 ? action('prev', 'Previous', '', page === 0 ? 'disabled' : '') +
        action('next', 'Next', '', page + 1 === pages ? 'disabled' : '') : ''}</footer>`
      : `<p class="register-empty">${entries.length ? 'No records match this search or filter.' : 'No filed records.'}</p>`;
    if (next !== selected || !next) void select(next);
  }

  async function select(id) {
    const sequence = ++detailSequence;
    selected = id;
    entry = null;
    const panel = find('[data-reg-detail]');
    if (!id) {
      panel.innerHTML = `<div class="register-unfiled">${icon('government-records', 40)}<h2>${entries.length ? 'No record selected' : 'Your register is empty'}</h2>
        <p>${entries.length ? 'Choose another record type or search term.' : 'Choose “File in Government Records” on an event or a report revision to keep it here.'}</p></div>`;
      return;
    }
    for (const button of root.querySelectorAll('[data-reg-action="select"]')) button.setAttribute('aria-pressed', String(button.dataset.regId === id));
    panel.innerHTML = '<p class="register-empty" role="status">Opening filed record…</p>';
    try {
      const result = await request('historicalArchive', { entryId: id });
      if (sequence !== detailSequence) return;
      entry = result.entry;
      panel.innerHTML = content(entry);
    } catch (error) {
      if (sequence === detailSequence) panel.innerHTML = `<p class="register-empty" role="alert">${e(errorText(error))} ${action('select', 'Try again', id)}</p>`;
    }
  }

  async function load() {
    const sequence = ++listSequence;
    try {
      const result = await request('historicalArchive', {});
      if (sequence !== listSequence) return;
      entries = result.entries;
      renderList();
    } catch (error) {
      if (sequence === listSequence) find('[data-reg-list]').innerHTML = `<p class="register-empty" role="alert">${e(errorText(error))} ${action('reload', 'Try again')}</p>`;
    }
  }

  function clearPreview() {
    previewSequence++;
    pageSequence++;
    fetcher?.abort();
    if (pdfTask) void pdfTask.destroy().catch(() => {});
    pdfTask = fetcher = pdf = null;
  }

  async function drawPdf(pageNumber) {
    const sequence = ++pageSequence;
    const panel = find('[data-reg-preview]');
    try {
      const page = await pdf.getPage(pageNumber);
      if (sequence !== pageSequence) return;
      const canvas = document.createElement('canvas');
      const original = page.getViewport({ scale: 1 });
      const fit = Math.max(1, panel.clientWidth - 24) / original.width;
      const scale = Math.min(fit * Math.min(2, window.devicePixelRatio || 1), 8192 / Math.max(original.width, original.height),
        Math.sqrt(10_000_000 / (original.width * original.height)));
      const viewport = page.getViewport({ scale });
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      canvas.setAttribute('aria-label', 'Report page ' + pageNumber);
      await page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport }).promise;
      if (sequence !== pageSequence) return;
      panel.replaceChildren(canvas);
      panel.scrollTop = 0;
      find('[data-reg-pdf-controls]').innerHTML = `${action('pdf-prev', 'Previous page', '', pageNumber === 1 ? 'disabled' : '')}
        <span role="status">Page ${pageNumber} of ${pdf.numPages}</span>${action('pdf-next', 'Next page', '', pageNumber === pdf.numPages ? 'disabled' : '')}`;
    } catch (error) {
      if (sequence === pageSequence) panel.textContent = errorText(error);
    }
  }

  async function preview(file) {
    const dialog = find('[data-reg-dialog]');
    clearPreview();
    const sequence = previewSequence;
    const scope = { entryId: entry.id, fileId: file.id };
    dialog.innerHTML = `<header><h2 id="register-dialog-title">${e(file.name)}</h2>${action('close', 'Close')}</header>
      <div class="register-preview" data-reg-preview role="region" aria-label="File preview">Loading file…</div>
      <footer><div data-reg-pdf-controls></div>${action('export', 'Export ' + format(file), file.id)}</footer>`;
    dialog.showModal();
    const panel = find('[data-reg-preview]');
    try {
      const fileRef = await previewFile(scope);
      if (sequence !== previewSequence) return;
      const url = approvedPreview(fileRef.url);
      if (file.mimeType.startsWith('image/')) {
        const image = new Image();
        image.alt = file.title || file.name || 'Filed artwork';
        image.src = url;
        await image.decode();
        if (sequence === previewSequence) panel.replaceChildren(image);
      } else if (file.mimeType === 'application/pdf') {
        const library = await pdfLibrary();
        if (sequence !== previewSequence) return;
        pdfTask = library.getDocument({ url, isEvalSupported: false, useWorkerFetch: false, useWasm: false, enableXfa: false,
          standardFontDataUrl: new URL('../vendor/pdfjs/standard_fonts/', import.meta.url).href,
          cMapUrl: new URL('../vendor/pdfjs/cmaps/', import.meta.url).href, cMapPacked: true });
        const documentPdf = await pdfTask.promise;
        if (sequence !== previewSequence) return;
        pdf = documentPdf;
        pdfPage = 1;
        await drawPdf(pdfPage);
      } else if (file.mimeType === 'application/json') {
        fetcher = new AbortController();
        const raw = await fetch(url, { signal: fetcher.signal });
        if (!raw.ok) throw new Error('The filed document could not be read.');
        const text = JSON.stringify(await raw.json(), null, 2);
        if (sequence === previewSequence) {
          const pre = document.createElement('pre');
          pre.textContent = text;
          panel.replaceChildren(pre);
        }
      } else {
        panel.textContent = 'Export this file to open it with its usual application.';
      }
    } catch (error) {
      if (sequence === previewSequence) panel.textContent = errorText(error);
    }
  }

  function confirmRemoval(name, id) {
    if (!entry) return;
    const dialog = find('[data-reg-dialog]');
    const kind = name === 'remove-report' ? 'report' : name === 'remove-artwork' ? 'artwork' : null;
    const items = kind === 'report' ? entry.reports : entry.artwork;
    const target = kind ? items?.find(item => item.id === id) : entry;
    if (!target || target.id !== id || dialog.open) return;
    const title = kind ? 'Delete filed ' + kind : 'Remove from register';
    const description = e([target.title || target.name, target.reportIdentifier, date(target.createdAt)].filter(Boolean).join(' · '));
    const message = kind === 'report' ? `Delete the filed copy of “${description}” and all its formats? The event, other reports, artwork and original report stay available.` :
      kind === 'artwork' ? `Delete the filed copy of “${description}”? The original gallery, other filed copies and images embedded in PDFs stay unchanged.` :
      `Remove the filed copy of “${description}” and its attachments? Original events, reports and artwork stay available.`;
    const entryId = entry.id;
    dialog.innerHTML = `<header><h2 id="register-dialog-title">${title}?</h2></header><p>${message}</p>
      <p role="alert" data-reg-removal-error></p><footer>${action('close', 'Cancel', '', 'autofocus')}${action('confirm', title)}</footer>`;
    dialog.querySelector('[data-reg-action="confirm"]').addEventListener('click', () => {
      if (dialog.open && !busy && entry?.id === entryId) void remove(kind ? { kind, id } : null);
    });
    dialog.showModal();
  }

  async function remove(attachment) {
    const id = entry.id, currentKey = key, lifecycle = listSequence;
    busy = true;
    try {
      await request('removeHistoricalRecord', { entryId: id, confirm: true, ...(attachment ? { attachment } : {}) });
      if (!root || key !== currentKey || lifecycle !== listSequence) return;
      find('[data-reg-dialog]').close();
      if (attachment) {
        feedback('Filed ' + attachment.kind + ' deleted.');
        void select(id);
        find('[data-reg-action="select"][aria-pressed="true"]')?.focus();
        return;
      }
      entries = entries.filter(item => item.id !== id);
      renderList();
      feedback('Record removed from the register.');
      find('[data-reg-search]').focus();
    } catch (error) {
      if (root && key === currentKey && lifecycle === listSequence) {
        const notice = find('[data-reg-removal-error]');
        if (notice) notice.textContent = errorText(error);
      }
    } finally {
      if (root && key === currentKey && lifecycle === listSequence) busy = false;
    }
  }

  function click(event) {
    const control = event.target.closest('[data-reg-action]');
    if (!control || control.disabled || busy) return;
    const { regAction: name, regId: id } = control.dataset;
    const dialog = find('[data-reg-dialog]');
    switch (name) {
      case 'filter':
        filter = id;
        page = 0;
        for (const button of root.querySelectorAll('[data-reg-action="filter"]')) button.setAttribute('aria-pressed', String(button.dataset.regId === id));
        renderList();
        break;
      case 'prev': page--; renderList(); break;
      case 'next': page++; renderList(); break;
      case 'select': void select(id); break;
      case 'reload': void load(); break;
      case 'remove':
      case 'remove-report':
      case 'remove-artwork': confirmRemoval(name, id); break;
      case 'close': dialog.close(); break;
      case 'pdf-prev': if (pdf && pdfPage > 1) void drawPdf(--pdfPage); break;
      case 'pdf-next': if (pdf && pdfPage < pdf.numPages) void drawPdf(++pdfPage); break;
      case 'preview':
      case 'export': {
        const files = [...(entry?.artwork || []), ...(entry?.reports || []).flatMap(report => report.files || [])];
        const file = files.find(item => item.id === id);
        if (!file) return;
        if (name === 'preview') void preview(file);
        else {
          const scope = { entryId: entry.id, fileId: file.id };
          const sequence = detailSequence;
          void saveFile(scope).then(done => { if (done && sequence === detailSequence) feedback('File exported.'); })
            .catch(error => { if (sequence === detailSequence) feedback(errorText(error), true); });
        }
        break;
      }
    }
  }

  function unmount() {
    listSequence++;
    detailSequence++;
    listeners?.abort();
    clearPreview();
    find('[data-reg-dialog]')?.close();
    root = entries = selected = entry = key = null;
    query = filter = '';
    page = 0;
    busy = false;
  }

  return {
    mount(container, { campaignKey, civilisation }) {
      const nextKey = JSON.stringify([campaignKey, civilisation]);
      if (root === container && key === nextKey) return;
      unmount();
      root = container;
      key = nextKey;
      shell(civilisation);
      listeners = new AbortController();
      const options = { signal: listeners.signal };
      root.addEventListener('click', click, options);
      find('[data-reg-dialog]').addEventListener('close', event => { if (!event.target.open) clearPreview(); }, options);
      find('[data-reg-dialog]').addEventListener('cancel', event => { if (busy) event.preventDefault(); }, options);
      find('[data-reg-search]').addEventListener('input', event => {
        query = event.target.value;
        page = 0;
        renderList();
      }, options);
      void load();
    },
    unmount,
  };
}
