"use strict";
const USE_MOCK = false;
const MAX_Q = 6;
const $ = (id) => document.getElementById(id);
const st = { sid: null, q: 0, busy: false, label: "" };

const HERO = {
  setup: ["AI Interview Coach", "Sit the interview before the real one.", "Pick a topic and a difficulty. An interviewer asks one question at a time, then writes you a report."],
  interview: [null, "Question by question.", "The interviewer reacts to what you just said, then either probes or moves on. Six questions is the limit."],
  report: [null, "The interview is over.", "A score out of 100, a verdict, and three lists you can revise from."],
};

function show(name) {
  for (const s of ["setup", "interview", "report"]) $(s).hidden = s !== name;
  const [k, t, l] = HERO[name];
  $("kicker").textContent = k || st.label;
  $("title").textContent = t;
  $("lede").textContent = l;
  window.scrollTo(0, 0);
}
function banner(msg) { const b = $("banner"); b.textContent = msg || ""; b.hidden = !msg; }
function setBusy(on, ...btns) { st.busy = on; btns.forEach((b) => (b.disabled = on)); }

/* ---- API ---- */
const MOCK_Q = ["What is a binary search tree?", "What does a lookup cost?", "How do you delete a node with two children?"];
function mock(path) {
  return new Promise((res) => setTimeout(() => {
    if (path === "/api/start") { st.q = 1; return res({ session_id: "mock", question_number: 1, message: MOCK_Q[0], finished: false }); }
    if (path === "/api/answer") {
      st.q += 1;
      return st.q > 3
        ? res({ message: "Good work. That is all the questions.", question_number: 3, finished: true })
        : res({ message: "Solid answer.\n\n" + MOCK_Q[st.q - 1], question_number: st.q, finished: false });
    }
    res({ score: 74, verdict: "Pass", strengths: ["Clear on the basics.", "Cost stated correctly.", "Good structure."], improvements: ["Equal keys.", "Edge cases.", "Deletion order."], topics: ["In-order successor", "Iterative walk", "Duplicates"] });
  }, 400));
}
async function api(path, body) {
  if (USE_MOCK) return mock(path, body);
  let res;
  try {
    res = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch (e) { throw new Error("Can't reach the server. Check your connection and try again."); }
  let data = null;
  try { data = await res.json(); } catch (e) { /* not JSON */ }
  if (!res.ok) {
    const err = new Error(data && typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
    err.status = res.status;
    throw err;
  }
  return data;
}

/* ---- rendering (textContent only) ---- */
function addTurn(who, text, you) {
  const li = document.createElement("li");
  li.className = "turn" + (you ? " you" : "");
  const w = document.createElement("p"); w.className = "who"; w.textContent = who; li.appendChild(w);
  String(text).split(/\n\s*\n/).filter((p) => p.trim()).forEach((p) => {
    const e = document.createElement("p"); e.className = "said"; e.textContent = p.trim(); li.appendChild(e);
  });
  $("transcript").appendChild(li);
  li.scrollIntoView({ block: "nearest" });
}
function setStatus(finished) {
  $("qnum").textContent = `Question ${Math.min(st.q, MAX_Q)} of ${MAX_Q}`;
  $("state").textContent = finished ? "Finished" : "In progress";
}
function fillList(id, items) {
  const ol = $(id); ol.replaceChildren();
  items.forEach((t) => { const li = document.createElement("li"); li.textContent = t; ol.appendChild(li); });
}

/* ---- actions ---- */
$("setup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (st.busy) return;
  banner("");
  const topic = $("topic").value.trim();
  $("topic-error").hidden = topic.length > 0;
  if (!topic) return;
  const difficulty = document.querySelector('input[name="difficulty"]:checked').value;
  setBusy(true, $("start-btn"));
  try {
    const d = await api("/api/start", { topic, difficulty });
    st.sid = d.session_id; st.q = d.question_number;
    st.label = `${difficulty} · ${topic}`;
    $("transcript").replaceChildren();
    $("answer").value = "";
    $("composer").hidden = false; $("done").hidden = true;
    addTurn("Interviewer · Question 1", d.message);
    setStatus(false);
    show("interview");
  } catch (err) { banner(err.message); }
  finally { setBusy(false, $("start-btn")); }
});

$("composer").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (st.busy) return;
  banner("");
  const answer = $("answer").value.trim();
  if (!answer) { banner("Type an answer before sending."); return; }
  setBusy(true, $("send-btn"));
  try {
    const d = await api("/api/answer", { session_id: st.sid, answer });
    addTurn("You", answer, true);
    $("answer").value = "";
    if (d.finished) {
      addTurn("Interviewer · Closing", d.message);
      st.q = d.question_number; setStatus(true);
      $("composer").hidden = true; $("done").hidden = false;
    } else {
      st.q = d.question_number;
      addTurn(`Interviewer · Question ${st.q}`, d.message);
      setStatus(false);
    }
  } catch (err) {
    banner(err.message);
    if (err.status === 404) $("composer").hidden = true, $("done").hidden = false, $("report-btn").hidden = true;
  } finally { setBusy(false, $("send-btn")); }
});

$("report-btn").addEventListener("click", async () => {
  if (st.busy) return;
  banner("");
  setBusy(true, $("report-btn"));
  try {
    const r = await api("/api/report", { session_id: st.sid });
    $("score").textContent = r.score;
    const v = $("verdict"); v.textContent = r.verdict; v.classList.toggle("fail", r.verdict === "Fail");
    fillList("strengths", r.strengths); fillList("improve", r.improvements); fillList("revise", r.topics);
    show("report");
  } catch (err) { banner(err.message); }
  finally { setBusy(false, $("report-btn")); }
});

$("again-btn").addEventListener("click", () => { banner(""); st.sid = null; show("setup"); });
show("setup");
