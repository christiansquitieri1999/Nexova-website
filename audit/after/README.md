# Lighthouse after-fix screenshots

Captured on 2026-12-07 against production builds (`npm run build` + `npm run start`).
Lighthouse 13.7.0. All runs executed via Node API (`lighthouse.navigation()`) with Puppeteer-managed Chrome.

**Backoffice authentication:** Real token obtained via `POST /auth/login` (admin@nexova.com) and injected via `page.evaluateOnNewDocument()` -- `localStorage.setItem("nexova_access_token", token)` before each navigation.

**Screenshot dimensions:** 1600x1000 viewport for all screenshots (matching before-fix screenshots).

## After-fix scores

### Corporate site (production build)

| Page | Mode | Perf. | Access. | Best Pr. | SEO | LCP | FCP | TBT | CLS | SI |
|---|---|---|---|---|---|---|---|---|---|---|
| Home | Desktop | 100 | 100 | 96 | 100 | 169 ms | 169 ms | 0 ms | 0.000 | 180 ms |
| Home | Mobile | 100 | 100 | 96 | 100 | 106 ms | 106 ms | 0 ms | 0.000 | 108 ms |
| Application | Desktop | 100 | 100 | 96 | 100 | 118 ms | 118 ms | 0 ms | 0.000 | 119 ms |
| Application | Mobile | 100 | 100 | 96 | 100 | 154 ms | 154 ms | 0 ms | 0.000 | 154 ms |

### Backoffice (authenticated session, production build)

| Page | Perf. | Access. | Best Pr. | SEO | LCP | FCP | TBT | CLS | SI |
|---|---|---|---|---|---|---|---|---|---|
| Dashboard | 97 | 96 | 100 | 100 | 1234 ms | 134 ms | 29 ms | 0.001 | 1153 ms |
| Candidates | 97 | 96 | 100 | 100 | 1152 ms | 93 ms | 0 ms | 0.001 | 1067 ms |
| Suppliers | 100 | 96 | 96 | 100 | 214 ms | 74 ms | 8 ms | 0.001 | 223 ms |
| Inventory | 100 | 96 | 100 | 100 | 210 ms | 147 ms | 0 ms | 0.001 | 265 ms |

| Page | Mode | Screenshot |
|---|---|---|
| Corporate home | Desktop | `website-home-desktop.png` |
| Corporate home | Mobile | `website-home-mobile.png` |
| Corporate application | Desktop | `website-application-desktop.png` |
| Corporate application | Mobile | `website-application-mobile.png` |
| Backoffice dashboard | Desktop | `backoffice-dashboard-desktop.png` |
| Backoffice candidates | Desktop | `backoffice-candidates-desktop.png` |
| Backoffice suppliers | Desktop | `backoffice-suppliers-desktop.png` |
| Backoffice inventory | Desktop | `backoffice-inventory-desktop.png` |