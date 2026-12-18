import { AppError } from '../lib/errors.js';

const requireRole = (...roles) => (req, res, next) => {
  if (!roles.includes(req.user.role)) throw new AppError(403, 'Your role does not allow this action.');
  next();
};

export const adminOnly = requireRole('admin');
export const canEdit = requireRole('admin', 'it_staff');
