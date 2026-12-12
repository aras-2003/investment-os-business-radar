// Deployment must keep gateway JWT verification enabled; not yet authorized.
import { createWorker } from "./treasury_worker_v1.ts";

Deno.serve(createWorker(
  Deno.env.get("SUPABASE_URL") ?? "",
  Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? "",
));
