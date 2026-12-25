import { createServerFn } from "@tanstack/react-start";
import { ensureDemoData } from "./demo.server";

// Public on purpose: it only creates the published demo accounts and demo data once, and returns no data.
export const ensureDemo = createServerFn({ method: "POST" }).handler(async () => ensureDemoData());
