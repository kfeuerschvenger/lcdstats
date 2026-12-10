# Asset licences

This file lists every third-party and generated asset shipped in the repository and the licence each one is used under. The source code is covered by the repository's MIT licence in `LICENSE`.

```mermaid
flowchart LR
    A[Repository assets] --> B[Third-party fonts]
    A --> C[Original artwork]
    B --> D[PixelOperator.ttf: CC0 1.0]
    B --> E[lineawesome-webfont.ttf: MIT]
    C --> F[Mascot and dance frames]
    C --> G[docs/assets/brand and resources/duck.gif]
    C --> I[Screenshots and device photos]
    F --> H[MIT, as the repository]
    G --> H
    I --> H
    I --> J[Photos: CC BY-SA 4.0]
```

## Third-party fonts

| Asset | Author | Licence | Source | Notes |
|---|---|---|---|---|
| `fonts/PixelOperator.ttf` | Jayvee Enaguas (HarvettFox96) | Creative Commons Zero (CC0) 1.0 Universal | https://www.dafont.com/pixel-operator.font | Public domain dedication, no attribution or licence text required. Confirmed on the dafont distribution page, which quotes the author's licence statement. |
| `fonts/lineawesome-webfont.ttf` | Icons8 | MIT License (offered as an alternative to the Good Boy License) | https://github.com/icons8/line-awesome and https://github.com/icons8/line-awesome/blob/master/LICENSE.md | The MIT notice must ship with copies, so it is reproduced in `fonts/LineAwesome-LICENSE.txt`. |

## Original artwork

| Asset | Author | Licence | Notes |
|---|---|---|---|
| Hard-hat duck mascot (`docs/assets/brand/mascot.svg`, `docs/assets/brand/mascot.png`) | Kevin Feuerschvenger | MIT, as the repository | Generated with Google Gemini from the author's prompts and edited by hand. |
| Dance frames (`resources/duck.gif`, `docs/assets/brand/duck-x4.gif`) | Kevin Feuerschvenger | MIT, as the repository | Generated with Google Gemini from the author's prompts and edited by hand. |
| Marks and lockups (`mark-color.svg`, `mark-mono.svg`, `lockup-light.svg`, `lockup-dark.svg`) | Kevin Feuerschvenger | MIT, as the repository | Original artwork in `docs/assets/brand/`, edited by hand. |
| Banners and header strips (`banner-light.svg`, `banner-dark.svg`, `header-strip-light.svg`, `header-strip-dark.svg`) | Kevin Feuerschvenger | MIT, as the repository | Original artwork in `docs/assets/brand/`, edited by hand. |
| Social preview and favicons (`social-preview.png`, `favicon-16.png`, `favicon-32.png`, `favicon-180.png`) | Kevin Feuerschvenger | MIT, as the repository | Original artwork in `docs/assets/brand/`, edited by hand. |
| Screenshots and hero (`docs/assets/screens/`) | Kevin Feuerschvenger | MIT, as the repository | Rendered from the app with demo data by `tools/showcase`. |
| Device photos (`docs/assets/photos/device-stats.jpg`, `docs/assets/photos/device-esp32-waiting.jpg`) | Kevin Feuerschvenger | CC BY-SA 4.0, as the enclosure on Thingiverse | Photos of the author's build; IP addresses covered by the mascot. |
