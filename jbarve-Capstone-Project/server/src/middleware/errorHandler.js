import { ZodError } from 'zod';

// Friendly wording for rules enforced by the database.
const CONSTRAINTS = {
  assets_make_serial_key: ['serial_number', 'This serial number already exists for the same make.'],
  asset_types_name_key: ['name', 'This name already exists.'],
  asset_types_code_key: ['code', 'This code already exists.'],
  locations_place_key: ['site', 'This location already exists.'],
  vendors_name_key: ['name', 'This vendor already exists.'],
  people_employee_code_key: ['employee_code', 'This employee code already exists.'],
  assignments_one_open_key: [null, 'This asset is already issued to someone.'],
  assignments_dates: ['returned_on', 'The return date cannot be before the issue date.'],
  maintenance_dates: ['closed_on', 'The closing date cannot be before the opening date.'],
  purchases_warranty_dates: ['warranty_end', 'The warranty end cannot be before its start.'],
};

export function describeError(error) {
  if (error instanceof ZodError) {
    const fields = {};
    for (const issue of error.issues) fields[issue.path.join('.')] ??= issue.message;
    return { status: 400, message: 'Please correct the highlighted fields.', fields };
  }
  if (CONSTRAINTS[error.constraint]) {
    const [field, message] = CONSTRAINTS[error.constraint];
    return { status: 409, message, fields: field ? { [field]: message } : undefined };
  }
  if (error.code === '23503') return { status: 400, message: 'A selected item no longer exists. Please reload and try again.' };
  if (error.code === '23514' && !error.constraint) return { status: 409, message: error.message };
  if (error.code === 'LIMIT_FILE_SIZE') return { status: 400, message: 'The file is larger than 10 MB.' };
  // AppError, and bad requests reported by Express itself.
  if (error.status >= 400 && error.status < 600) return { status: error.status, message: error.message, fields: error.fields };
  return null;
}

// Express recognises an error handler by its four arguments.
export function errorHandler(error, req, res, next) {
  if (res.headersSent) return next(error);
  const known = describeError(error);
  if (!known) {
    console.error(`${req.method} ${req.path} failed:`, error);
    return res.status(500).json({ error: 'Something went wrong on the server. Please try again.' });
  }
  res.status(known.status).json({ error: known.message, fields: known.fields });
}
