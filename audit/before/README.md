# Lighthouse baseline screenshots

Captured on 2026-12-07 against fresh production builds (`npm run build` + `npm run start`).
Lighthouse 13.7.0 used Chrome 158.0.8127.91 with all runs executed sequentially.

Same pages and viewport modes as the after-fix run in `../after/`.

## Baseline scores

### Corporate site (unauthenticated, production build)

| Page | Mode | Perf. | Access. | Best Pr. | SEO | LCP | CLS |
|---|---|---|---|---|---|---|---|
| Home | Desktop | 100 | 100 | 96 | 100 | 475 ms | 0 |
| Home | Mobile | 100 | 100 | 96 | 100 | 773 ms | 0 |
| Application | Desktop | 100 | 100 | 96 | 100 | 215 ms | 0 |
| Application | Mobile | 100 | 100 | 96 | 100 | 763 ms | 0 |

### Backoffice (unauthenticated — login page, production build)

| Page | Perf. | Access. | Best Pr. | SEO | LCP | CLS |
|---|---|---|---|---|---|---|
| Dashboard | 100 | 100 | 100 | 100 | 397 ms | 0.000 |
| Candidates | 100 | 100 | 100 | 100 | 380 ms | 0.000 |
| Suppliers | 100 | 100 | 100 | 100 | 362 ms | 0.000 |
| Inventory | 100 | 100 | 100 | 100 | 331 ms | 0.000 |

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
