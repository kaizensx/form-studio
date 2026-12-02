# After the merge: what to do by hand

Each step names the exact file. They are all in `brand/upload/` unless said otherwise. Nothing here is applied
automatically.

## GitHub

1. **Repository social preview.** github.com/kaizensx/form-studio › **Settings** › **General** › *Social preview* ›
   **Edit** › *Upload an image…* › `brand/upload/github-social-preview-1280x640.png` (1280 × 640, under 1 MB).
2. **Profile avatar.** github.com › your picture › **Settings** › **Public profile** › *Profile picture* › **Edit** ›
   *Upload a photo…* › `brand/upload/avatar-500.png` (500 × 500). GitHub shows it in a circle; the mark sits inside it.
3. **`docs/github-profile.md`** still says the social preview is `site/assets/og.png`. After step 1 the preview is the
   file above; update that line when the docs are next touched.

## Discord

The server setup does steps 4 to 8 by itself since the redesign (2026-12-02): **Actions › Discord › Run workflow › task `setup`, refresh_art on** uploads the icon (the animated one when the server has boosts), the banner (boost level 2), both emoji and the bot's avatar and banner from `brand/upload/`. By hand, if you prefer:

4. **Server icon.** Server name › **Server Settings** › **Overview** › *Server icon* › **Upload Image** ›
   `brand/upload/discord-server-icon-512.png`. Discord crops it to a circle; the mark sits inside it.
5. **Animated server icon** (needs Server Boost level 1; skip it otherwise). The same place, with
   `brand/upload/discord-server-icon-animated-512.gif`: the reveal (0.86 s), then the finished mark held three seconds,
   looping. Without boosts, keep the still icon from step 4.
6. **Server banner** (needs Server Boost level 2). **Server Settings** › **Overview** › *Server Banner Background* ›
   `brand/upload/discord-banner-960x540.png`.
7. **Emoji.** **Server Settings** › **Emoji** › **Upload Emoji** › `brand/upload/discord-emoji-formstudio-128.png`,
   named `formstudio`. `discord-emoji-formstudio-light-128.png` (ink plate) is there if you want a second one for
   light themes, e.g. `formstudio_light`.
8. **The bot's avatar.** discord.com/developers/applications › the Form Studio app › **Bot** › *Icon* ›
   `brand/upload/discord-server-icon-512.png` (`scripts/discord/setup_server.py` sets the avatar only when the bot has
   none, so it will not replace the old one by itself). The same file goes under **General Information** › *App Icon*.
9. **The Discord art.** The guide covers, server banner and bot profile banner (`scripts/discord/art/guides/*.png`,
   `banner.png`, `profile-banner.png`) already carry the new lockup: they were redrawn on this branch without a window
   (`FORM_HEADLESS_CHROME=<headless Chromium> .venv/bin/python scripts/discord/art/render.py`). The drawings of the app
   inside them come from the README's drawings, which show the Matriz since they were redrawn. Upload the bot's
   profile banner (**Bot** › *Banner*) from `scripts/discord/art/profile-banner.png`.
   **`scripts/discord/art/welcome.gif`** (the #welcome animation) carries the Matriz too: it was recorded without a
   window by `art/frames_headless.mjs`. Post it again in #welcome where the old one is pinned.
10. Messages the webhooks post use `form/app/assets/icon-64.png` from `main` as their avatar
    (`scripts/discord/server.py`). That changes by itself when this branch reaches `main`; nothing to do.

## The Mac

11. **The Dock icon.** After the next `scripts/deploy_mac.sh`, if the Dock or Finder still shows the old icon,
    macOS is showing its cache: quit Form Studio and run `killall Dock` (Finder: `killall Finder`). Nothing else
    needs clearing.

## The website and the README

12. **Docs pictures with no working script.** `docs/images/release.webp`, `print-sim.webp`, `print-sim-play.webp` and the four map pictures
    (`app-fit`, `app-measure`, `app-overhang`, `app-thickness`) still show the old mark; `brand/AUDIT.md` says why
    each could not be retaken here. The 41 unreferenced pictures from the "FORM" days in `docs/screenshots/` and the
    12 unreferenced ones in `docs/images/` were deleted for 1.2.0 (they stay in the history).
13. The site and README branches take their files from `brand/ROLLOUT.md` (favicons, touch and manifest icons,
    `og.png`, the header lockups, the banner, and the inline mark in the site's app replicas). Merge those after
    this branch so no page shows the old mark beside the new one.
