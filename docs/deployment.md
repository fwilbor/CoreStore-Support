# CoreStore Support — Deployment

How to put v0.7 on the internet for a controlled pilot. Written for the person doing the deployment. Sections 1 to 9 are host-neutral; section 11 records the pilot deployment that was set up on Render on 2026-12-29, and section 10 is the AWS option for later.

## 1. What has to run

| Part | What it is | Needs |
|---|---|---|
| **API** | `uvicorn main:app` from `backend/` | A host that runs a long-lived Python process (or the container in `backend/Dockerfile`) behind HTTPS |
| **Alert worker** | `python worker.py` from `backend/` | A second long-lived process with the same settings. It sends the owner alert emails |
| **Frontend** | The static files from `npm run build` in `frontend/` | Any static host with HTTPS |
| **Database and sign-in** | A Supabase project | A project used only for production |
| **Email** | Resend | A verified sending domain |
| **AI model** | OpenAI | An API key with a monthly spending limit set in the OpenAI dashboard |

A domain registered at a registrar such as GoDaddy is the *address*. It still needs a host for the API and worker to run on. Point the domain at the host with DNS records once the host is chosen.

### Choosing a host

Any platform that offers these works: a web service, a background worker, a static site, managed HTTPS, and settings held as secrets. Render, Railway and Fly.io all do. The recommendation for the pilot is **Render**, because it has a separate "background worker" type for `worker.py` and static sites with rewrite rules, and deploys from the GitHub repository. **AWS** is the option for later, when more control or scale is needed: see section 10. Nothing in the code is tied to either host. Check current prices before choosing: they are not recorded here.

## 2. Two environments

Keep development and production fully apart (SEC-05):

| | Development | Production |
|---|---|---|
| Supabase project | The one used so far | A new project. (The pilot on Render uses the development project for now; move to a separate project before real customer data accumulates) |
| OpenAI key | Its own key | Its own key, with a spending limit |
| Resend key | Its own key (or none) | Its own key |
| `CORESTORE_SESSION_SECRET` | Optional | Its own value, 32+ characters |
| Development token | Allowed | **Must not be set** |

Never copy a production secret into a `.env` file on a laptop, and never put any secret in a `VITE_` setting: Vite copies those into the files every visitor downloads.

## 3. Set up the production database

1. Create a new Supabase project.
2. In the SQL Editor, run every file in `backend/migrations/` in order, `001` to `017`.
3. **Authentication → Sign In / Providers:** turn off public sign-ups. Keep email confirmation on. (CoreStore's own sign-up page does not need them: the backend creates accounts through Supabase's admin API.)
4. **Authentication → URL Configuration:** set the site address to the dashboard's address and add `https://<dashboard address>/admin` to the redirect addresses. Invitation links and password reset links both return there; a link to any other address is refused by Supabase.
5. Business owners create their own businesses at `/signup` once the site is up. For a business set up by hand (for example the deployment's default business), create the owner's account under **Authentication → Users** and link it with the SQL in the README. Everyone else is invited from the Team tab.
6. Check which backups your Supabase plan includes, and how far back they go. See the runbooks for the restore drill.

## 4. Settings

Set these on the host as secrets, for **both** the API and the worker. `backend/.env.example` explains each one.

**Required in production** (the backend refuses to start without them):

| Setting | Value |
|---|---|
| `CORESTORE_ENV` | `production` |
| `SUPABASE_URL`, `SUPABASE_SECRET_KEY`, `SUPABASE_PUBLISHABLE_KEY` | From the production project |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | |
| `CORESTORE_SESSION_SECRET` | 32+ random characters |
| `CORESTORE_ALLOWED_ORIGINS` | The frontend's `https://` address (comma-separated if several) |
| `CORESTORE_DASHBOARD_URL` | The frontend's `https://` address |
| `CORESTORE_RATE_LIMIT_STORE` | `database` |
| `CORESTORE_ADMIN_TOKEN` | **Not set** |

**Strongly advised** (the backend starts, and logs a warning without them):

| Setting | Value |
|---|---|
| `CORESTORE_TRUSTED_PROXIES` | The number of proxies in front of the API. Usually `1`. Without it every visitor shares one rate limit |
| `CORESTORE_DAILY_TOKEN_CAP` | The most AI tokens all businesses together may use in a day |
| `CORESTORE_DAILY_TOKEN_CAP_PER_BUSINESS` | The most one business may use in a day (default 2,000,000) |
| `CORESTORE_SIGNUPS` | `on` (default) or `off`. Off closes the sign-up page; businesses are then set up by hand |
| `CORESTORE_SIGNUP_LIMIT_PER_HOUR`, `CORESTORE_SIGNUP_LIMIT_PER_DAY` | Sign-ups allowed per visitor per hour (default 3) and for the deployment per day (default 50) |
| `RESEND_API_KEY`, `CORESTORE_ALERT_FROM`, `RESEND_WEBHOOK_SECRET` | For alert and invitation emails |
| `CORESTORE_BUSINESS_ID` | The business served when a page names none |

Check the settings before the first start, from a shell on the host:

```bash
python config_check.py
```

It prints `MUST FIX` for anything that would stop the backend, and `ADVICE` for the rest. It never prints a value.

### Choosing the AI allowance

The allowance is counted in tokens, not money. To turn a daily budget into tokens, divide it by your model's price per token (from OpenAI's price list) and leave a margin. Also set a hard monthly limit in the OpenAI dashboard: that limit is the backstop if anything here is misconfigured.

## 5. Deploy the API and the worker

With a container host, build `backend/Dockerfile` twice:

- API: the default command.
- Worker: command `python worker.py`.

Without containers: `pip install -r requirements.txt`, then `uvicorn main:app --host 0.0.0.0 --port $PORT` for the API and `python worker.py` for the worker.

Point the host's health check at `/ready` (answers 200 when the database can be reached, 503 when it can't). `/health` always answers and is what the customer page uses.

The host must end HTTPS and pass `X-Forwarded-Proto`. In production the API refuses a request the host received over plain http.

More than one API process can run at once: limits and the AI allowance are shared through the database. Run **one** worker.

## 6. Deploy the frontend

Build with the production addresses (these three are the only `VITE_` settings):

```bash
cd frontend
VITE_API_URL=https://<api address> \
VITE_SUPABASE_URL=https://<project>.supabase.co \
VITE_SUPABASE_PUBLISHABLE_KEY=<publishable key> \
npm run build
npm run check:bundle
```

`check:bundle` fails if a secret found its way into the files. Publish `frontend/dist/`.

On the static host:

- Serve `index.html` for `/admin`, `/privacy`, `/chat` and `/signup` (rewrite rules, not redirects). Without the last two, the customer page and the sign-up page show "Not Found" when opened directly.
- Serve `widget.html` and `widget.js` as they are.
- Do not send `X-Frame-Options: DENY` for `widget.html`: it is shown inside a frame on each business's website.

## 7. Email

1. Verify the sending domain in Resend and add its DNS records where the domain is registered.
2. In Resend, add a webhook to `https://<api address>/api/v1/webhooks/resend` and put its signing secret in `RESEND_WEBHOOK_SECRET`.
3. In Supabase, **Authentication → Emails**, review the "Invite user" and "Reset password" templates. The sign-up page sends the "Invite user" email too, so word it for both ("Welcome to CoreStore. Choose your password:" rather than "You have been invited"). Supabase's built-in sender allows only a few emails an hour across the whole project, so set up custom SMTP there (Resend offers one) before real users rely on sign-up, invitations or password resets.

## 8. After the first deploy

1. `curl https://<api address>/ready` answers `{"status":"ready"}`.
2. `curl -H "Origin: https://not-yours.example" -I https://<api address>/api/v1/public/default/widget` has no `access-control-allow-origin` header.
3. `curl -i -X POST https://<api address>/api/chat` answers `410` (the older public routes are closed in production).
4. The sign-in page shows only the account form: no **Development token** choice (it appears only on `localhost`), and the token itself is refused by the API.
5. Sign in as the owner. Send a test lead from the customer page and check the alert email arrives.
6. Invite a second address, accept it, then remove the member.
7. Run the restore drill (runbooks, section 4) and write down the result.
8. Work through `docs/acceptance-v0.7.md`, the "to do on the real deployment" column.

## 9. Not done yet

- **`frame-ancestors`.** The widget page does not yet tell browsers which websites may frame it. The API already refuses sessions from websites a business has not allowed.
- **Monitoring.** The API writes one log line per request and warnings for limits, the AI allowance and failed sends. Nothing watches those logs yet: set up the host's log alerts (runbooks, section 6).
- **Multi-factor sign-in for owners.** Recommended by the specification before a wider release. It is switched on in Supabase.


## 10. Hosting on AWS

The same three parts on AWS, for when the deployment outgrows Render or a customer requires AWS. Sections 2, 3, 4, 7 and 8 apply unchanged. This replaces sections 5 and 6. Like the rest of this document, it has not yet been run against a real account.

| Part | On AWS |
|---|---|
| API | ECS on Fargate, behind an Application Load Balancer (ALB). Image in ECR |
| Alert worker | A second ECS service from the same image, command `python worker.py`, one task |
| Frontend | A private S3 bucket behind CloudFront |
| HTTPS | ACM certificates: one for the ALB in its own region, one for CloudFront in **us-east-1** |
| Settings | Secrets Manager or SSM Parameter Store, referenced from the task definitions |
| Logs and alarms | CloudWatch |
| DNS | CNAME records at the registrar (GoDaddy). Route 53 is optional |

Email stays on Resend. Moving it to SES would need code changes (alerts, invitations and the delivery webhook).

### 10.1 Network

- One VPC with public subnets in at least two availability zones (the ALB needs two).
- For the pilot, run the tasks in the public subnets with a public IP and a security group that accepts traffic **only from the ALB's security group**. This avoids a NAT gateway, which has a noticeable fixed monthly cost. Move the tasks to private subnets (with a NAT gateway or VPC endpoints) when you need them hidden from the internet entirely.
- The backend talks to Supabase, OpenAI and Resend over HTTPS only, so the tasks need outbound internet access and nothing else.

### 10.2 The image

```bash
cd backend
docker build --platform linux/amd64 -t corestore-api .
```

`--platform linux/amd64` matters when building on an Apple-silicon Mac: Fargate runs x86 by default. (Or set the task's runtime platform to ARM64 and build for `linux/arm64`.) Push the image to an ECR repository.

### 10.3 Settings

Put each setting from section 4 in Secrets Manager or Parameter Store and list it under `secrets` in both task definitions. The task **execution** role needs permission to read them. Plain values such as `CORESTORE_ENV=production` can go under `environment`.

- `CORESTORE_TRUSTED_PROXIES=1` when the ALB is the only proxy in front of the API: it adds exactly one entry to `X-Forwarded-For`. Use `2` if you later put CloudFront in front of the API as well.
- `CORESTORE_ADMIN_TOKEN` must not appear anywhere.

### 10.4 The API service

- Task definition: the image, container port `8000` (the Dockerfile's default `PORT`), CPU 0.5 vCPU / 1 GB memory is a reasonable start, logs to CloudWatch with the `awslogs` driver.
- Target group: type IP, port 8000, health check path **`/ready`**.
- ALB listeners: 443 with the ACM certificate forwarding to the target group, and 80 redirecting to 443. The ALB sets `X-Forwarded-Proto`, which the API checks in production.
- The ALB's idle timeout (default 60 seconds) is longer than the AI request timeout (30 seconds), so it can stay as it is.
- Turn on ECS Exec for the service, so you can run `python config_check.py` inside a running task. A failed check also shows in CloudWatch as `MUST FIX` lines, and the task stops.

### 10.5 The worker service

- Same image and settings, command override `["python", "worker.py"]`, no load balancer, desired count **1**.
- During a deploy ECS normally starts the new task before stopping the old one, so two workers overlap for a moment. That is safe: jobs are claimed with leases, so an alert is not sent twice. To keep strictly one, set the service's minimum healthy percent to `0` and maximum percent to `100`.

### 10.6 The frontend

1. Build as in section 6 (the three `VITE_` settings and `npm run check:bundle`).
2. Upload `frontend/dist/` to a private S3 bucket. CloudFront reads it through Origin Access Control; do not turn on S3 website hosting.
3. CloudFront distribution: default root object `index.html`, your `app.` address as an alternate domain name, the us-east-1 certificate, viewer protocol "Redirect HTTP to HTTPS".
4. Add a CloudFront Function on **viewer request** so `/admin` and `/privacy` are served from `index.html` (a rewrite, not a redirect):

   ```js
   function handler(event) {
     var request = event.request;
     var path = request.uri.replace(/\/+$/, "");
     if (["/admin", "/privacy", "/chat", "/signup"].includes(path)) {
       request.uri = "/index.html";
     }
     return request;
   }
   ```

5. Caching: files under `assets/` have hashed names and can be cached for a long time. `index.html`, `widget.html` and `widget.js` keep the same names, so give them a short cache time or invalidate them on every deploy.
6. **Do not attach a response-headers policy that sends `X-Frame-Options`**, including AWS's managed "SecurityHeadersPolicy". The widget is shown inside a frame on each business's website and would stop working.

### 10.7 DNS and certificates

- Request both ACM certificates and add their validation CNAME records at GoDaddy.
- Then add `api` → the ALB's DNS name and `app` → the CloudFront domain (`dxxxx.cloudfront.net`), both as CNAME records.
- Supabase's site address and redirect address (section 3) use the `app.` address, as on any host.

### 10.8 Deploying changes

Nothing deploys on its own, unlike Render. Add a GitHub Actions job that runs after the CI workflow passes on `main`:

- Sign in to AWS through GitHub's OIDC provider and a role limited to this deployment. Do not store AWS access keys in GitHub.
- Backend: build the image, push it to ECR, register a new task definition revision and update both services.
- Frontend: build, run `check:bundle`, sync `dist/` to the bucket, and invalidate `/index.html`, `/widget.html` and `/widget.js`.

### 10.9 Monitoring

Set CloudWatch alarms for:

- ALB 5xx responses and unhealthy targets.
- The worker service having no running task.
- Log metric filters for the warnings listed in the runbooks (section 6): rate limits, the AI allowance and failed sends.

Optionally add AWS WAF to the ALB with a rate-based rule, as a first line of defence in front of the application's own limits.

### 10.10 Scaling

- **API:** add tasks freely (ECS service auto scaling on CPU or request count). Rate limits and the AI allowance are shared through the database, so several tasks behave as one.
- **Worker:** keep one.
- **Database:** the backend reaches Supabase through its HTTPS API, not direct Postgres connections, so more API tasks do not use up database connections. The limit to watch is the Supabase plan's capacity.
- **Cost:** the ALB, and a NAT gateway if you add one, cost money even when idle. Check current AWS prices before choosing a size.

## 11. The pilot deployment (as of 2026-12-29)

What was actually set up, so the next person can find it. No secrets here: they live in Render's environment group and nowhere else.

| Part | Where | Address |
|---|---|---|
| API | Render web service `corestore-api` (Docker, root `backend`, Oregon, health check `/ready`) | `https://api.corestoreai.com`, also `https://corestore-api-mdxs.onrender.com` (the bare `corestore-api.onrender.com` belongs to someone else) |
| Alert worker | Render background worker `corestore-worker` (same image, command `python worker.py`, 1 instance) | — |
| Website | Render static site `corestore-web` (root `frontend`, build `npm ci && npm run build && npm run check:bundle`, publish `dist`, rewrites `/admin`, `/privacy`, `/chat`, `/signup` → `/index.html`) | `https://www.corestoreai.com`, also `https://corestore-web.onrender.com` |
| Settings | Render environment group `corestore-production`, linked to the API and the worker. The static site has only the three `VITE_` settings and `NODE_VERSION=22` | |
| Database and sign-in | The development Supabase project (see section 2) | |
| Email | Resend, sending as `CoreStore <franklin@corestoreai.com>`; webhook at `/api/v1/webhooks/resend` for delivered, bounced and complained | |
| Domain | GoDaddy: `A @ 216.24.57.1`, `CNAME www corestore-web.onrender.com`, `CNAME api corestore-api-mdxs.onrender.com`. The domain was moved off a Shopify store the same day | |

Render redeploys every service on each push to `main`. Render's hop count for `X-Forwarded-For` is not documented, so `CORESTORE_TRUSTED_PROXIES=1` should be confirmed with the test in section 5 of the runbooks before the pilot.

Migrations 001 to 016 are applied; 017 (the plan chosen at sign-up) is written and must be run before the next deploy of the API (until it is, sign-ups go through without the plan and the API logs a warning). The front page's demo assistant needs `backend/maintenance/refresh_default_business.sql` run once in the SQL Editor, so it answers about the product as it is (runbooks, section 8b); the site's addresses are already among the default business's allowed websites. Still to do on this deployment: set Supabase's site URL and redirect addresses to `https://www.corestoreai.com` and `.../admin`; set up custom SMTP in Supabase; a real sign-up and a real alert email end to end; the restore drill against the real database.
