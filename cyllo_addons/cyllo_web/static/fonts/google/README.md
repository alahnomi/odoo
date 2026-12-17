# Self-hosted Google Fonts

Subsetted `woff2` files of three families used by the login page, the database
manager and the onboarding screen, served locally instead of from
`fonts.googleapis.com` / `fonts.gstatic.com`. They are declared in
[`../webfonts.css`](../webfonts.css).

| Family | Files | Licence |
| :--- | :--- | :--- |
| Inter (variable, wght 100–900) | `inter-*.woff2` | SIL Open Font License 1.1, © The Inter Project Authors |
| Plus Jakarta Sans (variable, wght 200–800) | `plus-jakarta-sans-*.woff2` | SIL Open Font License 1.1, © The Plus Jakarta Sans Project Authors |
| Fira Sans (300, 400, 600) | `fira-sans-*.woff2` | SIL Open Font License 1.1, © The Mozilla Foundation and Telefonica S.A. |

The licence permits redistribution with the software; the full text is at
<https://openfontlicense.org>.

Source: the files the Google Fonts CSS API serves for these families (one file
per `unicode-range` subset). Only the `latin`, `latin-ext`, `vietnamese` and
`cyrillic` subsets are kept (plus `cyrillic-ext` for Inter and Plus Jakarta Sans,
and `greek` for Inter); text outside them falls back to the next family of the
`font-family` stack. To add a subset, copy the matching `@font-face` block from
the Google Fonts CSS for the family, download its file here and reference it
from `webfonts.css`.
