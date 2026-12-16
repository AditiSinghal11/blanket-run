# blanket-run
Winter Hacks 2026 (WeMakeDevs x AWS) — a simple web app to match donated blankets and jackets to shelter needs on cold winter nights.

## One person, one moment

On a cold winter night, **Riya** is a volunteer at a blanket drive. One shelter is short on blankets, another has extras, and on a busy WhatsApp group two volunteers claim the same bundle — so one shelter ends up with nothing.

**Blanket Run** gives volunteers a live board to make sure every blanket and jacket reaches the right shelter.

## The problem

During winter relief drives, donations move fast and coordination is messy:
- collection points have different stock (blankets/jackets),
- shelters have different urgent needs,
- multiple volunteers claim the same bundle at the same time,
- needs change mid-route.

## What it does (MVP)

- Add **collection points** with available stock (blankets/jackets).
- Add **shelters** with what they need tonight.
- View a **live board** showing stock, needs, and claimed pickups.
- **Claim** a pickup/delivery bundle as a volunteer.
- **Mark delivered** or **cancel** a claim (cancel returns stock/need correctly).

## The hard part

Keeping stock accurate when two volunteers claim the same bundle, or when a shelter’s needs change mid-route.

Blanket Run handles this with **DynamoDB conditional/atomic updates** so the same bundle cannot be over-claimed. Claim/cancel/deliver updates are applied safely to keep counts consistent.

## Built on AWS

- **AWS Amplify Hosting** — hosts the static web app (public URL).
- **AWS Lambda (Python 3.12)** — backend API logic (Function URL) for create/list/claim/cancel/deliver actions.
- **Amazon DynamoDB** — stores collection points, shelters, stock/needs, and claims.

**Architecture:** Browser (Amplify) → Lambda Function URL (Python) → DynamoDB

## Demo

- Live app: _TBD (Amplify URL)_
- Demo video (< 3 min): _TBD_

## Local preview

This is a static frontend. You can preview it locally with:

```bash
python -m http.server 8000
```

Then open `http://localhost:8000`.

> Note: the frontend needs the deployed Lambda Function URL configured in the app.

## Hackathon

- Event: Winter Hacks 2026 (WeMakeDevs x AWS Builder Center)
- Dates: Dec 17–20, 2026
- Theme: Build for winter, run it on AWS
- Official idea: **Blanket Run**
