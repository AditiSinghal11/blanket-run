# Blanket Run

> Winter Hacks 2026 (WeMakeDevs x AWS) — a live web app that helps volunteers match donated blankets and jackets to shelter needs on cold winter nights.

**Live demo:** https://blanket-run-nxttie.amplify.app

## One person, one moment

On a cold winter night, **Riya** is a volunteer at a blanket drive. One shelter is short on blankets, another has extras, and on a busy WhatsApp group two volunteers claim the same bundle — so one shelter ends up with nothing.

**Blanket Run** gives volunteers a live board to make sure every blanket and jacket reaches the right shelter.

## The problem

During winter relief drives, donations move fast and coordination is messy:
- Collection points have different stock (blankets/jackets)
- Shelters have different urgent needs
- Multiple volunteers claim the same bundle at the same time
- Needs change mid-route

## What it does

- Add **collection points** with available stock (blankets/jackets)
- Add **shelters** with what they need tonight
- View a **live board** with stock, needs, progress, and claim activity
- **Claim** a pickup/delivery bundle as a volunteer
- **Mark delivered** or **cancel** a claim (cancel restores stock/need correctly)

## The hard part

Keeping stock accurate when two volunteers claim the same bundle, or when a shelter’s needs change mid-route.

Blanket Run handles this with **DynamoDB conditional/atomic transactions** (`TransactWriteItems` with `ConditionExpression`). When two volunteers try to claim the last bundle at the same time, only one transaction succeeds and the other is safely rejected — so stock never goes negative and the same bundle cannot be over-claimed.

## Built on AWS

- **AWS Amplify Hosting** — hosts the static frontend (public live URL)
- **AWS Lambda (Python 3.12) + Function URL** — backend API for create/list/claim/cancel/deliver actions
- **Amazon DynamoDB** — stores collection points, shelters, stock/needs, and claims

**Architecture:** Browser (Amplify) → Lambda Function URL (Python) → DynamoDB

## Demo

- Live app: https://blanket-run-nxttie.amplify.app
- Demo video (< 3 min): _TBD_

### 3-minute demo flow
1. **The moment (0:00–0:20):** Cold winter night, Riya the volunteer needs to get blankets to the right shelters without double-claims.
2. **The app works (0:20–1:20):** Add a collection point and shelter, claim a bundle, show the live board updating.
3. **The hard part (1:20–2:10):** Open two tabs and claim the same last bundle — one succeeds, the other is blocked by DynamoDB conditional updates. Flash Amplify + Lambda + DynamoDB in AWS Console.
4. **Impact (2:10–2:50):** Reliable cold-night relief coordination. Share live link.

## Run locally

```bash
python -m http.server 8000