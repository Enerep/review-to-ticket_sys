# review-to-ticket_sys
Lightweight review-to-ticket system for restaurants.

## Project Map
- See `PROJECT_STRUCTURE.md` for the current folder layout, backend architecture, endpoint list, and test flow.

## ServiceLoop
Lightweight review-to-ticket system for restaurants.
Respond fast. Fix root causes. Prevent repeat 1-stars.

## Positioning

Not a full CX suite.
Not enterprise software.
Built for small restaurant teams.

Focus:

	-	Turn bad reviews into action
	-	Assign responsibility
	-	Track recurring issues
	-	Improve ops, not just replies

## Local Development Setup
#### Backend (Python + FastAPI)
```bash 
cd backend
python -m venv .venv
source .venv/bin/activate   # Mac/Linux
pip install -r requirements.txt
uvicorn main:app --reload
```
#### Frontend (Next.js)
```bash 
cd frontend
npm install
npm run dev
```

## Tech Stack (Simple)

Frontend:
	-	Next.js / React

Backend:
	-	FastAPI or Flask

Database:
	-	Postgres (Using Neon)

AI:
	-	Sentiment + draft responses (Phase 2)

Hosting:
	-	Vercel + Railway / Render

## Core MVP (Phase 1)

1. Review Sync

	-	Pull new reviews (Google first)
	-	Store: rating, text, date, reviewer
	-	Auto-refresh every X minutes


2. Urgency Flag

Auto classify:

	-	1-2 stars = Critical
	-	Mentions: "rude", "cold food", "waited", 'never again"
	-	Optional AI sentiment score

Output:

	-	Priority label (Critical / Medium / Low)


3. Assign to Staff

Each review becomes a ticket:

	-	Assigned staff member
	-	Status: Open / In Progress / Resolved
	-	Internal notes

Simple. No complexity.


4. SLA Timer
	-	Critical: 24h
	-	Medium: 48h
	-	Visual countdown
	-	Overdue highlight

Goal: Respond fast.


5. Weekly Root Cause Report

Auto summary:

	-	Top 3 repeated complaints
	-	% increase/decrease
	-	Staff linked to most issues
	-	"Most common keyword"

Example:

37% complaints = long wait
22% = rude staff
18% = cold food

This is the real value.


### What We Are NOT Building (Yet)
	-	Messaging suite
	-	SMS marketing
	-	Surveys
	-	Multi-channel inbox
	-	Enterprise dashboards

Keep it small.


##  Phase 2 (After Paying Users)
	-	AI reply drafts (brand tone)
	-	Public reply integration
	-	SMS alert for 1-stars
	-	Multi-location dashboard

Only after revenue.
