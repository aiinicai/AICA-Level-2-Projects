import { AppError } from '../lib/errors.js';

/** Every request needs a valid login token AND an active profile. */
export function authenticate({ auth, db }) {
  return async (req, res, next) => {
    const token = req.get('authorization')?.match(/^Bearer (.+)$/)?.[1];
    const userId = token ? await auth.verify(token) : null;
    if (!userId) throw new AppError(401, 'Please sign in.');

    const { rows } = await db.query('select id, email, full_name, role, active from profiles where id = $1', [userId]);
    if (!rows[0]?.active) {
      throw new AppError(403, 'Your login is not active in this app. Please contact your administrator.');
    }
    req.user = rows[0];
    next();
  };
}
