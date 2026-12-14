import os
import json
import re
import httpx
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="JOBJACK Helper")
templates = Jinja2Templates(directory="templates")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
PAYSTACK_SECRET_KEY = os.getenv("PAYSTACK_SECRET_KEY", "").strip()
PAYSTACK_PUBLIC_KEY = os.getenv("PAYSTACK_PUBLIC_KEY", "").strip()
SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "thabangselepe232@gmail.com")
SUPPORT_WHATSAPP = os.getenv("SUPPORT_WHATSAPP", "https://wa.me")

gemini_client = None
if GEMINI_API_KEY:
    try:
        from google import genai
        gemini_client = genai.Client(api_key=GEMINI_API_KEY)
    except Exception as e:
        print(f"Gemini initialization warning: {e}")


class ProfileRequest(BaseModel):
    full_name: str
    target_role: str
    experience: str
    skills: str


class VerifyPaymentRequest(BaseModel):
    reference: str


def clean_json_text(raw_text: str) -> str:
    """Strips markdown code blocks so json.loads never crashes."""
    cleaned = re.sub(r"^```(?:json)?\s*", "", raw_text.strip(), flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def get_demo_data(data: ProfileRequest) -> dict:
    """Fallback realistic South African JOBJACK profile & quiz."""
    return {
        "bio": (
            f"Reliable and hardworking {data.target_role} with hands-on experience in {data.experience}. "
            f"Skilled in {data.skills}. Ready to start immediately and hit daily targets."
        )[:250],
        "work_history": [
            f"• {data.target_role} Duties: Maintained high standards, assisted customers, and met daily operational targets.",
            f"• Key Strengths: Applied {data.skills} consistently while working well in fast-paced team environments."
        ],
        "video_scripts": [
            {
                "question": "1. Tell us about yourself.",
                "answer": f"Hi, my name is {data.full_name}. I am applying for the {data.target_role} role. I have hands-on experience in {data.experience}, where I built strong skills in {data.skills}. I am hardworking, reliable, and take pride in doing my job well."
            },
            {
                "question": "2. Why should we hire you, and how do you handle pressure?",
                "answer": f"You should hire me because I learn fast, show up on time, and stay calm under pressure. During busy shifts, I focus on accuracy, help my teammates, and treat every customer with respect so the store runs smoothly."
            },
            {
                "question": "3. Are you ready for shifts and do you have reliable transport?",
                "answer": f"Yes, I have reliable transport and I am fully available to work morning, evening, weekend, and public holiday shifts. I am ready to start immediately and hit my daily targets."
            }
        ],
        "interview_tips": [
            "Record your JOBJACK video in a quiet, well-lit room with your phone steady at eye level.",
            "Speak clearly, smile, and mention your reliability, transport readiness, and ability to work shifts.",
            "Keep your answers between 30 and 45 seconds—short, confident, and straight to the point."
        ],
        "quiz": [
            {
                "question": "Numeracy: A customer buys items costing R35 and R48, and pays with a R100 note. How much change do you give?",
                "options": ["R17", "R27", "R13"],
                "answer_index": 0,
                "explanation": "R35 + R48 = R83. R100 minus R83 equals R17 change."
            },
            {
                "question": "Teamwork: A coworker is struggling during a busy rush while your station is quiet. What should you do?",
                "options": [
                    "Watch them struggle since it is not your section",
                    "Step in and offer to help pack, stock, or serve customers until the rush clears",
                    "Take an unscheduled break"
                ],
                "answer_index": 1,
                "explanation": "Recruiters value team players who support colleagues during peak hours."
            },
            {
                "question": "A customer is upset because an item they want is out of stock. What is the best action?",
                "options": [
                    "Tell them it is not your problem and walk away",
                    "Apologize politely, check if another branch has stock, or suggest a similar item",
                    "Ignore them until they leave the store"
                ],
                "answer_index": 1,
                "explanation": "Employers look for calm, helpful problem-solvers who protect customer satisfaction."
            },
            {
                "question": "You notice a spill in a busy walkway during a rush period. What do you do first?",
                "options": [
                    "Leave it until your shift ends",
                    "Guard the area or place a wet-floor sign immediately, then clean it up safely",
                    "Wait for a manager to notice it"
                ],
                "answer_index": 1,
                "explanation": "Workplace safety prevents injuries and shows strong initiative."
            },
            {
                "question": "Your shift starts at 08:00 AM. When should you arrive?",
                "options": [
                    "At 08:05 AM",
                    "At least 10–15 minutes early so you are clocked in and ready at 08:00 AM",
                    "Whenever public transport drops you off"
                ],
                "answer_index": 1,
                "explanation": "Punctuality is one of the top traits JOBJACK recruiters screen for."
            }
        ]
    }


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    demo_mode = not bool(PAYSTACK_PUBLIC_KEY)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "paystack_public_key": PAYSTACK_PUBLIC_KEY,
            "demo_mode": demo_mode,
            "support_email": SUPPORT_EMAIL,
            "support_whatsapp": SUPPORT_WHATSAPP,
        },
    )


@app.post("/api/generate")
async def generate_profile(payload: ProfileRequest):
    if not gemini_client:
        return JSONResponse(content={"status": "success", "mode": "template", "data": get_demo_data(payload)})

    prompt = f"""
    You are an expert South African recruiter helping a job seeker build a winning JOBJACK profile.
    Candidate Name: {payload.full_name}
    Target Role: {payload.target_role}
    Experience: {payload.experience}
    Skills: {payload.skills}

    Return ONLY valid JSON with no extra commentary using this exact schema:
    {{
      "bio": "A punchy JOBJACK bio strictly under 240 characters highlighting reliability, work ethic, and key skills.",
      "video_scripts": [
        {{"question": "1. Tell us about yourself.", "answer": "35-second spoken answer"}},
        {{"question": "2. Why should we hire you, and how do you handle pressure?", "answer": "35-second spoken answer"}},
        {{"question": "3. Are you ready for shifts and do you have reliable transport?", "answer": "35-second spoken answer"}}
      ],
      "work_history": ["Bullet 1", "Bullet 2"],
      "interview_tips": ["Tip 1 for JOBJACK video interview", "Tip 2", "Tip 3"],
      "quiz": [
        {{
          "question": "Realistic situational assessment question for {payload.target_role}",
          "options": ["Option A", "Option B", "Option C"],
          "answer_index": 1,
          "explanation": "Why this option is right"
        }},
        {{
          "question": "Second situational question",
          "options": ["Option A", "Option B", "Option C"],
          "answer_index": 0,
          "explanation": "Why this option is right"
        }},
        {{
          "question": "Third situational question",
          "options": ["Option A", "Option B", "Option C"],
          "answer_index": 2,
          "explanation": "Why this option is right"
        }},
        {{
          "question": "Fourth situational question",
          "options": ["Option A", "Option B", "Option C"],
          "answer_index": 1,
          "explanation": "Why this option is right"
        }},
        {{
          "question": "Fifth numeracy or reliability question",
          "options": ["Option A", "Option B", "Option C"],
          "answer_index": 0,
          "explanation": "Why this option is right"
        }}
      ]
    }}
    """

    try:
        response = gemini_client.models.generate_content(
            model="gemini-2.5-flash",
            contents=prompt,
        )
        parsed = json.loads(clean_json_text(response.text))
        return JSONResponse(content={"status": "success", "mode": "ai", "data": parsed})
    except Exception as e:
        print(f"Gemini generation fallback triggered: {e}")
        return JSONResponse(content={"status": "success", "mode": "fallback", "data": get_demo_data(payload)})


@app.post("/api/verify-payment")
async def verify_payment(payload: VerifyPaymentRequest):
    if not PAYSTACK_SECRET_KEY:
        if payload.reference.startswith("DEMO_"):
            return JSONResponse(content={"status": "verified", "message": "Demo payment verified."})
        raise HTTPException(status_code=400, detail="Paystack secret key not configured on server.")
@app.post("/api/verify-payment")
async def verify_payment(payload: VerifyPaymentRequest):
    if not PAYSTACK_SECRET_KEY:
        if payload.reference.startswith("DEMO_"):
            return JSONResponse(content={"status": "verified", "message": "Demo payment verified."})
        raise HTTPException(status_code=400, detail="Paystack secret key not configured on server.")

    verify_url = "https://paystack.co" + payload.reference
    headers = {
        "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            res = await client.get(verify_url, headers=headers)
            result = res.json()

        if res.status_code == 200 and result.get("status") is True:
            tx_data = result.get("data", {})
            if tx_data.get("status") == "success" and tx_data.get("amount", 0) >= 2000:
                return JSONResponse(content={"status": "verified", "message": "Payment verified successfully."})

        raise HTTPException(status_code=400, detail="Payment verification failed or incomplete.")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error verifying payment with Paystack: {str(e)}")
