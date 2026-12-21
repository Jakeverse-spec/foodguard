# FoodGuard

Allergy safety, daily sugar & portion tracking, offline Medical Chef Card, and AI athletic nutrition coaching.

## Features
- **Food & Menu Scanner:** Check meals by text, webcam, or photo upload using Gemini 2.5 Flash, with allergen flagging, Safe Performance Portions, and Safe Swaps.
- **Free Grocery Barcode Scanner:** Official label allergen & sugar lookup via Open Food Facts (0 AI quota).
- **Medical Chef Card:** High-contrast emergency allergy card with offline PWA caching, one-tap lock-screen PNG export, fullscreen view, and live language translation.
- **AI Athletic Coach:** Sport-specific training & nutrition plans synced directly to food scan evaluations.
- **Sugar Trends & Export:** Daily sugar intake chart, log history, and one-click CSV export.

## Local Setup
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Add your GOOGLE_API_KEY to .env
python server.py
```
Open `http://localhost:8502` (marketing page is also served at `/welcome`).

## Deploy to Render
Push this repository to GitHub, then in Render select **New → Blueprint** and choose your repo. Render reads `render.yaml` automatically—just provide `GOOGLE_API_KEY`.
