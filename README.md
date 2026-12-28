# AI Tech Hindi — cloud-only YouTube automation starter

This starter creates **one video per day**, alternating Shorts and long-form:
- Even calendar day: Short (target 45–59 seconds)
- Odd calendar day: long-form (target 4–6 minutes)
- Upload is scheduled for 18:30 India time.
- Narration: Piper Hindi `hi_IN-pratham-medium`
- Script: Gemini API
- News discovery: Google News RSS
- Optional visuals: Pexels API; without a Pexels key, FFmpeg creates a simple dark background.
- Rendering: FFmpeg
- Upload: YouTube Data API

## Important zero-cost caveats

1. Use a **public GitHub repository** if you need standard GitHub-hosted runner minutes to be free. GitHub documents free standard runners for public repositories. Do not put keys or tokens in source files; add them as GitHub Actions secrets.
2. Gemini API free-tier availability, model access and rate limits can change. Check the AI Studio usage dashboard. Do not enable billing if your hard limit is $0.
3. Pexels API is optional. It has its own API limits and terms. Without it, the project still renders a video, but with a plain generated background.
4. This is a starter, not a guaranteed hands-off publishing business. Review the first videos, voice pronunciation, captions, claims and licenses. Avoid repetitive mass-produced videos.
5. The script uses a Hindi Piper voice. Hinglish words and English product names may be pronounced imperfectly.
6. A daily long-form render can exceed free runner time on some days. Public-repository standard runner usage is free under GitHub's current policy, but runner limits and policies can change.
7. The generated content must be original and useful. YouTube monetization is not guaranteed.

## A. Create the repository (browser only)

1. Open https://github.com/new
2. Create a repository named `ai-tech-hindi-automation`.
3. Set it to **Public** (needed for free standard hosted runner usage).
4. Upload all files from this ZIP, preserving `.github/workflows/daily.yml`.
5. Open the repository's **Settings → Secrets and variables → Actions**.

## B. Create a Gemini API key

1. Open https://aistudio.google.com/app/apikey
2. Create an API key.
3. Add it as repository secret `GEMINI_API_KEY`.
4. Optional repository variable: `GEMINI_MODEL` = `gemini-3.8-flash`.
5. Check free-tier limits before running. Do not add a billing account if you require a strict ₹0 setup.

## C. Optional Pexels footage

1. Create a free developer account at https://www.pexels.com/api/
2. Copy the API key.
3. Add repository secret `PEXELS_API_KEY`.
4. Skip this entirely if you want to avoid the extra account. The renderer will use a plain generated background instead.

## D. Configure YouTube upload OAuth

This is the most involved one-time setup and must be done in a browser:

1. Open https://console.cloud.google.com/
2. Create a Google Cloud project and enable **YouTube Data API v3**.
3. Configure the OAuth consent screen. Add your Google account as a test user while testing.
4. Create an OAuth client ID. For a browser-based OAuth Playground flow, create a **Web application** client and add this authorized redirect URI:
   `https://developers.google.com/oauthplayground`
5. Open https://developers.google.com/oauthplayground
6. Click the settings gear, enable **Use your own OAuth credentials**, and enter the OAuth client ID and secret.
7. In Step 1, enter this scope:
   `https://www.googleapis.com/auth/youtube.upload`
8. Authorize with the Google account that owns the channel.
9. Exchange the authorization code in Step 2. Copy the refresh token.
10. Add these three repository secrets:
    - `YOUTUBE_CLIENT_ID`
    - `YOUTUBE_CLIENT_SECRET`
    - `YOUTUBE_REFRESH_TOKEN`

**OAuth warning:** Google says refresh tokens for an External OAuth app in Testing expire after 7 days for scopes like YouTube upload. For ongoing automation, configure the consent screen for Production and check whether verification is required for your app/scopes. Do not assume a Testing refresh token will work indefinitely.

## E. Run a manual test

1. In GitHub, open **Actions → Daily AI Tech YouTube**.
2. Choose **Run workflow**.
3. The workflow creates a video and schedules it as private for 18:30 India time.
4. Check the workflow logs and YouTube Studio.
5. Check the title, Hindi pronunciation, captions, facts, sources and video quality before enabling the daily schedule.

## F. Change format or timing

Edit `main.py`:
- `kind = "short" if today.day % 2 == 0 else "long"` controls alternation.
- `next_publish_time()` controls publishing time.
- The workflow cron is `0 10 * * *` (15:30 India time).

## G. Secrets safety

Never commit API keys, OAuth client secrets, refresh tokens, or private credentials to the repository. Use GitHub Actions repository secrets. If a key is exposed, revoke and rotate it immediately.

## Limitations to fix before scaling

- News discovery currently uses Google News RSS; Gemini is instructed to use source links and avoid unsupported claims, but this is not a full fact-checking system.
- One stock clip is used for a whole video if Pexels is configured. For better retention, upgrade the renderer to fetch multiple relevant clips per scene.
- Captions are split approximately by text length, not word-level alignment.
- The first run should be reviewed manually. Automatic publishing can spread errors if left unchecked.
