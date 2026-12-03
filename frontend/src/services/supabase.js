// ==========================================
// CORESTORE SUPPORT
// Supabase Auth client (IMP-012)
// ==========================================
//
// Used only for administrator sign-in. Business
// data is always requested through the CoreStore
// API, which enforces access with the signed-in
// user's token.
//
// The session is kept in memory only (not in
// localStorage), matching the previous dashboard
// behavior: reloading the page signs you out.

import { createClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL;

const publishableKey =
  import.meta.env.VITE_SUPABASE_PUBLISHABLE_KEY;

export const authConfigured = Boolean(url && publishableKey);

export const supabase = authConfigured
  ? createClient(url, publishableKey, {
      auth: {
        persistSession: false,
        autoRefreshToken: true,
        detectSessionInUrl: false,
      },
    })
  : null;


// Current access token, refreshed automatically
// by Supabase when it is close to expiring.

export async function getAccessToken() {

  if (!supabase) return null;

  const { data } = await supabase.auth.getSession();

  return data.session?.access_token ?? null;

}
