import json
import uuid
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.exceptions import RequestValidationError  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import llm_service  # noqa: E402
from llm_service import LLMError  # noqa: E402
from prompts import END_MARKER, FINAL_NOTE, interviewer_prompt, report_prompt  # noqa: E402

MAX_QUESTIONS = 6
DIFFICULTIES = {"Easy", "Medium", "Hard"}
sessions: dict = {}  # in memory: lost on restart

app = FastAPI()


class StartIn(BaseModel):
    topic: str
    difficulty: str


class AnswerIn(BaseModel):
    session_id: str
    answer: str


class ReportIn(BaseModel):
    session_id: str


@app.exception_handler(LLMError)
async def llm_error(_: Request, e: LLMError):
    return JSONResponse({"detail": e.message}, status_code=e.status)


@app.exception_handler(RequestValidationError)
async def bad_request(_: Request, e: RequestValidationError):
    return JSONResponse({"detail": "That request was not valid."}, status_code=400)


def get_session(sid: str) -> dict:
    s = sessions.get(sid)
    if not s:
        raise HTTPException(404, "That interview was not found. The server may have restarted. Start a new one.")
    return s


def clean(text: str) -> tuple[str, bool]:
    return text.replace(END_MARKER, "").strip(), END_MARKER in text


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/start")
def start(body: StartIn):
    topic = body.topic.strip()
    if not 1 <= len(topic) <= 80:
        raise HTTPException(400, "The topic must be 1 to 80 characters.")
    if body.difficulty not in DIFFICULTIES:
        raise HTTPException(400, "Difficulty must be Easy, Medium or Hard.")
    messages = [
        {"role": "system", "content": interviewer_prompt(topic, body.difficulty)},
        {"role": "user", "content": "Begin the interview with your first question."},
    ]
    text, _ = clean(llm_service.complete(messages))
    messages.append({"role": "assistant", "content": text})
    sid = uuid.uuid4().hex
    sessions[sid] = {"messages": messages, "asked": 1, "finished": False, "report": None}
    return {"session_id": sid, "question_number": 1, "message": text, "finished": False}


@app.post("/api/answer")
def answer(body: AnswerIn):
    s = get_session(body.session_id)
    if s["finished"]:
        raise HTTPException(409, "This interview is finished. Open the report.")
    text = body.answer.strip()
    if not 1 <= len(text) <= 4000:
        raise HTTPException(400, "Your answer must be 1 to 4000 characters.")
    turn = s["messages"] + [{"role": "user", "content": text}]
    at_limit = s["asked"] >= MAX_QUESTIONS  # server enforces the cap
    ask = turn + [{"role": "system", "content": FINAL_NOTE}] if at_limit else turn
    reply, model_ended = clean(llm_service.complete(ask))
    finished = at_limit or model_ended
    s["messages"] = turn + [{"role": "assistant", "content": reply}]
    if finished:
        s["finished"] = True
    else:
        s["asked"] += 1
    return {"message": reply, "question_number": s["asked"], "finished": finished}


def parse_report(raw: str):
    a, b = raw.find("{"), raw.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        d = json.loads(raw[a : b + 1])
        score = int(round(float(d["score"])))
        lists = [[str(x).strip() for x in d[k] if str(x).strip()] for k in ("strengths", "improvements", "topics")]
    except (ValueError, KeyError, TypeError):
        return None
    if not 0 <= score <= 100 or not all(lists):
        return None
    verdict = d.get("verdict") if d.get("verdict") in ("Pass", "Fail") else ("Pass" if score >= 60 else "Fail")
    return {"score": score, "verdict": verdict, "strengths": lists[0], "improvements": lists[1], "topics": lists[2]}


@app.post("/api/report")
def report(body: ReportIn):
    s = get_session(body.session_id)
    if not s["finished"]:
        raise HTTPException(409, "Finish the interview before asking for the report.")
    if s["report"]:
        return s["report"]
    transcript = "\n\n".join(
        f"{'INTERVIEWER' if m['role'] == 'assistant' else 'CANDIDATE'}: {m['content']}"
        for m in s["messages"][2:]
    )
    msgs = [{"role": "system", "content": report_prompt()}, {"role": "user", "content": transcript}]
    for _ in range(2):  # one retry if the JSON is bad
        parsed = parse_report(llm_service.complete(msgs))
        if parsed:
            s["report"] = parsed
            return parsed
    raise HTTPException(502, "The report could not be read. Please try again.")


FRONTEND = Path(__file__).parent.parent / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
