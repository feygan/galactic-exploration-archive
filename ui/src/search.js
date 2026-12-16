import { escapeText, icon } from './views.js';

const queryLimit = 160;
const labels = new Map([
  ['systems', 'stars'],
  ['bodies', 'planet'],
  ['events', 'events'],
  ['reports', 'reports'],
  ['artwork', 'image'],
  ['xenology', 'xenology'],
  ['history', 'history'],
  ['notes', 'reports'],
]);
const count = new Intl.NumberFormat('en-GB');

function buildHighlights(query) {
  const tokens = [...new Set(query.split(/\s+/).filter(Boolean))].sort((left, right) => right.length - left.length);
  return tokens.length ? new RegExp('(' + tokens.map(token => token.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')', 'giu') : null;
}

function highlighted(text, matches) {
  if (!matches) return escapeText(text);
  return String(text ?? '').split(matches).map((part, index) => index % 2 ? '<mark>' + escapeText(part) + '</mark>' : escapeText(part)).join('');
}

function searchBar(input) {
  return `<form class="archive-search-form" data-archive-search-form role="search">
    <label for="archive-search-query">Search the archive</label>
    <div>
      <span class="archive-search-field">
        ${icon('search', 19)}<input id="archive-search-query" name="archiveQuery" type="search" maxlength="${queryLimit}"
          value="${escapeText(input)}" placeholder="Search names, reports, artwork, events and notes" autocomplete="off" spellcheck="false">
      </span>
      <button type="submit" class="button button-primary">Search</button>
    </div>
  </form>`;
}

function searchPanels(response, feedback) {
  if (feedback) return `<div class="notice notice-${feedback.tone}" role="${feedback.tone === 'error' ? 'alert' : 'status'}">${icon(feedback.tone === 'error' ? 'alert' : 'info', 18)}<span>${escapeText(feedback.text)}</span></div>`;
  if (!response?.query) return '';
  const groups = response.groups ?? [];
  if (!groups.length) {
    return `<section class="widget archive-search-empty" role="status">${icon('search', 24)}<h2>No matches</h2><p>Try a shorter name or a different word.</p></section>`;
  }
  const total = groups.reduce((sum, group) => sum + group.total, 0);
  const matches = buildHighlights(response.query);
  return `<p class="archive-search-count" role="status">${count.format(total)} ${total === 1 ? 'match' : 'matches'}</p>
    <div class="archive-search-groups">${groups.map((group, groupIndex) => `<section class="widget archive-search-group" aria-labelledby="archive-search-group-${groupIndex}">
      <div class="archive-search-group-head">
        ${icon(labels.get(group.id) || 'search', 19)}
        <h2 id="archive-search-group-${groupIndex}">${escapeText(group.label)}</h2>
        <span>${count.format(group.total)}</span>
      </div>
      <ul>${group.items.map((item, itemIndex) => `<li><button type="button" class="archive-search-result" data-search-group="${groupIndex}" data-search-index="${itemIndex}">
        <span>
          <strong>${highlighted(item.title, matches)}</strong>
          ${item.subtitle ? `<small>${highlighted(item.subtitle, matches)}</small>` : ''}
          ${item.snippet ? `<span class="archive-search-snippet">${highlighted(item.snippet, matches)}</span>` : ''}
        </span>
        ${icon('arrow', 15)}
      </button></li>`).join('')}</ul>
      ${group.total > group.items.length ? `<p class="archive-search-limit">Showing ${count.format(group.items.length)} of ${count.format(group.total)} matches. Refine the search to narrow your results.</p>` : ''}
    </section>`).join('')}</div>`;
}

export function createSearchView({ request, onNavigate }) {
  let root;
  let listeners;
  let activeRequest = 0;
  let input = '';
  let response = null;

  function unmount() {
    activeRequest += 1;
    listeners?.abort();
    root = null;
  }

  function results(feedback = null) {
    const area = root?.querySelector('[data-archive-search-results]');
    if (area) area.innerHTML = searchPanels(response, feedback);
  }

  async function search(value) {
    const query = value.trim();
    input = query;
    const token = ++activeRequest;
    response = null;
    if (!query) {
      results();
      return;
    }
    results({ text: 'Searching the archive.', tone: 'info' });
    try {
      const data = await request('search', { query });
      if (activeRequest !== token) return;
      response = data;
      results();
    } catch (error) {
      if (activeRequest !== token) return;
      results({ text: error?.message || 'The archive could not complete the search.', tone: 'error' });
    }
  }

  function bind() {
    const signal = listeners.signal;
    root.addEventListener('submit', event => {
      if (!event.target.matches('[data-archive-search-form]')) return;
      event.preventDefault();
      event.stopPropagation();
      const value = String(new FormData(event.target).get('archiveQuery') ?? '');
      void search(value);
    }, { signal });
    root.addEventListener('input', event => {
      if (event.target.name === 'archiveQuery') input = event.target.value;
    }, { signal });
    root.addEventListener('click', event => {
      const control = event.target.closest('[data-search-index]');
      if (!control) return;
      const result = response?.groups[Number(control.dataset.searchGroup)]?.items[Number(control.dataset.searchIndex)];
      if (result?.action) onNavigate?.(result.action);
    }, { signal });
  }

  function mount(element, { query } = {}) {
    unmount();
    if (!element) return;
    root = element;
    listeners = new AbortController();
    const supplied = typeof query === 'string' ? query : null;
    if (supplied !== null) input = supplied.slice(0, queryLimit);
    root.innerHTML = searchBar(input) + '<div data-archive-search-results></div>';
    bind();
    if (supplied !== null && supplied.trim()) void search(input);
    else if (response?.query && response.query === input) results();
    root.querySelector('[name="archiveQuery"]').focus();
  }

  return { mount, unmount };
}
