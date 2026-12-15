# App icon

1024×1024 master SVGs. Each has a `<rect id="bg">` background and a `<g id="art">` foreground so the
generator can make full-bleed and maskable variants (and later the React Native / Capacitor sets).

| File | Concept |
| --- | --- |
| `pin.svg` (active) | A map pin holding a ball: find games and mates near you |
| `mates.svg` | Two mates holding hands form the M of "Mate", with the ball they share |
| `seam.svg` | A ball whose seam is an S for SportMate |

![preview](preview.png)

Rounded / maskable (circle crop) / iOS full-bleed / favicon 32 and 16 px.

## Regenerate or switch the active icon

```sh
pip install cairosvg pillow
python3 frontend/scripts/generate_icons.py pin   # or mates / seam
```

All three sets are written to `frontend/public/icons/<name>/`; the chosen one is copied to
`frontend/public/`, which `index.html` and the PWA manifest use.
