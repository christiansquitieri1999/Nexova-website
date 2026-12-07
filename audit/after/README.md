# Lighthouse after-fix screenshots

Captured on 2026-12-07 against fresh production builds (`npm run build` + `npm run start`)
after applying all corrections.

Same pages and viewport modes as the baseline in `../before/`.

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

*Note: Backoffice pages redirect to `/login?redirect=...` without an auth session.*