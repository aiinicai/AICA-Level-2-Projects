import { invalid } from '../lib/errors.js';

/**
 * Checks the extra fields of an asset against the definition on its type.
 * "existing" keeps values of fields that were later removed from the type.
 */
export function checkCustomValues(fields, values, existing = {}) {
  const result = { ...existing };
  const errors = {};
  for (const field of fields) {
    const fail = (message) => { errors[`custom_values.${field.key}`] = message; };
    const raw = values[field.key];
    const value = typeof raw === 'string' ? raw.trim() : raw;
    delete result[field.key];
    if (value === undefined || value === null || value === '') {
      if (field.required) fail('Required');
    } else if (field.type === 'number') {
      if (Number.isFinite(Number(value))) result[field.key] = Number(value);
      else fail('Enter a number');
    } else if (field.type === 'date') {
      if (isDate(value)) result[field.key] = value;
      else fail('Enter a valid date');
    } else if (field.type === 'select') {
      if (field.options.includes(value)) result[field.key] = value;
      else fail(`Choose one of: ${field.options.join(', ')}`);
    } else if (String(value).length > 500) {
      fail('Use 500 characters or fewer');
    } else {
      result[field.key] = String(value);
    }
  }
  if (Object.keys(errors).length) throw invalid(errors);
  return result;
}

function isDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value);
}
