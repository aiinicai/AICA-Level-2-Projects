import { useQuery } from '@tanstack/react-query';
import { listCompanies, listPlants, listReasonCodes } from '@/api/reference';

export function useCompanies() {
  return useQuery({ queryKey: ['companies'], queryFn: listCompanies, staleTime: 3600_000 });
}
export function usePlants() {
  return useQuery({ queryKey: ['plants'], queryFn: listPlants, staleTime: 3600_000 });
}
export function useReasonCodes() {
  return useQuery({ queryKey: ['reason-codes'], queryFn: listReasonCodes, staleTime: 3600_000 });
}
