/** An error whose message is safe and useful to show to the person using the app. */
export class AppError extends Error {
  constructor(status, message, fields) {
    super(message);
    this.status = status;
    this.fields = fields;
  }
}

export const notFound = (what) => new AppError(404, `${what} not found`);
export const conflict = (message) => new AppError(409, message);
export const invalid = (fields) => new AppError(400, 'Please correct the highlighted fields.', fields);
