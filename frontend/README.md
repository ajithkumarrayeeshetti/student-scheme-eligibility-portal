# AI Student Scheme Portal — Frontend

React + Vite + Tailwind CSS frontend for the AI-Based Student Government Scheme Eligibility and Recommendation Portal.

## Setup

```bash
npm install
cp .env.example .env   # set VITE_API_BASE_URL to your backend URL
npm run dev             # local dev server, http://localhost:5173
npm run build            # production build -> dist/
```

## Design system — what's shadcn and what isn't

This project follows **shadcn/ui's conventions** (the `cn()` clsx+tailwind-merge utility, CSS-variable-based theming in `tailwind.config.js` / `src/index.css`, and the Card/Button/Badge/Input component API shapes with a `variant` prop) but the components under `src/components/ui/` are **hand-built with plain Tailwind**, not generated via the shadcn CLI or built on Radix primitives. This was a deliberate simplification — the actual shadcn CLI requires registry/scaffolding infrastructure that wasn't practical here.

What this means in practice:
- **Drop-in upgrade path**: because the props and class structure already match shadcn's conventions, swapping in real shadcn-generated components later (for Radix's accessibility behaviors — focus trapping, portal management, keyboard nav) is a mechanical replacement, not a rewrite.
- **What you get today**: consistent visual language across every page, `variant`-driven styling (`<Button variant="destructive">`, `<Badge variant="success">`), and a working Dialog/Tabs/Select — but without Radix's built-in focus-trap/ARIA behaviors baked in from day one.
- **Icons**: `react-icons` (Feather icon set, `react-icons/fi`), per the original tech stack — not `lucide-react`.
- **Charts**: `react-chartjs-2` wrapping `chart.js`, per the tech stack.

## Known gaps — backend endpoints that don't exist yet

One feature in this frontend still works against a data source that isn't backed by a real API:

1. **Saved Schemes** (`src/hooks/useSavedSchemes.js`) — the architecture defines a `SavedSchemes` collection, but no backend endpoint was built for it. Saving is implemented client-side via `localStorage`. It works correctly for a single browser but won't sync across devices. Swapping in a real API later only requires changing this one hook.

**Notifications** (`src/components/NotificationsPanel.jsx`) previously fell into this category too, but now calls the real Notification Center API (`GET/POST /api/notifications/*`) — new-scheme, scheme-update, and deadline-reminder notifications are generated server-side and shown here with an unread-count badge on the bell icon.

Everything else (auth, profile, scheme CRUD via the admin console, semantic search, personalized ranking, chatbot, notifications, report export) calls real, tested backend endpoints.

> **Admin panel note**: this codebase is student-only. The admin console (scheme management,
> student management, analytics, scraper logs, verification queue) has been split into its own
> completely separate project — `scheme-portal-admin/` — with its own repo, build, and Vercel
> deployment. It shares nothing with this codebase except calling the same backend API. See that
> project's README for setup/deployment.

## Auth & token handling

- Access token: kept in memory only (`src/api/tokenStore.js`), never written to `localStorage` — reduces XSS exposure.
- Refresh token: persisted to `localStorage` so a page reload doesn't force re-login. (Trade-off noted in code: an httpOnly cookie would be preferable but requires backend cookie/CORS configuration not currently in place.)
- `src/api/axiosInstance.js` attaches the access token to every request and, on a single 401, silently refreshes and retries the original request once before forcing logout — concurrent 401s are coalesced into one refresh call.

## Folder structure

```
src/
├── api/            # one module per backend resource + axios instance/token store
├── components/
│   ├── ui/         # shadcn-convention primitives (Button, Card, Input, Badge, Dialog, Tabs, Table...)
│   └── ...          # SchemeCard, ChatbotWidget, NotificationsPanel, etc.
├── context/         # AuthContext, ToastContext
├── hooks/           # useDebounce, useSavedSchemes
├── lib/utils.js     # cn(), currency/date formatting
├── pages/
│   └── student/     # Dashboard, ProfileForm, SchemeDetail, SavedSchemes
└── App.jsx           # route tree + ProtectedRoute guard (student-only)
```
