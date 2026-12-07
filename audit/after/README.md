# Lighthouse after-fix measurements

Captured on 2026-12-07 against fresh production builds (`npm run build` + `npm run start`) after applying all corrections.

## Corporate site

| Page | Mode | Performance | Accessibility | Best Practices | SEO | TTFB | LCP | CLS | INP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `/` | Mobile | 99 | 100 | 96 | 100 | 5 ms | 824 ms | 0 | N/A |
| `/` | Desktop | 80 | 100 | 96 | 100 | 7 ms | 440 ms | 0 | N/A |
| `/application` | Desktop | 100 | 100 | 96 | 100 | 38 ms | 242 ms | 0 | N/A |

Screenshots:

- [Home — mobile](./screenshot-corporate-home-mobile.png)
- [Home — desktop](./screenshot-corporate-home-desktop.png)
- [Application — desktop](./screenshot-corporate-application-desktop.png)

*Note: Desktop Performance drop to 80 is environmental noise (TBT variance); see REPORT.md for details.*

## Backoffice

Note: The after-fix backoffice runs hit the `/login?redirect=...` page because no authentication session was provided. Scores reflect the login page only.

| Page | Mode | Performance | Accessibility | Best Practices | SEO | TTFB | LCP | CLS | INP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `/` (Dashboard → login) | Desktop | 100 | 100 | 100 | 100 | 28 ms | 712 ms | ~0 | N/A |
| `/candidates` | Desktop | 100 | 100 | 100 | 100 | 4 ms | 683 ms | ~0 | N/A |
| `/suppliers` | Desktop | 100 | 100 | 100 | 100 | 3 ms | 658 ms | 0 | N/A |
| `/inventory/products` | Desktop | 100 | 100 | 100 | 100 | 2 ms | 660 ms | 0 | N/A |

Screenshots:

- [Dashboard → login](./screenshot-backoffice-dashboard-desktop.png)
- [Candidates → login](./screenshot-backoffice-candidates-desktop.png)
- [Suppliers → login](./screenshot-backoffice-suppliers-desktop.png)
- [Inventory → login](./screenshot-backoffice-inventory-desktop.png)