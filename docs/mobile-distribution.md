# Mobile app: build and distribution (EAS)

The app is an Expo (React Native) project in `mobile/`. It talks to the API through the public HTTPS address of the VPS,
set at build time in `eas.json` (`API_BASE_URL`).

## One-time setup
1. `npm install -g eas-cli` and `eas login` with the Expo account that owns the project.
2. `cd mobile && eas init`. This creates the EAS project. Put its id in the `EAS_PROJECT_ID` environment variable
   (also set it as an EAS secret: `eas secret:create --name EAS_PROJECT_ID --value <id>`), because push tokens need it.
3. Edit `mobile/eas.json`: set `API_BASE_URL` of the `internal` profile to your domain, for example `https://mail.example.com`.
4. iOS only: an Apple Developer account. Run `eas credentials` once to let EAS create the signing certificate and the
   push key. Android push needs a Firebase project: follow `eas credentials` for FCM and add `google-services.json`.

## Build profiles
| Profile | Use | Output |
|---|---|---|
| `development` | Development client on your own device, API at `http://localhost:8000` | dev build |
| `internal` | Testers | Android APK, iOS ad hoc or TestFlight build |

## Android (internal track or APK)
```
cd mobile
eas build --platform android --profile internal     # produces an .apk link to share with testers
eas submit --platform android --profile internal    # optional: upload to the Play Console internal testing track
```
Testers open the APK link on their phone and allow installation from that source, or join the internal testing track.

## iOS (TestFlight)
```
cd mobile
eas build --platform ios --profile internal
eas submit --platform ios --profile internal        # uploads to App Store Connect, then enable TestFlight testers
```

## Notes
- Public App Store and Google Play release is outside the first version.
- Changing the API address needs a new build (it is read from `app.config.ts` at build time).
- Run the manual checklist in `docs/mobile-checklist.md` on real devices before sending a build to testers.
