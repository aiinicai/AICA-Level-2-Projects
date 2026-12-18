import { parse } from 'csv-parse/sync';
import { AppError } from './errors.js';

export function fromCsv(text) {
  try {
    return parse(text, {
      bom: true,
      columns: (headings) => headings.map((h) => h.trim().toLowerCase()),
      skip_empty_lines: true,
      skip_records_with_empty_values: true,
      trim: true,
    });
  } catch (error) {
    throw new AppError(400, `The CSV file could not be read: ${error.message}`);
  }
}
