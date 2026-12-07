# Lighthouse after-fix screenshots

Captured on 2026-12-07 against the running local production builds. The eight
navigation audits were run sequentially with Lighthouse 13.7.0 and Chrome 158.
The requested URL, form factor, screen emulation, throttling, timeout and
storage-reset settings match the retained baseline reports. The backoffice
audits used an authenticated session and their final displayed URLs were
checked against the requested pages.

The report screenshots use the same 1600 × 1000 dimensions as `../before/`.
These are individual local runs; timing differences can include run-to-run
variance. Navigation audits do not measure interaction INP or interaction CLS.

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
| Corporate home | Desktop | 100 | 100 | 96 | 100 | 36 ms | 449 ms | 0 |
| Corporate home | Mobile | 100 | 100 | 96 | 100 | 5 ms | 765 ms | 0 |
| Corporate application | Desktop | 100 | 100 | 96 | 100 | 5 ms | 215 ms | 0 |
| Corporate application | Mobile | 100 | 100 | 96 | 100 | 19 ms | 793 ms | 0 |
| Backoffice dashboard | Desktop | 100 | 96 | 100 | 100 | 5 ms | 452 ms | 0.001 |
| Backoffice candidates | Desktop | 100 | 96 | 100 | 100 | 5 ms | 446 ms | 0.001 |
| Backoffice suppliers | Desktop | 100 | 96 | 100 | 100 | 4 ms | 450 ms | 0.001 |
| Backoffice inventory | Desktop | 100 | 96 | 100 | 100 | 3 ms | 395 ms | 0.001 |