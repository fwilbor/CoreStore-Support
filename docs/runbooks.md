# CoreStore Support — Runbooks

What to do when something needs doing or goes wrong in production. Each section says how you would notice, what to check and what to do. Keep this beside `docs/deployment.md`.

Log lines mentioned here come from the API and the worker. They hold no customer text, email addresses or secrets.

---

## 1. Release a new version

1. CI is green on the commit (tests, lint, build, scans).
2. If the release has a new migration, run it in the production SQL Editor **first**. Migrations are written so the previous version of the code keeps working after them.
3. Deploy the API and the worker, then the frontend.
4. Check `/ready`, sign in, and send one test lead.

**To go back:** redeploy the previous version of the code. Do not try to undo a migration by hand: the older code works with the newer database. If data was damaged, see section 4.

## 2. The backend will not start

**You see:** the deploy fails, and the log says `CoreStore Support will not start in production:` followed by a list.

That is the production check (`config_check.py`). Each line names a setting. Fix the setting on the host and redeploy. The commonest causes:

- `CORESTORE_ADMIN_TOKEN is set` — remove it. It is for local development only.
- `CORESTORE_ALLOWED_ORIGINS must list only https addresses` — a `http://` or `localhost` address was left in.
- `CORESTORE_RATE_LIMIT_STORE must be "database"` — set it, and check migration 014 has been run.

## 3. Customers get errors, or the assistant is not answering

Check in this order:

| Check | If it fails |
|---|---|
| `https://<api>/health` answers | The API is down: look at the host's status and the deploy log |
| `https://<api>/ready` answers 200 | The database cannot be reached: check Supabase's status page and the project. The customer page shows "unable to connect" and nothing is reported as saved |
| Log has `Assistant error:` | The AI provider is failing. Customers are told the assistant is unavailable and offered a person. Check OpenAI's status page and the key's spending limit. It recovers on its own |
| Log has `AI allowance reached` | Section 5 |
| Many `status=429` lines | Rate limits are refusing requests: section 5 |
| Log has `Shared rate limits unavailable` | The limit counters in the database cannot be reached. Limits are still applied, per process. Check migration 014 and the database |

Leads and tickets are never reported as saved when they were not: a failed save answers with an error and the customer is asked to try again.

## 4. Backups and restoring

**Targets:** lose no more than 24 hours of data, and be running again within 4 hours.

**What is backed up, and by whom:**

- Supabase backs up the whole project on its own schedule. Check your plan: how often, and how far back.
- `restore_drill.py --keep` takes an extra copy of CoreStore's own tables whenever you run it.

**The drill** (do it before the pilot starts, then monthly, and after any migration that rewrites data):

```bash
cd backend
export SOURCE_DATABASE_URL='postgresql://...'   # Supabase: Project Settings -> Database
python restore_drill.py --keep ../backups/$(date +%F)
unset SOURCE_DATABASE_URL
```

It takes a backup, restores it into a throwaway database on your machine, checks every table came back with the same number of rows and with its access rules, and prints how long it took. The production database is only read.

- Needs the Postgres tools, at least as new as Supabase's Postgres version.
- The `backups/` folder holds customer details. It is ignored by git. Keep it on an encrypted disk and delete old copies.
- Write the date and the result in section 8.

**Restoring for real:**

1. Decide the moment to go back to. Everything after it is lost.
2. Stop the API and the worker, so nothing new is written.
3. Restore in Supabase (**Database → Backups**) to that moment. This is the complete restore, including accounts.
4. If Supabase's backup cannot be used, restore a `--keep` copy into a new project: run the migrations there first, then `pg_restore --data-only` the `public.dump` file. Accounts must be re-invited, because passwords are not in that copy.
5. Start the API and worker, check `/ready`, sign in, and compare a few records with what you expect.
6. Tell affected businesses what was lost and between which times.

## 5. Limits and the AI allowance

**A business reached its daily AI allowance.** Customers are told the assistant has answered as many questions as it can today and are offered a person. The business's activity log shows "reached today's AI allowance", and "used 80%" before it. The allowance starts again at midnight UTC.

- To see today's use:
  ```sql
  select b.name, u.requests, u.refused, u.used_tokens, u.reserved_tokens
  from ai_usage_daily u join businesses b on b.id = u.business_id
  where u.day = (now() at time zone 'utc')::date
  order by u.used_tokens desc;
  ```
- To raise one business's allowance:
  ```sql
  update businesses set daily_ai_token_cap = 4000000 where id = '<business id>';
  ```
- If the use looks like abuse and not real customers, do not raise it. Check the business's allowed websites, and lower `CORESTORE_VISITOR_CHAT_LIMIT_PER_MINUTE`.

**The whole deployment reached `CORESTORE_DAILY_TOKEN_CAP`.** Every business is affected. Raise the setting on the host and redeploy, after checking in the query above which business used it.

**Rate limits are too tight or too loose.** Each limit is a setting in `backend/.env.example`. Change it on the host and redeploy. To clear the counters at once: `delete from rate_limit_counters;`

**Every visitor seems to share one limit** (strangers get "too many requests" after a few chats). The backend is counting the proxy's address instead of each visitor's: `CORESTORE_TRUSTED_PROXIES` is unset or wrong. Render's hop count isn't documented, so check it once: set `CORESTORE_SESSION_START_LIMIT_PER_10_MINUTES=3` temporarily, load the customer page four times from a phone on mobile data (the fourth should be refused), then once from a laptop on a different connection (should work). If the laptop is refused too, the setting is wrong; try `2`. Put the limit back afterwards.

## 6. Alerts are not arriving

**You see:** alerts stuck at "Waiting" or "Needs review" in the Alerts tab, or the worker's log is silent.

1. Is the worker running? It is a separate process from the API.
2. `Alerts cannot be sent yet` in its log: a Resend setting is missing.
3. Alerts at "Needs review": the provider refused them for good (for example an invalid address). Fix the recipient in the Alerts tab and choose "Send again".
4. Alerts at "Unknown": the send may or may not have gone. Sending again can produce a second email.

**What to watch.** Set these up as log or metric alerts on the host:

| Signal | Why |
|---|---|
| `/ready` not 200 for 2 minutes | The database cannot be reached |
| `status=5` (any 5xx) more than a few a minute | Something is failing |
| A burst of `status=429` | Abuse, or limits set too low |
| `AI allowance reached` | A business, or the deployment, is out of allowance |
| `Assistant error:` repeating | The AI provider is failing |
| No worker log line for 10 minutes while alerts wait | The worker has stopped |

## 7. Secrets

**Rotating a secret** (do this on a schedule, and at once if one may have leaked):

| Secret | How | Effect |
|---|---|---|
| `SUPABASE_SECRET_KEY` | Create a new secret key in Supabase, set it on the API and worker, redeploy, then delete the old key | None if done in that order |
| `OPENAI_API_KEY` | New key in OpenAI, set it, redeploy, revoke the old one | None |
| `RESEND_API_KEY` | Same | None |
| `RESEND_WEBHOOK_SECRET` | Roll it in Resend, set it, redeploy | Delivery reports sent in between are refused; alerts stay at "Sent" |
| `CORESTORE_SESSION_SECRET` | Set a new value, redeploy | Every open customer chat ends and must be started again |

**A secret was committed to the repository.** Rotate it now: removing the commit is not enough, because it stays in the history and in every copy. CI's secret scan fails the build when it finds one.

**Someone can't sign in.** They choose "Forgot password?" on the sign-in page and follow the emailed link. If no email arrives: check that custom SMTP is set up in Supabase (the built-in sender allows only a few emails an hour), that `https://<dashboard address>/admin` is in the redirect addresses, and that they are using the address their account was created with. As a last resort, an owner can send a reset from **Authentication → Users** in Supabase.

**A staff account was taken over.** In the Team tab, remove the member (their access ends at once). In Supabase, reset the password or delete the user. Read the activity log in the Privacy tab for what the account did.

## 8. Privacy requests and incidents

**A customer asks for deletion** by a route other than the assistant's form: use "Delete a customer's records" in the Privacy tab with their email address. The deletion is recorded in the activity log.

**Customer data may have been seen by someone it should not have been.** Write down what, when and how you know. Stop the cause (remove the member, rotate the secret, take the page down). Tell the affected business promptly: they decide, with their own advisers, who else must be told.

## 8b. The demo assistant on the front page

The front page carries the real widget for the deployment's default business ("CoreStore AI"), so visitors can try the product. It answers only from that business's profile and published articles.

**It doesn't appear on the front page.** The site's address must be listed under "Websites allowed to show the assistant" in the default business's Website Widget tab (both `https://www.corestoreai.com` and `https://corestoreai.com`). The browser console on the page says so when that is the cause. The "Try it" buttons then fall back to opening `/chat`.

**It answers "a representative will confirm" to everything.** Its articles are out of date or unpublished. `backend/maintenance/refresh_default_business.sql`, pasted into the SQL Editor, replaces the profile and the eight articles with the current ones from `backend/business_config.json` and `backend/knowledge_base.json` (old text stays in the version history). It leaves business hours, websites and alert recipients alone. Safe to run again.

**It costs money.** Every answer is an OpenAI call. The usual limits apply (10 messages a minute per visitor, the business's daily token cap). If the front page draws abuse, lower the default business's `daily_ai_token_cap` in the SQL Editor, or remove the site from its allowed websites to switch the demo off without a deploy.

## 9. Sign-ups

**Someone signed up and got no email.** Supabase sends it (Authentication → Logs shows the attempt). The usual causes: the built-in sender's hourly limit, when custom SMTP is not set up yet; or the address already had an account, in which case Supabase sends nothing and the person should use "Forgot password?" on the sign-in page, which gives them a working link. Signing up again with the same address within 7 days sends the email again without creating a second business.

**A sign-up looks like spam.** Nothing can be seen or done with a business until its address is confirmed, and it is deleted by the daily clean-up after 7 days if nobody signs in. To remove one at once: `delete from businesses where slug = '<slug>' and created_via = 'signup'` in the SQL Editor. If sign-ups keep coming, lower `CORESTORE_SIGNUP_LIMIT_PER_HOUR` / `CORESTORE_SIGNUP_LIMIT_PER_DAY`, or set `CORESTORE_SIGNUPS=off` to close the page while you look.

**To see recent sign-ups, and which plan each chose:** `select name, slug, industry, requested_plan, created_at from businesses where created_via = 'signup' order by created_at desc`. `requested_plan` is `starter`, `assisted` or empty ("Not sure yet"); an `assisted` sign-up expects a set-up call, so contact them first.

## 10. Drill and incident record

| Date | What | Result | By |
|---|---|---|---|
| | Restore drill | | |
