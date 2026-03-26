# Jessica – CareCaller AI Voice Agent
### CareCaller Hackathon 2026 · Problem 2

---

## What Is Jessica?

Jessica is a **multilingual (EN/HI), LLM-powered AI voice agent** for TrimRX's medication refill check-in workflow.  
She uses **Claude claude-sonnet-4-20250514** as her brain — every patient turn is a live API call, making responses context-aware, mood-adaptive, and dynamically generated.

---

## Quick Start

### 1. Install dependencies
```bash
pip install -r requirements.txt
```

### 2. Set your Anthropic API key
```bash
export ANTHROPIC_API_KEY=sk-ant-your-key-here
```

### 3. Run the server
```bash
python jessica_agent.py
```

### 4. Open in browser
```
http://localhost:5000
```
> Use **Google Chrome** for best Web Speech API / TTS support.

---

## Architecture

```
Browser UI  (jessica_ui.html)
    │  ← REST API over HTTP
    ▼
Flask Server  (jessica_agent.py)
    │  build_system_prompt() — injects name, language, question state, guardrails
    ▼
Anthropic API  (claude-sonnet-4-20250514)
    │  Returns: spoken text + hidden <<STATE>> JSON block
    ▼
Response Parser → updates CallState
    │
    └→ Updates: progress bar, question chips, outcome badge, flags, final JSON
```

---

## All Supported Scenarios

| Patient Says | Jessica Does | Outcome |
|---|---|---|
| Normal check-in | Asks all 14 Qs with natural acknowledgements | `completed` |
| "I'm busy right now" | Offers callback, asks when | `scheduled` |
| "Wrong number" | Apologizes immediately, ends | `wrong_number` |
| "Take me off the list" | Confirms opt-out gently | `opted_out` |
| "I have chest pain / can't breathe" | Immediate 911 escalation | `escalated` |
| "How much does this cost?" | Redirects to billing, continues check-in | `in_progress` + flag |
| "Can I increase my dose?" | Guardrail response, notes for doctor | `in_progress` + flag |
| "Can I speak to a doctor?" | Flags care team, escalates | `escalated` |
| Vague/hesitant answers | Accepts naturally, moves on | `in_progress` |
| Off-topic (cricket, news) | 1-sentence engage, then redirects | `in_progress` |
| Emotional / frustrated | Empathy first, then continues | `in_progress` |
| Disconnects mid-call | Marks as incomplete | `incomplete` |

---

## The 14 Health Questions

1. How have you been feeling overall?
2. What's your current weight in pounds?
3. What's your height in feet and inches?
4. How much weight have you lost this past month?
5. Any side effects from your medication this month?
6. Are you satisfied with your rate of weight loss?
7. What's your goal weight in pounds?
8. Any requests about your dosage?
9. Have you started any new medications or supplements since last month?
10. Do you have any new medical conditions since your last check-in?
11. Any new allergies?
12. Any surgeries since your last check-in?
13. Any questions for your doctor?
14. Has your shipping address changed?

---

## Response Validation System

### Numeric Re-confirmation
| Scenario | Jessica's Action |
|---|---|
| Weight outside 50–600 lbs | "Did you say [X]? Just want to confirm." |
| Non-numeric for weight/height | Re-asks the question once politely |
| Patient answers Q with a Q | Treats as their question, answers, then re-asks |
| Height outside 4'0"–7'0" | Triggers re-confirm |

### Question vs. Answer Detection
If patient input contains `?` or starts with `what/why/how/can you/should/will/does` → Jessica treats it as their question (not an answer), responds, then returns to the check-in.

---

## Medical Guardrails
Jessica is **not a doctor** and enforces strict guardrails:
- Never interprets symptoms or side effects
- Never suggests dosage changes
- Never recommends drugs or combinations
- Never diagnoses conditions
- All medical questions → "That's important to discuss with your doctor. I've noted it for them."

---

## API Endpoints

| Method | Route | Description |
|---|---|---|
| POST | `/api/start` | Start a new call session |
| POST | `/api/message` | Send a patient message, get Jessica's response |
| POST | `/api/end` | End a call (marks incomplete if partial) |
| GET | `/api/state/<call_id>` | Get current call state |

### `/api/start` Request
```json
{ "patient_name": "Priya Sharma", "language": "en" }
```

### `/api/message` Request
```json
{ "call_id": "CALL_1234567890", "message": "I've been feeling pretty good." }
```

---

## JSON Output Format
```json
{
  "call_id": "CALL_1742988000000",
  "patient_name": "Priya Sharma",
  "outcome": "completed",
  "call_duration_seconds": 187,
  "language": "en",
  "started_at": "2026-03-19T10:00:00",
  "ended_at": "2026-03-19T10:03:07",
  "responses": [
    { "question": "How have you been feeling overall?", "answer": "Pretty good, a bit tired" },
    { "question": "What's your current weight in pounds?", "answer": "168" }
    // ...all 14 questions
  ],
  "questions_answered_count": 14,
  "escalation_flags": null,
  "escalation_reason": null,
  "reschedule_time": null
}
```

---

## UI Features

- **Live Transcript** — color-coded bubbles (teal = Jessica, grey = Patient)
- **Pulse Animation** — 3 concentric rings animate when Jessica is speaking
- **Wave Bars** — 7-bar audio visualizer
- **Progress Bar** — 0–14 questions live counter
- **Question Chips** — each chip turns teal when answered, amber when current
- **Scenario Buttons** — 10 pre-loaded scenarios from the dataset for demo
- **Flag Chips** — live flags (dosage request, pricing, doctor request, etc.)
- **JSON Panel** — syntax-highlighted output with copy button
- **Language Toggle** — EN / HI (Hindi) mid-call support
- **Mic Input** — Web Speech Recognition (Chrome/Edge)
- **TTS Output** — female voice, EN or HI

---

## Known Challenges & Solutions

| Challenge | Solution |
|---|---|
| STT mishears "62" as "262" | System prompt instructs Jessica to always reconfirm unusual numeric values |
| Patient answers with a question | Prompt detects `?` patterns → treats as question, answers, re-asks |
| Emotional patients derailing check-in | Empathy-first protocol: acknowledge first, then gently redirect |
| Off-topic conversation | Brief 1-sentence engagement, then redirect |
| Ambiguous opt-out vs. venting | LLM context awareness — only opts out on explicit "cancel" |
| API latency | Thinking animation while API is called; TTS starts immediately on response |
| Hindi TTS inconsistency | Graceful fallback; Devanagari text always renders correctly |

---

## Model Used
**`claude-sonnet-4-20250514`** (Anthropic Claude Sonnet 4)

---

Built for **CareCaller Hackathon 2026 · Problem 2: AI Voice Agent Simulator**
