import "server-only";
import { createClient } from "@supabase/supabase-js";

// Service-role client: bypasses Row Level Security. Only ever used in server routes,
// never shipped to the browser ("server-only" makes the build fail if it is imported there).
export const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
  auth: { persistSession: false },
});
