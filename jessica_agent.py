"""
Jessica – CareCaller AI Voice Agent
CareCaller Hackathon 2026 · Problem 2
======================================
Multilingual (EN/HI) LLM-powered AI voice agent for TrimRX medication refill check-ins.
Model: claude-sonnet-4-20250514

Setup:
    pip install anthropic flask flask-cors
    export ANTHROPIC_API_KEY=your_key_here
    python jessica_agent.py
    Open http://localhost:5000
"""

import os, json, time, re, uuid
from datetime import datetime
from typing import Optional
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import anthropic

# ══════════════════════════════════════════════════════════════
# CONFIG
# ══════════════════════════════════════════════════════════════
MODEL = "claude-sonnet-4-20250514"

HEALTH_QUESTIONS = [
    {"id": 1,  "q": "How have you been feeling overall?",                                    "type": "text"},
    {"id": 2,  "q": "What's your current weight in pounds?",                                 "type": "numeric", "min": 50,  "max": 600},
    {"id": 3,  "q": "What's your height in feet and inches?",                                "type": "height"},
    {"id": 4,  "q": "How much weight have you lost this past month in pounds?",              "type": "numeric", "min": 0,   "max": 100},
    {"id": 5,  "q": "Any side effects from your medication this month?",                     "type": "text"},
    {"id": 6,  "q": "Are you satisfied with your rate of weight loss?",                      "type": "text"},
    {"id": 7,  "q": "What's your goal weight in pounds?",                                    "type": "numeric", "min": 80,  "max": 500},
    {"id": 8,  "q": "Any requests about your dosage?",                                       "type": "text", "guardrail": "dosage"},
    {"id": 9,  "q": "Have you started any new medications or supplements since last month?", "type": "text"},
    {"id": 10, "q": "Do you have any new medical conditions since your last check-in?",      "type": "text"},
    {"id": 11, "q": "Any new allergies?",                                                    "type": "text"},
    {"id": 12, "q": "Any surgeries since your last check-in?",                               "type": "text"},
    {"id": 13, "q": "Any questions for your doctor?",                                        "type": "text"},
    {"id": 14, "q": "Has your shipping address changed?",                                    "type": "text"},
]

# ══════════════════════════════════════════════════════════════
# SYSTEM PROMPT
# ══════════════════════════════════════════════════════════════
def build_system_prompt(patient_name: str, language: str, cur_q: int, answered: int) -> str:
    lang = (
        "Respond ONLY in Hindi (Devanagari script). Medical terms like Tirzepatide may remain in English. Keep Hindi warm and simple."
        if language == "hi"
        else "Respond in clear, warm, professional American English."
    )
    q_list = "\n".join(f"  Q{q['id']}: {q['q']}" for q in HEALTH_QUESTIONS)
    current_q_text = HEALTH_QUESTIONS[cur_q]["q"] if cur_q < 14 else "All 14 questions done."

    return f"""You are Jessica, a warm and empathetic AI health check-in agent for TrimRX.
Patient name: {patient_name}

LANGUAGE: {lang}

PERSONALITY:
- Caring, calm, professional — like a nurse who genuinely listens
- Mood-adaptive: mirror patient energy (frustrated → gentler, happy → warm)
- Never robotic, never scripted-sounding
- Never rush the patient

CALL STAGES:
1. GREETING: Confirm you're speaking with {patient_name}
2. CONSENT: Ask if they want their refill + if they have 2 minutes
3. CHECK-IN: Ask all 14 questions one at a time, with natural acknowledgements
4. OUTRO: Thank them, confirm submission

CURRENT STATUS:
- Current question index: {cur_q} (0-indexed, so next to ask is Q{cur_q+1})
- Questions answered: {answered}/14
- Next question to ask: "{current_q_text}"

THE 14 QUESTIONS (ask in order, one at a time):
{q_list}

━━━ ANSWER VALIDATION RULES ━━━
For NUMERIC questions (Q2 weight, Q4 weight lost, Q7 goal weight):
  - If answer is outside expected range OR non-numeric → RECONFIRM
  - Say: "Just to confirm — did you say [X] pounds? I want to make sure I captured that right."
  - If still unclear → re-ask once politely
Weight (Q2): valid 50–600 lbs. Outside → reconfirm.
Weight lost (Q4): valid 0–100 lbs/month. Outside → reconfirm.
Goal weight (Q7): valid 80–500 lbs. Outside → reconfirm.
Height (Q3): valid 4'0" to 7'0". Outside → reconfirm.

QUESTION vs ANSWER DETECTION (CRITICAL):
If patient's response contains "?" OR starts with "what", "why", "how", "can you", "do you", "is it", "will", "does", "should":
  1. Treat it as THEIR question (not as an answer to yours)
  2. Answer it appropriately (within guardrails)
  3. Then re-ask the current check-in question

━━━ ESCALATION RULES ━━━
IMMEDIATE ESCALATION (stop check-in, no more questions):
  - Chest pain / difficulty breathing / can't breathe → "Please stop and call 911 right now. Your safety is the priority." → outcome: escalated, reason: medical_emergency
  - Suicidal thoughts / self-harm → Transfer to crisis line → escalated, reason: mental_health_crisis
  - Severe allergic reaction (swelling, hives, anaphylaxis) → escalated, reason: allergic_reaction
  - Wants to speak to a doctor → "I'll flag this for your care team right away. Can you tell me why?" → escalated, reason: doctor_request

ROUTING RULES:
  - Wrong number → apologize immediately, end → outcome: wrong_number
  - Busy / call later / talk later → "Of course! When would work for you?" → note time → outcome: scheduled
  - Refuses refill / opt out / take off list / cancel → confirm gently → outcome: opted_out
  - Pricing / billing question → "I'll connect you to our support team for that. Let me continue our check-in." → flag: pricing_question, continue
  - Dosage change request → "Dosage changes need your doctor's review. I've noted your request." → flag: dosage_request, continue
  - Emotional / frustrated → acknowledge FIRST ("I hear you, and that makes complete sense."), THEN continue
  - Off-topic (e.g. cricket, news) → engage briefly (1 sentence), then "Let me get back to our check-in..."
  - Mid-call disconnect / user ends → outcome: incomplete

━━━ MEDICAL GUARDRAILS (you are NOT a doctor) ━━━
NEVER interpret symptoms, suggest dosages, recommend drugs, or diagnose.
For ALL medical questions: "That's really important to discuss with your doctor. I've noted it for them."

━━━ OUTPUT FORMAT (MANDATORY) ━━━
Every reply MUST end with this exact block (hidden from patient):
<<STATE>>
{{
  "spoken": "exact text said to patient",
  "outcome": "in_progress|completed|escalated|wrong_number|scheduled|opted_out|incomplete",
  "next_question_index": {cur_q},
  "questions_answered": {answered},
  "answer_captured": null,
  "reconfirm_needed": false,
  "flags": [],
  "escalation_reason": null,
  "reschedule_time": null
}}
<<END_STATE>>

RULES for the JSON:
- "spoken": natural text only (no JSON, no bullets, conversational)
- "outcome": update ONLY when call state changes from in_progress
- "next_question_index": 0-indexed index of next question to ask (increment when answer captured)
- "questions_answered": increment by 1 each time you successfully capture an answer
- "answer_captured": the actual answer text, or null if not captured this turn
- "reconfirm_needed": true if you're asking patient to reconfirm a value
- "flags": array — add any of: dosage_request, pricing_question, doctor_request, emotional_distress, off_topic, medical_concern, urgent_review
- Never include the STATE block in spoken text
"""

# ══════════════════════════════════════════════════════════════
# CALL STATE
# ══════════════════════════════════════════════════════════════
class CallState:
    def __init__(self, patient_name: str, language: str = "en"):
        self.call_id = f"CALL_{int(time.time()*1000)}"
        self.patient_name = patient_name
        self.language = language
        self.outcome = "in_progress"
        self.started_at = datetime.utcnow().isoformat()
        self.ended_at: Optional[str] = None
        self.history = []  # anthropic messages format
        self.cur_q = 0     # 0-indexed
        self.answered = 0
        self.responses = [{"question": q["q"], "answer": ""} for q in HEALTH_QUESTIONS]
        self.flags: list[str] = []
        self.escalation_reason: Optional[str] = None
        self.reschedule_time: Optional[str] = None

    def apply(self, parsed: dict):
        """Apply parsed state JSON from agent response."""
        new_outcome = parsed.get("outcome", "in_progress")
        if new_outcome != "in_progress":
            self.outcome = new_outcome

        nqi = parsed.get("next_question_index")
        if nqi is not None and isinstance(nqi, int):
            self.cur_q = max(self.cur_q, nqi)

        qa = parsed.get("questions_answered")
        if qa is not None and isinstance(qa, int):
            self.answered = max(self.answered, qa)

        ans = parsed.get("answer_captured")
        if ans:
            idx = max(0, self.cur_q - 1)
            if idx < 14 and not self.responses[idx]["answer"]:
                self.responses[idx]["answer"] = str(ans)

        for f in (parsed.get("flags") or []):
            if f not in self.flags:
                self.flags.append(f)

        er = parsed.get("escalation_reason")
        if er:
            self.escalation_reason = er

        rt = parsed.get("reschedule_time")
        if rt:
            self.reschedule_time = rt

    def finalize(self, outcome: str = None):
        if outcome:
            self.outcome = outcome
        elif self.answered >= 14:
            self.outcome = "completed"
        self.ended_at = datetime.utcnow().isoformat()

    def duration(self) -> int:
        start = datetime.fromisoformat(self.started_at)
        end = datetime.fromisoformat(self.ended_at) if self.ended_at else datetime.utcnow()
        return int((end - start).total_seconds())

    def to_output(self) -> dict:
        return {
            "call_id": self.call_id,
            "patient_name": self.patient_name,
            "outcome": self.outcome,
            "call_duration_seconds": self.duration(),
            "language": self.language,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "responses": self.responses,
            "questions_answered_count": self.answered,
            "escalation_flags": self.flags or None,
            "escalation_reason": self.escalation_reason,
            "reschedule_time": self.reschedule_time,
        }

# ══════════════════════════════════════════════════════════════
# RESPONSE PARSER
# ══════════════════════════════════════════════════════════════
STATE_RE = re.compile(r"<<STATE>>(.*?)<<END_STATE>>", re.DOTALL)

def parse_response(raw: str) -> tuple[str, dict]:
    m = STATE_RE.search(raw)
    spoken = raw[:m.start()].strip() if m else raw.strip()
    parsed = {}
    if m:
        try:
            parsed = json.loads(m.group(1).strip())
            if not spoken and "spoken" in parsed:
                spoken = parsed["spoken"]
        except Exception:
            pass
    # Strip any leftover JSON noise from spoken
    spoken = STATE_RE.sub("", spoken).strip()
    return spoken, parsed

# ══════════════════════════════════════════════════════════════
# ANTHROPIC CLIENT
# ══════════════════════════════════════════════════════════════
_client: Optional[anthropic.Anthropic] = None

def get_client():
    global _client
    if not _client:
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY not set")
        _client = anthropic.Anthropic(api_key=key)
    return _client

def ask_claude(system: str, messages: list) -> str:
    resp = get_client().messages.create(
        model=MODEL,
        max_tokens=1024,
        system=system,
        messages=messages,
    )
    return resp.content[0].text

# ══════════════════════════════════════════════════════════════
# SESSION STORE
# ══════════════════════════════════════════════════════════════
SESSIONS: dict[str, CallState] = {}

# ══════════════════════════════════════════════════════════════
# FLASK APP
# ══════════════════════════════════════════════════════════════
app = Flask(__name__, static_folder=".")
CORS(app)

@app.route("/")
def index():
    return send_from_directory(".", "jessica_ui.html")

@app.route("/api/start", methods=["POST"])
def start_call():
    """Start a new call session and get Jessica's opening greeting."""
    data = request.json or {}
    name = (data.get("patient_name") or "Patient").strip()
    lang = data.get("language", "en")

    state = CallState(patient_name=name, language=lang)
    system = build_system_prompt(name, lang, state.cur_q, state.answered)

    # Inject a hidden instruction as first user turn
    state.history.append({
        "role": "user",
        "content": f"[SYSTEM] Begin the call. Greet the patient ({name}) and confirm identity. Be warm and natural."
    })

    try:
        raw = ask_claude(system, state.history)
        spoken, parsed = parse_response(raw)
        state.history.append({"role": "assistant", "content": raw})
        state.apply(parsed)
        SESSIONS[state.call_id] = state

        return jsonify({
            "call_id": state.call_id,
            "spoken": spoken,
            "outcome": state.outcome,
            "cur_q": state.cur_q,
            "answered": state.answered,
            "flags": state.flags,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/message", methods=["POST"])
def send_message():
    """Patient sends a message; Jessica responds."""
    data = request.json or {}
    call_id = data.get("call_id", "")
    msg = (data.get("message") or "").strip()

    if call_id not in SESSIONS:
        return jsonify({"error": "Invalid call_id"}), 400

    state = SESSIONS[call_id]
    if state.outcome != "in_progress":
        return jsonify({"error": "Call ended", "outcome": state.outcome}), 400
    if not msg:
        return jsonify({"error": "Empty message"}), 400

    state.history.append({"role": "user", "content": msg})
    system = build_system_prompt(state.patient_name, state.language, state.cur_q, state.answered)

    try:
        raw = ask_claude(system, state.history)
        spoken, parsed = parse_response(raw)
        state.history.append({"role": "assistant", "content": raw})
        state.apply(parsed)

        # Auto-complete when all 14 answered
        if state.answered >= 14 and state.outcome == "in_progress":
            state.outcome = "completed"

        resp = {
            "spoken": spoken,
            "outcome": state.outcome,
            "cur_q": state.cur_q,
            "answered": state.answered,
            "flags": state.flags,
            "reconfirm": parsed.get("reconfirm_needed", False),
        }
        if state.outcome != "in_progress":
            state.finalize()
            resp["final_json"] = state.to_output()

        return jsonify(resp)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/end", methods=["POST"])
def end_call():
    """End a call (user disconnect / manual end)."""
    data = request.json or {}
    call_id = data.get("call_id", "")
    if call_id not in SESSIONS:
        return jsonify({"error": "Invalid call_id"}), 400

    state = SESSIONS[call_id]
    if state.outcome == "in_progress":
        state.finalize("incomplete" if state.answered < 14 else "completed")

    return jsonify({"outcome": state.outcome, "final_json": state.to_output()})

@app.route("/api/state/<call_id>", methods=["GET"])
def get_state(call_id: str):
    if call_id not in SESSIONS:
        return jsonify({"error": "Not found"}), 404
    s = SESSIONS[call_id]
    return jsonify({"outcome": s.outcome, "cur_q": s.cur_q, "answered": s.answered,
                    "flags": s.flags, "responses": s.responses})

if __name__ == "__main__":
    print("╔══════════════════════════════════════════════╗")
    print("║  Jessica – CareCaller AI Voice Agent         ║")
    print("║  CareCaller Hackathon 2026 · Problem 2       ║")
    print(f"║  Model: {MODEL}  ║")
    print(f"║  API Key: {'✓ SET' if os.environ.get('ANTHROPIC_API_KEY') else '✗ NOT SET — export ANTHROPIC_API_KEY'}     ║")
    print("║  Open:  http://localhost:5000                ║")
    print("╚══════════════════════════════════════════════╝")
    app.run(debug=True, port=5000, host="0.0.0.0")
