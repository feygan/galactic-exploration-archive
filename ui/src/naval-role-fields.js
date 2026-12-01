import { escapeText } from './views.js';

function fieldName(groupId) {
  return 'navalRole-' + groupId;
}

export function normaliseNavalRoles(groups = [], selections = {}) {
  return Object.fromEntries(groups.map(group => {
    const selected = selections?.[group.id];
    const value = group.options.some(option => option.id === selected) ? selected : 'none';
    return [group.id, value];
  }));
}

export function navalRoleFields(groups = [], selections = {}) {
  const roles = normaliseNavalRoles(groups, selections);
  return groups.map(group => '<label>' + escapeText(group.label) +
    '<select name="' + escapeText(fieldName(group.id)) + '" data-naval-role="' + escapeText(group.id) + '">' +
    group.options.map(option => '<option value="' + escapeText(option.id) + '"' +
      (option.id === roles[group.id] ? ' selected' : '') + '>' + escapeText(option.label) + '</option>').join('') +
    '</select></label>').join('');
}

export function navalRolesFromForm(groups = [], values = {}) {
  const roles = Object.fromEntries(groups.map(group => [group.id, values[fieldName(group.id)]]));
  return normaliseNavalRoles(groups, roles);
}

export function navalRoleLabels(roles, groups = [], savedLabels) {
  return groups.map(group => {
    const role = roles?.[group.id];
    if (role === 'none') return '';
    return savedLabels?.[group.id] || group.options.find(option => option.id === role)?.label || '';
  }).filter(Boolean);
}
