import { backend } from './client';
import type { Company, Plant, ReasonCode } from './types';

export async function listCompanies() {
  return (await backend.list<Company>('company', { order: [{ col: 'company_code' }] })).rows;
}
export async function listPlants() {
  return (await backend.list<Plant>('plant', { order: [{ col: 'plant_code' }] })).rows;
}
export async function listReasonCodes() {
  return (await backend.list<ReasonCode>('reason_code', { order: [{ col: 'code' }] })).rows;
}
