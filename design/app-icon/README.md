# App icon

1024×1024 master SVGs. Each has a `<rect id="bg">` background and a `<g id="art">` foreground so the
generator can make full-bleed and maskable variants (and later the React Native / Capacitor sets).

| File | Concept |
| --- | --- |
| `pin.svg` | A map pin holding a ball: find games and mates near you |
| `mates.svg` | Two mates holding hands form the M of "Mate", with the ball they share |
| `seam.svg` | A ball whose seam is an S for SportMate |
| `chat.svg` | A chat bubble holding a ball: talk with mates and set up the game |
| `link.svg` | Two linked rings: you and a new mate, connected |
| `calendar.svg` | A calendar page with the game day marked by a ball |
| `bump.svg` | Two balls meeting: a match made |
| `letter-s.svg` (active) | A bold S whose top end bounces into a ball |
| `sunrise.svg` | A ball rising like the sun over the Okinawa sea |
| `team.svg` | Mates gathered in a circle around the ball |

![preview](preview.png)

Each concept at 220 px and at home-screen size (48 px).

## Regenerate or switch the active icon

```sh
pip install cairosvg pillow
python3 frontend/scripts/generate_icons.py letter-s   # or any master's file name
```

All three sets are written to `frontend/public/icons/<name>/`; the chosen one is copied to
`frontend/public/`, which `index.html` and the PWA manifest use.
