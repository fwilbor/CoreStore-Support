# CoreStore Support — frontend

React 19 and Vite. One build serves every page of the site plus the website widget.

## Pages

| Address | Component | What it is |
|---|---|---|
| `/` | `components/LandingPage.jsx` | What CoreStore is, pricing, questions. Wording and prices: `content/landing.js` |
| `/signup` | `components/SignUpPage.jsx` | A business owner creates their business |
| `/chat`, `/chat?business=<slug>` | `App.jsx` | The customer assistant as a full page (older `/?business=<slug>` links still work) |
| `/admin` | `components/AdminDashboard.jsx` | The Business Operations Center |
| `/privacy` | `components/PrivacyNotice.jsx` | The privacy notice for customers |
| `/widget.html?business=<slug>` | `widget/WidgetApp.jsx` | The assistant inside a frame on a business's own website, loaded by `public/widget.js` |

Routing is in `main.jsx`, by path. The host must serve `index.html` for `/admin`, `/privacy`, `/chat` and `/signup` (rewrites, not redirects).

## Commands

```bash
npm ci
npm run dev -- --port 5173 --strictPort   # local, against the backend on port 8000
npm run lint
npm run build                             # to dist/
npm run check:bundle                      # fails if a secret reached dist/
```

## Settings

Only these are read, and all of them are copied into the public bundle, so none may be a secret:

| Setting | Value |
|---|---|
| `VITE_API_URL` | The API's address. Default `http://127.0.0.1:8000` |
| `VITE_SUPABASE_URL` | The Supabase project URL, for dashboard sign-in |
| `VITE_SUPABASE_PUBLISHABLE_KEY` | The Supabase **publishable** key (never the secret key) |

Without the two Supabase settings, account sign-in and the "Create your account" link are hidden and only the development token works.

A fourth, optional setting, `VITE_DEV_TOKEN_SIGNIN=on`, offers the **Development token** sign-in on hosts other than `localhost` and `127.0.0.1`, where it is otherwise hidden. Leave it unset for the public site.

## Style

Brand colours and the light and dark themes are CSS variables in `src/index.css`. `App.css` styles the customer page and dashboard, `Landing.css` the public pages (every class starts with `lp-`), `widget/widget.css` the widget.
