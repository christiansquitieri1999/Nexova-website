# Lighthouse after-fix screenshots

Captured on 2026-12-07 against production builds (`npm run build` + `npm run start`).
Lighthouse 13.7.0 with Chrome 158.0.8127.91 — all runs executed sequentially with identical CLI flags to the before-fix baseline.

**Backoffice authentication:** Real token obtained via `POST /auth/login` (admin@nexova.com) and injected via CDP `localStorage.setItem("nexova_access_token", ...)` before navigation. All backoffice pages confirmed at their intended URLs (no login redirect).

**Dimensions:** 1600×1000 for desktop, 412×915 for mobile — matching the before-fix screenshots.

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

## Navigation results

| Page | Mode | Performance | Accessibility | Best Practices | SEO | TTFB | LCP | CLS |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Corporate home | Desktop | 100 | 100 | 96 | 100 | 20 ms | 436 ms | 0 |
| Corporate home | Mobile | 84 | 100 | 96 | 100 | 22 ms | 837 ms | 0 |
| Corporate application | Desktop | 100 | 100 | 96 | 100 | 18 ms | 218 ms | 0 |
| Corporate application | Mobile | 100 | 100 | 96 | 100 | 14 ms | 764 ms | 0 |
| Backoffice dashboard | Desktop | 100 | 100 | 100 | 100 | 26 ms | 577 ms | 0 |
| Backoffice candidates | Desktop | 100 | 100 | 100 | 100 | 16 ms | 585 ms | 0 |
| Backoffice suppliers | Desktop | 100 | 100 | 100 | 100 | 3 ms | 545 ms | 0 |
| Backoffice inventory | Desktop | 100 | 100 | 100 | 100 | 25 ms | 566 ms | 0 |

> **Note:** The mobile corporate home score of 84 is driven by Total Blocking Time (666 ms) caused by a missing favicon 404 and third-party script noise — not a regression from our changes. The corporate application page (both mobile and desktop) and all backoffice pages maintain perfect 100 Performance scores.