import { escapeText } from './views.js';

const collator = new Intl.Collator('en-GB', { numeric: true, sensitivity: 'base' });

export function nextSort(sort, key) {
  return { key, direction: sort?.key === key && sort.direction === 'ascending' ? 'descending' : 'ascending' };
}

function valueOrMissing(value) {
  if (Number.isFinite(value)) return value;
  if (typeof value === 'string') return value.trim() || null;
  return null;
}

function compareValues(left, right, factor) {
  if (left === null || right === null) return Number(left === null) - Number(right === null);
  const leftNumeric = typeof left === 'number';
  const rightNumeric = typeof right === 'number';
  if (leftNumeric !== rightNumeric) return factor * (leftNumeric ? -1 : 1);
  if (leftNumeric) return factor * Math.sign(left - right);
  return factor * collator.compare(left, right);
}

export function sortRows(rows, sort, accessors) {
  if (!sort || !Object.hasOwn(accessors, sort.key)) return rows;
  const value = accessors[sort.key];
  const factor = sort.direction === 'descending' ? -1 : 1;
  return rows.map(row => ({ row, value: valueOrMissing(value(row)) }))
    .sort((a, b) => compareValues(a.value, b.value, factor))
    .map(entry => entry.row);
}

export function sortHeader(label, key, sort, { scope, className } = {}) {
  const active = sort?.key === key;
  const { direction } = nextSort(sort, key);
  const current = active ? (sort.direction === 'descending' ? 'descending' : 'ascending') : null;
  const arrow = current === 'ascending' ? '↑' : current === 'descending' ? '↓' : '↕';
  return `<th scope="col"${className ? ` class="${escapeText(className)}"` : ''}${current ? ` aria-sort="${current}"` : ''}>
    <button type="button" class="table-sort-button" data-table-sort="${escapeText(key)}"${scope ? ` data-table-sort-scope="${escapeText(scope)}"` : ''}
      title="${escapeText(`Sort by ${label}, ${direction}`)}">
      <span>${escapeText(label)}</span><span class="table-sort-direction" aria-hidden="true">${arrow}</span>
    </button>
  </th>`;
}
