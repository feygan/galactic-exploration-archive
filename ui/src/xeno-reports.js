import { escapeText as e } from './views.js';
import { openReportEditor } from './report-editor.js';
import { approvedPreview, pdfLibrary } from './event-report.js';

const action = (key, text, style = '', id = '') => `<button type="button" class="dossier-button ${style}"
  data-xr-action="${key}" data-xr-id="${e(id)}">${e(text)}</button>`;
const option = (key, label, selected) => `<option value="${e(key)}"${selected === key ? ' selected' : ''}>${e(label)}</option>`;
const name = item => item.title || item.name;
const choices = (items, initial, selected) => option('', initial) + items.map(item =>
  option(item.id, [item.reportIdentifier, name(item), item.review && 'Earlier evidence'].filter(Boolean).join(' · '), selected)).join('');
const errorText = error => String(error?.message || 'This entry is unavailable. Reopen Xenology and try again.')
  .replace(/^Error invoking remote method '[^']+': (?:Error: )?/, '');
const overview = item => item.review ? '<strong class="xr-review">Review · earlier evidence</strong>' : '';
const primary = 'dossier-primary';

function saved(item, art) {
  const text = art
    ? [item.settings.gameDate, item.model || 'Imported', item.settings.styleLabel, item.settings.sourceReportTitle]
    : [item.reportIdentifier, item.gameDate, item.model || item.provider, item.classification];
  return `<article class="xr-item">
    <header><div><h4>${e(name(item))}</h4><small>${e(text.filter(Boolean).join(' · '))}</small></div>${overview(item)}</header>
    ${item.manualImportNotice ? `<p>${e(item.manualImportNotice)}</p>` : ''}
    ${art ? '<button type="button" data-xr-action="view" class="xr-picture" aria-label="Enlarge image"><img alt=""></button>' : ''}
    <div class="xr-actions">${action('view', art ? 'View image' : 'View PDF', primary)}
      ${(art ? [item] : item.files).map(file => action('export', 'Export ' + (art ? 'image' : file.kind.toUpperCase()), '', file.id)).join('')}
      ${art ? '' : action('edit', 'Edit as revision') + action('file', 'File in Government Records')}
      ${action('rename', 'Rename')}${action('delete', 'Delete', 'dossier-delete')}</div>
    ${art && item.prompt ? `<details><summary>Saved prompt</summary><p>${e(item.prompt)}</p></details>` : ''}
  </article>`;
}

function body(model, art, current) {
  const collection = art ? model.artwork : model.reports;
  const label = art ? 'artwork' : 'report';
  const selected = collection.find(item => item.id === current) || collection[0];
  return `<div class="xr-actions xr-tabs">
    ${action('reports', 'Reports · ' + model.reports.length, art ? '' : primary)}
    ${action('gallery', 'Artwork · ' + model.artwork.length, art ? primary : '')}
  </div><div class="xr-actions">
    ${action('create', art ? 'Create artwork' : 'Create report')}
    ${art ? '' : action('write', 'Write report')}
    ${action('import', 'Import ' + label)}
    ${(art ? model.reports.some(item => item.canIllustrate) : selected?.canIllustrate) && model.artwork.length
      ? action('illustrate', 'Illustrate report') : ''}
  </div>
  ${selected ? `<label>Saved ${art ? 'image' : 'revision'}<select data-xr-saved>
      ${collection.map((item, i) => option(item.id, [collection.length - i, item.gameDate || item.settings?.gameDate, name(item),
        item.review && 'Review'].filter(Boolean).join(' · '), selected.id)).join('')}
    </select></label>${saved(selected, art)}` :
    `<p class="xr-empty">${art ? 'Prepare an image prompt or import a PNG, JPEG or WebP.' :
      'Write or generate a report, or import a PDF, JSON, Markdown or text file. Each revision keeps its original evidence.'}</p>`}
  <p data-xr-feedback role="status" hidden></p>`;
}

function creation(model, art, source) {
  const provider = model.providers.openai;
  const modelId = provider.available && (art ? provider.imageModel : provider.textModel);
  return `${art ? `<label>Evidence<select name="sourceReportId">${choices(model.reports, 'Current dossier', source)}</select></label>` : ''}
    <label>${art ? 'Artwork' : 'Report'} type<select name="${art ? 'artType' : 'reportType'}">
      ${(art ? model.artTypes : model.reportTypes).map(value => option(value, value)).join('')}
    </select></label>
    <label>Additional direction (optional)<textarea rows="3" maxlength="500" name="notes"></textarea></label>
    ${art ? `<label>Reference image<select name="referenceId">${choices(model.artwork, 'No reference')}</select></label>
      <div class="xr-pair"><label>Size<select name="size">${['1536x1024', '1024x1536', '1024x1024', 'auto'].map(v => option(v,v)).join('')}</select></label>
      <label>Quality<select name="quality">${['low', 'medium', 'high', 'auto'].map(v => option(v,v,'medium')).join('')}</select></label></div>`
    : `<label>Illustration<select name="artworkId">${choices(model.artwork, 'No illustration')}</select></label>
       <label>Classification<input name="classification" maxlength="80" value="${e(model.reportClassification)}"></label>`}
    <p>Prepare a prompt to use elsewhere and import the result here. ${modelId ?
    `OpenAI uses API credits and sends the selected entry, relevant lore${art ? ' and any selected report and reference image' : ''} to ${e(modelId)}.` :
    'Configure OpenAI in Settings to generate online.'}</p>
    ${(art ? model.artwork : model.reports).length ? '<p>Generating again keeps all earlier versions.</p>' : ''}
    <div hidden data-xr-prompt><label>Prepared prompt<textarea readonly rows="9"></textarea></label>
      <div class="xr-actions">${action('copy', 'Copy prompt')}${action('attach', 'Import result')}</div></div>
    <div class="xr-actions">${action('prompt', 'Prepare prompt')}
      ${art ? '' : action('local', 'Generate offline', primary)}
      ${modelId ? action('openai', 'Generate with OpenAI', art ? primary : '') : ''}</div>`;
}

export function mountXenoReports(root, { request, entry, onChange, previewFile, saveFile, openExternal, pickFile, reportId }) {
  let active = true, model, current = reportId, art = reportId === 'gallery', busy = false;
  let pdfTask, pageGeneration = 0, dialog, drawing;
  const find = selector => root.querySelector(selector);
  const call = (operation, data = {}) => request(operation, { ...data, entryId: entry.id, version: model?.version });
  const selected = () => (art ? model.artwork : model.reports).find(item => item.id === current);
  const query = file => ({ xenoId: entry.id, fileId: file.id });
  const abort = new AbortController();
  const clean = () => {
    pageGeneration++;
    if (pdfTask) void pdfTask.destroy().catch(() => {});
    pdfTask = drawing = null;
  };

  function feedback(text, error = false) {
    const box = (dialog?.open && dialog.querySelector('[data-xr-problem]')) || find('[data-xr-feedback]');
    if (!box) return;
    box.hidden = !text;
    box.textContent = text;
    box.setAttribute('role', error ? 'alert' : 'status');
  }

  function render(message = '') {
    if (!active) return;
    clean();
    dialog?.close();
    const collection = art ? model.artwork : model.reports;
    current = selected()?.id || collection[0]?.id;
    root.innerHTML = `<section class="xr dossier-page">${body(model, art, current)}
       <dialog aria-labelledby="xr-heading" class="dossier-dialog"></dialog></section>`;
    dialog = find('dialog');
    dialog.addEventListener('close', () => {
      if (!dialog.open) clean();
    });
    feedback(message);
    const img = find('.xr-picture img');
    if (img) {
      const item = selected();
      img.alt = name(item);
      previewFile(query(item)).then(file => {
        if (img.isConnected) img.src = approvedPreview(file.url);
      }).catch(error => { if (img.isConnected) feedback(errorText(error), true); });
    }
  }

  function modal(title, html) {
    dialog.innerHTML = `<header><h3 id="xr-heading">${e(title)}</h3>${action('close', 'Close')}</header>
      <div class="dossier-dialog-form">${html}<p hidden data-xr-problem role="alert"></p></div>`;
    dialog.oncancel = event => { if (busy) event.preventDefault(); };
    dialog.showModal();
  }

  async function run(fn, message = '') {
    if (busy || !active) return;
    busy = true;
    root.setAttribute('aria-busy','true');
    const controls = [...root.querySelectorAll('button:enabled, select:enabled, input:enabled, textarea:enabled')];
    for (const node of controls) node.disabled = true;
    feedback(message);
    try { await fn(); }
    catch (error) { if (active) feedback(errorText(error), true); }
    finally {
      busy = false;
      if (active) {
        root.removeAttribute('aria-busy');
        for (const node of controls) node.disabled = false;
      }
    }
  }

  async function update(operation, data, message, showArt = art, preserve = false) {
    const result = await call(operation, data);
    if (!active) return;
    model = result;
    art = showArt;
    if (!preserve) current = undefined;
    render(message);
    onChange?.();
  }

  function editor(editing) {
    const sourceReportId = editing ? current : undefined;
    void openReportEditor(dialog, {
      editing, headingId: 'xr-heading', errorText,
      load: () => call('xenoReports', { action: 'draft', reportId: sourceReportId }),
      save: draft => update('saveXenoReport', { action: 'manual', sourceReportId, ...draft }, 'Report saved.', false),
    });
  }

  async function preview(item) {
    const file = art ? item : item.files.find(row => row.kind === 'pdf');
    const artifact = await previewFile(query(file));
    if (!active) return;
    const url = approvedPreview(artifact.url);
    modal(name(item), `<div data-xr-preview>Loading…</div>
      <div class="xr-actions"><span data-xr-pages></span>
        ${action('export', 'Export', '', file.id)}${openExternal ? action('external', 'Open externally', '', file.id) : ''}</div>`);
    const panel = find('[data-xr-preview]');
    const generation = pageGeneration;
    if (art) {
      const img = new Image();
      img.alt = name(item);
      img.src = url;
      await img.decode();
      panel.replaceChildren(img);
      return;
    }
    const library = await pdfLibrary();
    if (generation !== pageGeneration) return;
    pdfTask = library.getDocument({ url, isEvalSupported: false, useWorkerFetch: false, useWasm: false, enableXfa: false,
      standardFontDataUrl: new URL('../vendor/pdfjs/standard_fonts/', import.meta.url).href,
      cMapUrl: new URL('../vendor/pdfjs/cmaps/', import.meta.url).href, cMapPacked: true });
    const pdf = await pdfTask.promise;
    if (generation !== pageGeneration) return;
    drawing = async number => {
      const page = await pdf.getPage(number);
      const canvas = document.createElement('canvas');
      const natural = page.getViewport({ scale: 1 });
      const scale = Math.min(2 * Math.max(1, panel.clientWidth - 12) / natural.width,
        8192 / Math.max(natural.width, natural.height), Math.sqrt(10000000 / (natural.width * natural.height)));
      const viewport = page.getViewport({ scale });
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      canvas.setAttribute('aria-label', 'Page ' + number + ' of ' + pdf.numPages);
      await page.render({ canvas, canvasContext: canvas.getContext('2d'), viewport }).promise;
      if (generation !== pageGeneration) return;
      panel.replaceChildren(canvas);
      panel.scrollTop = 0;
      find('[data-xr-pages]').innerHTML = `${number > 1 ? action('page', 'Previous', '', number - 1) : ''}
        Page ${number} of ${pdf.numPages} ${number < pdf.numPages ? action('page', 'Next', '', number + 1) : ''}`;
    };
    await drawing(1);
  }

  const field = key => dialog.querySelector(`[name="${key}"]`);
  const values = () => Object.fromEntries([...dialog.querySelectorAll('[name]')].map(input => [input.name, input.value]));
  root.addEventListener('change', event => {
    if (busy) return;
    if (event.target.hasAttribute('data-xr-saved')) {
      current = event.target.value;
      render();
    }
    if (event.target.name === 'sourceReportId' && field('artType')) {
      void run(async () => {
        const { artTypes } = await call('xenoReports', { ...values(), action: 'artTypes' });
        if (active) field('artType').innerHTML = artTypes.map(value => option(value, value, field('artType').value)).join('');
      });
    }
  }, { signal: abort.signal });
  root.addEventListener('input', () => {
    const preview = find('[data-xr-prompt]');
    if (preview) preview.hidden = true;
  }, { signal: abort.signal });

  async function command(key, id) {
    const item = selected();
    const data = values();
    const type = art ? 'Artwork' : 'Report';
    const identity = art ? { fileId: current } : { reportId: current };
    switch (key) {
      case 'gallery':
      case 'reports':
        art = key === 'gallery';
        render();
        break;
      case 'create':
        modal(art ? 'New artwork' : 'New report', creation(model, art));
        break;
      case 'prompt': {
        const result = await call('xenoReports', { ...data, action: art ? 'artPrompt' : 'reportPrompt' });
        if (!active) return;
        const prepared = find('[data-xr-prompt]');
        prepared.hidden = false;
        prepared.querySelector('textarea').value = result.prompt;
        prepared.scrollIntoView({ block: 'nearest' });
        break;
      }
      case 'copy':
        await navigator.clipboard.writeText(find('[data-xr-prompt] textarea').value);
        feedback('Prompt copied.');
        break;
      case 'local':
      case 'openai':
        await update('saveXeno' + type, { ...data, provider: key, confirmRegeneration: true }, type + ' saved.');
        break;
      case 'import': {
        const filePath = await pickFile({kind: art ? 'artwork' : 'manual-report'});
        if (active && filePath) await update('importXeno' + type, { filePath }, type + ' imported.');
        break;
      }
      case 'attach': {
        const filePath = await pickFile({ kind: art ? 'artwork' : 'manual-report' });
        if (active && filePath) {
          const link = art ? { sourceReportId: data.sourceReportId, prompt: find('[data-xr-prompt] textarea').value } : {};
          await update('importXeno' + type, { filePath, ...link }, type + ' imported.');
        }
        break;
      }
      case 'illustrate':
        modal('Illustrate report', `<p>This saves a new edition with the selected report’s original evidence and text.</p>
          <label>Report<select name="sourceReportId">${choices(model.reports.filter(r => r.canIllustrate), 'Choose report', art ? '' : current)}</select></label>
          <label>Artwork<select name="artworkId">${choices(model.artwork, 'Choose artwork', art ? current : '')}</select></label>
          ${action('illustrated', 'Save illustrated edition', primary)}`);
        break;
      case 'illustrated':
        await update('saveXenoReport', { ...data, action: 'illustrate', confirmRegeneration: true }, 'Illustrated edition saved.', false);
        break;
      case 'rename':
        modal('Rename ' + type.toLowerCase(), `<label>Archive title<input name="title" maxlength="160" value="${e(name(item))}"></label>
          <p>The saved file contents and any filed copies stay unchanged.</p>${action('renamed', 'Save title', primary)}`);
        field('title').select();
        break;
      case 'renamed':
        await update('saveXeno' + type, { ...identity, title: data.title, action: 'rename' }, type + ' renamed.', art, true);
        break;
      case 'delete':
        modal('Delete ' + type.toLowerCase() + '?', `<p>Delete “${e(name(item))}”${art ? ' from this gallery' : ' and its PDF and JSON files'}?
          All other reports, artwork and Government Records copies will remain.</p>
          ${action('confirmed', 'Delete ' + type.toLowerCase(), 'dossier-delete')}`);
        break;
      case 'confirmed':
        await update('deleteXeno' + type, { ...identity, confirm: true, confirmDeletion: true }, type + ' deleted.');
        break;
      case 'file': {
        const result = await call('keepHistoricalRecord', { reportKind: 'xeno', reportId: current });
        if (active) feedback(result.alreadyFiled ? 'This edition is already in Government Records.' : 'Filed in Government Records.');
        break;
      }
      case 'external': await openExternal(query({ id })); break;
      case 'export': await saveFile(query({ id })); break;
      case 'view': await preview(item); break;
      case 'page': if (drawing) await drawing(Number(id)); break;
    }
  }

  root.addEventListener('click', event => {
    const button = event.target.closest('[data-xr-action]');
    if (!button || busy) return;
    const { xrAction: key, xrId: id } = button.dataset;
    event.stopPropagation();
    if (key === 'close') { dialog.close(); return; }
    if (key === 'edit' || key === 'write') { editor(key === 'edit'); return; }
    void run(() => command(key, id), ['openai', 'local'].includes(key) ? 'Generating…' : '');
  }, { signal: abort.signal });

  root.innerHTML = '<p data-xr-feedback role="status">Reading the archive…</p>';
  void run(async () => {
    model = await call('xenoReports');
    render();
  }, 'Reading the archive…');
  return () => {
    active = false;
    abort.abort();
    clean();
    dialog?.close();
  };
}
