import type { Actions } from "../../server/src/actions";
import { createActionClient } from "#runtime/client";
export const api = createActionClient<typeof Actions>();
export type { ApiRequest, ApiResponse } from "#runtime/client";
