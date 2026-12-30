import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

/** Unwraps a database reply, turning a failure into an Error the UI can show. */
export function must<T>(result: { data: T; error: { message: string } | null }): T {
  if (result.error) throw new Error(result.error.message);
  return result.data;
}

/** A write by an organiser: shows a toast and refreshes every organiser list. */
export function useSave<T>(action: (input: T) => Promise<unknown>, done: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: () => {
      toast.success(done);
      return queryClient.invalidateQueries({ queryKey: ["org"] });
    },
    onError: (error) => toast.error(`That did not save. ${error.message}`),
  });
}
