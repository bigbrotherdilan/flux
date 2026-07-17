# FluxDown PWA — Deployment Guide for iFreeDomains

## Architecture

```
┌─────────────────────────────────────────────────┐
│  iFreeDomains cPanel Hosting                    │
│                                                  │
│  ┌──────────────┐    ┌──────────────────────┐   │
│  │  Static Files │    │  Python App (Flask)  │   │
│  │  (frontend/)  │    │  - /api/fetch        │   │
│  │  - index.html │    │  - /api/download     │   │
│  │  - css/       │    │  - /api/status/:id   │   │
│  │  - js/        │    │  - /api/file/:id     │   │
│  │  - icons/     │    │  - /api/plans        │   │
│  └──────────────┘    └──────────────────────┘   │
└─────────────────────────────────────────────────┘
```

## Step 1: Register Domain & Hosting

1. Go to https://ifreedomains.com
2. Sign up for a free account
3. Register your free domain (e.g., `fluxdown.ifreedomain.com` or your own)
4. Activate the **Cloud Hosting** (25GB free plan)

## Step 2: Set Up Python App in cPanel

1. Log into your cPanel dashboard
2. Find **Setup Python App** (under Software section)
3. Click **Create Application**:
   - **Python version**: 3.9 or higher
   - **Application root**: `/home/username/fluxdown`
   - **Application URL**: your domain
   - **Application startup file**: `passenger_wsgi.py`
   - **Application entry point**: `application`
4. Click **Create**

## Step 3: Clone from GitHub on the Server

Since the code is on GitHub, deployment is simple — just clone and pull updates.

### In cPanel Terminal or SSH:
```bash
cd ~
git clone https://github.com/YOUR_USER/YOUR_REPO.git fluxdown
cd fluxdown/web
```

This gives you:
```
~/fluxdown/web/
├── backend/
│   ├── app.py
│   ├── requirements.txt
│   └── passenger_wsgi.py
├── frontend/
│   ├── index.html
│   ├── manifest.json
│   ├── sw.js
│   ├── css/
│   ├── js/
│   └── icons/
├── downloads/
└── .htaccess
```

### To update the server after pushing changes:
```bash
ssh user@yourserver
cd ~/fluxdown
git pull
# Restart the Python app in cPanel (or use touch)
touch web/backend/passenger_wsgi.py
```

### Use a deploy key for automation (optional):
1. On the server: `ssh-keygen -t ed25519 -f ~/.ssh/fluxdown_deploy`
2. Add the public key to your GitHub repo: Settings → Deploy Keys → Add
3. Change the remote to use SSH: `git remote set-url origin git@github.com:USER/REPO.git`
4. Now you can `git pull` without a password

## Step 4: Install Python Dependencies

In cPanel **Setup Python App**, after creating the app:
1. Click **Run Pip Install**
2. Or SSH in and run:
```bash
cd ~/fluxdown
pip install -r backend/requirements.txt
```

This installs: Flask, Flask-CORS, yt-dlp, gunicorn, Pillow, requests

## Step 5: Configure Web Server

In cPanel **Apache Handlers** or **Additional Directives**:
- Ensure the document root points to the fluxdown directory
- The `.htaccess` file handles routing automatically

## Step 6: Start the App

In cPanel **Setup Python App**:
1. Find your app in the list
2. Click **Start** or **Restart** if already running
3. The app will be available at your domain

## Step 7: Test It

Visit `https://yourdomain.com` — you should see FluxDown.

Test the API:
```bash
curl -X POST https://yourdomain.com/api/fetch \
  -H "Content-Type: application/json" \
  -d '{"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}'
```

---

## Adding Monetization

### Ads (Google AdSense)
1. Create an AdSense account
2. Replace `ca-pub-XXXXX` in `frontend/index.html` with your publisher ID
3. Replace `data-ad-slot="XXXXXXXXX"` with your ad slot IDs
4. The layout has 3 ad slots: top leaderboard, sidebar, bottom leaderboard

### Payment Plans (Stripe)
1. Create a Stripe account at https://stripe.com
2. Add Stripe credentials to `backend/app.py`:
```python
import stripe
stripe.api_key = "sk_live_YOUR_SECRET_KEY"
```
3. Implement the `api_create_checkout` function to create real Stripe Checkout Sessions
4. Update the prices in the plans array as needed

### Rate Limiting (Free Tier)
By default, the free tier allows 5 downloads/day. To implement this:
1. Add a database (SQLite or MySQL via cPanel)
2. Track downloads per IP address
3. Check limits in the `/api/download` endpoint before queuing

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| 500 Internal Server Error | Check Python App logs in cPanel |
| yt-dlp not found | `pip install yt-dlp` in the Python app |
| ffmpeg not found | Install via cPanel or contact support |
| Downloads slow | Shared hosting has CPU limits; upgrade to VPS for production |
| PWA not installing | Ensure HTTPS is active (Free SSL included) |

## Important Notes

- **Shared hosting limits**: yt-dlp downloads are CPU-intensive. For many users, consider upgrading to a VPS.
- **Temporary files**: Downloads are stored in `~/fluxdown/downloads/` and should be cleaned up periodically.
- **Cookie handling**: Server-side downloads may hit YouTube bot detection. Consider adding a cookie upload feature.
- **Backup**: Regularly backup your app files and database via cPanel.

---

## Production Readiness Checklist

- [ ] Replace `ca-pub-XXXXX` with real AdSense ID
- [ ] Set up Stripe with real API keys
- [ ] Add rate limiting database
- [ ] Configure HTTPS (Free SSL auto-enabled)
- [ ] Set up periodic download cleanup (cron job)
- [ ] Test on mobile devices
- [ ] Verify PWA install prompt works
- [ ] Add Google Analytics or similar
