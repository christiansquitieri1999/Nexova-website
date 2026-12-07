# Lighthouse baseline

Captured on 2026-12-07 against fresh production builds (`npm run build` + `npm run start`).
Lighthouse 13.7.0 used Chrome 158.0.8127.91 with all runs executed sequentially.

## Corporate site

| Page | Mode | Performance | Accessibility | Best Practices | SEO | TTFB | LCP | CLS | INP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `/` | Mobile | 100 | 100 | 96 | 100 | 6 ms | 773 ms | 0 | N/A |
| `/` | Desktop | 100 | 100 | 96 | 100 | 5 ms | 475 ms | 0 | N/A |
| `/application` | Mobile | 100 | 100 | 96 | 100 | 4 ms | 764 ms | 0 | N/A |
| `/application` | Desktop | 100 | 100 | 96 | 100 | 3 ms | 215 ms | 0 | N/A |

Screenshots:

- [Home — mobile](./website-home-mobile.png)
- [Home — desktop](./website-home-desktop.png)
- [Application — mobile](./website-application-mobile.png)
- [Application — desktop](./website-application-desktop.png)

## Backoffice

The four audited backoffice views were captured in authenticated **desktop** sessions.
The final reported URLs are the real application pages, not `/login`.

Navigation results provide the four category scores and load-time web vitals:

| Page | Mode | Performance | Accessibility | Best Practices | SEO | TTFB | LCP | CLS | INP |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `/` | Desktop | 100 | 96 | 100 | 100 | 4 ms | 397 ms | 0.001 | 33 ms |
| `/candidates` | Desktop | 100 | 96 | 100 | 100 | 3 ms | 380 ms | 0.001 | 30 ms |
| `/suppliers` | Desktop | 100 | 96 | 100 | 100 | 2 ms | 362 ms | 0.001 | 33 ms |
| `/inventory/products` | Desktop | 100 | 96 | 100 | 100 | 3 ms | 331 ms | 0.001 | 24 ms |

Screenshots:

- [Dashboard — desktop](./backoffice-dashboard-desktop.png)
- [Candidates — desktop](./backoffice-candidates-desktop.png)
- [Suppliers — desktop](./backoffice-suppliers-desktop.png)
- [Inventory — desktop](./backoffice-inventory-desktop.png)

INP was measured in separate Lighthouse timespan sessions with real Puppeteer input:
search text and status buttons on the dashboard/candidate views, and select controls
on Suppliers and Inventory. The interaction timespans also exposed layout-shift signals:

| Page | Timespan CLS |
| --- | ---: |
| `/` | 0.335 |
| `/candidates` | 0.335 |
| `/suppliers` | 0.246 |
| `/inventory/products` | 0.020 |

## Measurement notes

- Corporate production server: `http://localhost:4000`
- Backoffice production server: `http://localhost:3000`
- TTFB, LCP, and navigation CLS are Lighthouse navigation lab values.
- Backoffice INP values come from Lighthouse timespan runs that perform real interactions;
  they are not navigation-time estimates.
- INP is N/A for the corporate-site navigation runs because no user interaction was
  simulated in that phase.
- The local TTFB values describe this localhost measurement environment and should not
  be treated as production network latency.
