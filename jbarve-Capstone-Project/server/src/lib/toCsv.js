// Used by the server and by the web pages, so keep it free of other imports.

/** columns = [[heading, (row) => value], ...] */
export function toCsv(columns, rows) {
  const lines = [columns.map(([heading]) => cell(heading))];
  for (const row of rows) lines.push(columns.map(([, value]) => cell(value(row))));
  // The leading mark makes Excel read the file as UTF-8.
  return '\uFEFF' + lines.map((line) => line.join(',')).join('\r\n') + '\r\n';
}

function cell(value) {
  let text = value === null || value === undefined ? '' : String(value);
  // Stops spreadsheet programs from running text as a formula.
  if (typeof value !== 'number' && /^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}
