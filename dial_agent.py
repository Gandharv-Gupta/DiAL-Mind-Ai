import os
import time
import tempfile
from dotenv import load_dotenv
from langchain_core.tools import tool
import json
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent
from langgraph.graph import StateGraph, START, END
import sounddevice as sd
import whisper
import numpy as np
from scipy.io.wavfile import write as wav_write
from gtts import gTTS
from states import AgentState
from supabase import create_client
from system_prompts import (
    COURSE_INFO,
    COURSE_INFO_JSON,
    DIAL_AGENT_PROMPT,
    INTENT_PROMPT,
    FOLLOW_UP_PROMPT,
    INTERESTED_TEXT,
    WRAP_UP_TEXT,
    FOLLOW_UP_TONE_INTERESTED,
    FOLLOW_UP_TONE_DEFAULT,
)

load_dotenv()

supabase_client = create_client(
    os.getenv("SUPABASE_URL"),
    os.getenv("SUPABASE_ANON_API_KEY"),
)

# Whisper settings
RATE = int(os.getenv("RATE"))
RECORD_SECONDS = int(os.getenv("RECORD_SECONDS"))
MODEL_SIZE = os.getenv("MODEL_SIZE")
WAIT_SECONDS = int(os.getenv("WAIT_SECONDS"))  # Pause between speaking and listening
SILENCE_THRESHOLD = int(os.getenv("SILENCE_THRESHOLD", 500))  # Audio energy threshold

# Lazy-load whisper model on first call
_whisper_model = None
def get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        print("🔄 Loading Whisper model...")
        _whisper_model = whisper.load_model(MODEL_SIZE, download_root="Models")
        print("✅ Whisper model loaded!")
    return _whisper_model

# Event queue for streaming live events to frontend
import queue
event_queue = queue.Queue()
stop_flag = False

def push_event(event_type, data=None):
    event_queue.put({"type": event_type, "data": data})

# Per-turn guards
_speak_count = 0
_listen_count = 0


@tool
def check_silence() -> str:
    """Checks if the user is silent by recording a short audio clip and measuring volume. Use this after listening if the transcription is empty or unclear."""
    audio = sd.rec(int(RATE * 2), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    energy = np.abs(audio).mean()
    if energy < SILENCE_THRESHOLD:
        return "SILENT: The user is silent. Ask them if they are still there or need clarification."
    return "NOT_SILENT: The user seems to be speaking. Try listening again."


@tool
def listen() -> str:
    """Records audio from the microphone and converts speech to text using Whisper. Call this ONCE, only AFTER speak_text."""
    global _listen_count
    if _speak_count == 0:
        return "ERROR: You must call speak_text FIRST before listening. Speak your message now."
    _listen_count += 1
    if _listen_count > 1:
        return "ALREADY_LISTENED: You already listened this turn. Stop calling tools and return the user's response."
    push_event("listening", {"seconds": RECORD_SECONDS})
    print(f"🎙️  Speak now... ({RECORD_SECONDS} seconds)")
    audio = sd.rec(int(RATE * RECORD_SECONDS), samplerate=RATE, channels=1, dtype="int16")
    sd.wait()
    push_event("recording_done")
    print("✅ Recording done!")

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    wav_write(tmp.name, RATE, audio)

    result = get_whisper_model().transcribe(tmp.name, fp16=False)
    os.remove(tmp.name)
    return result["text"]


@tool
def speak_text(text: str) -> str:
    """Converts text to speech and plays it out loud using Google TTS. You MUST call this EXACTLY ONCE per turn with your full message, then call listen."""
    global _speak_count
    _speak_count += 1
    if _speak_count > 1:
        return "ALREADY_SPOKE: You already spoke this turn. Do NOT call speak_text again. Call listen NOW."
    push_event("speaking", {"text": text})
    tts = gTTS(text=text, lang="en")
    tts.save("output.mp3")
    os.system("afplay output.mp3")
    time.sleep(0.5)  # Small buffer after speaking
    return f"Spoke: {text}"


@tool
def clarification(query: str) -> str:
    """Answers ONLY the specific question the user asked about the NIAT AI Bootcamp. Do NOT use this to dump all info. Only call this when the user explicitly asks about something like price, duration, topics, etc."""
    return (
        f"The user asked: '{query}'\n"
        f"Here is the full course data (pick ONLY what's relevant to their question):\n"
        f"{json.dumps(COURSE_INFO)}\n"
        f"Reply with ONLY the answer to their specific question in 1 sentence."
    )


# Create the agent
llm = ChatOpenAI(model="gpt-4o", api_key=os.getenv("OPENAI_API_KEY"))
tools = [listen, speak_text, clarification, check_silence]
react_agent = create_react_agent(llm, tools)


def dial_agent_node(state: AgentState) -> AgentState:
    """LangGraph node that runs the dial agent with STT/TTS tools."""
    global _speak_count, _listen_count
    _speak_count = 0
    _listen_count = 0
    name = state["name"]
    stage = state["stage"]
    messages = state["messages"]

    # Build context for the agent
    history = "\n".join([f'{m["role"]}: {m["content"]}' for m in messages])
    occupation = state.get("occupation", "")
    degree = state.get("degree", "")
    designation = state.get("designation", "")
    company = state.get("company", "")
    turn = state["turn_count"]

    prompt = DIAL_AGENT_PROMPT.format(name=name, stage=stage, designation=designation, company=company, degree=degree, occupation=occupation, history=history, turn=turn + 1)

    result = react_agent.invoke({"messages": [("human", prompt)]})

    # Extract what the agent spoke and what the user said from tool calls
    agent_parts = []
    user_said = ""
    for msg in result["messages"]:
        if hasattr(msg, "name") and msg.name == "speak_text":
            text = msg.content.replace("Spoke: ", "")
            # Skip guard error messages
            if text.startswith("ALREADY_SPOKE:"):
                continue
            agent_parts.append(text)
        if hasattr(msg, "name") and msg.name == "listen":
            text = msg.content
            if text.startswith("ERROR:") or text.startswith("ALREADY_LISTENED:"):
                continue
            user_said = text

    # Use only the first speak (the real one) since guard blocks duplicates
    agent_said = agent_parts[0] if agent_parts else ""
    state["messages"].append({"role": "agent", "content": agent_said})
    state["messages"].append({"role": "user", "content": user_said})
    state["turn_count"] += 1

    print(f"\n🗣️ Agent: {agent_said}")
    print(f"👤 User: {user_said}")

    return state


# --- Intent Decision Node ---
intent_llm = ChatOpenAI(model="gpt-4o", api_key=os.getenv("OPENAI_API_KEY"))

def intent_node(state: AgentState) -> AgentState:
    """Analyzes conversation to decide intent, whether to continue, and next question."""
    messages = state["messages"]
    history = "\n".join([f'{m["role"]}: {m["content"]}' for m in messages])

    prompt = INTENT_PROMPT.format(history=history, turn_count=state['turn_count'])

    response = intent_llm.invoke(prompt)
    content = response.content.strip()
    # Strip markdown code fences if present
    if content.startswith("```"):
        content = content.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        decision = json.loads(content)
    except json.JSONDecodeError:
        print(f"⚠️ Intent JSON parse failed: {content}")
        decision = {"intent": "undecided", "should_continue": True, "next_question": None, "next_action": "continue", "interest_score": 0.3}

    state["intent"] = decision.get("intent")
    state["interest_score"] = decision.get("interest_score")
    state["next_action"] = decision.get("next_action")
    state["is_active"] = decision.get("should_continue", False)

    print(f"\n🧠 Intent: {state['intent']} | Score: {state['interest_score']} | Continue: {state['is_active']} | Action: {state['next_action']}")

    return state


# --- Interested Node ---
def interested_node(state: AgentState) -> AgentState:
    """Provides course info when the lead is interested."""
    info_text = INTERESTED_TEXT.format(name=state['name'])

    # Push event BEFORE speaking so frontend shows it immediately
    push_event("speaking", {"text": info_text})
    state["messages"].append({"role": "agent", "content": info_text})

    tts = gTTS(text=info_text, lang="en")
    tts.save("output.mp3")
    os.system("afplay output.mp3")

    state["next_action"] = "send_link"
    state["stage"] = "converted"
    state["is_active"] = False

    print(f"\n📋 Course info shared with {state['name']}")
    print(info_text)

    return state


def should_continue(state: AgentState) -> str:
    """Routes based on intent and is_active flag."""
    score = state.get("interest_score", 0) or 0

    # If the intent node says stop (is_active=False), respect it
    if not state.get("is_active", True):
        # Interested user wants to wrap up → share course info first
        if state["intent"] == "interested":
            return "interested"
        return END

    if state["intent"] == "not_interested":
        return END
    if state["turn_count"] >= 8:
        return "wrap_up"
    if state["turn_count"] < 10:
        return "dial_agent"
    return END


def wrap_up_node(state: AgentState) -> AgentState:
    """Wraps up the call when the lead hasn't shown clear interest after many turns."""
    name = state["name"]
    wrap_text = WRAP_UP_TEXT.format(name=name)

    # Push event BEFORE speaking so frontend shows it immediately
    push_event("speaking", {"text": wrap_text})
    state["messages"].append({"role": "agent", "content": wrap_text})

    tts = gTTS(text=wrap_text, lang="en")
    tts.save("output.mp3")
    os.system("afplay output.mp3")

    state["next_action"] = "send_link"
    state["stage"] = "cold"
    state["is_active"] = False

    print(f"\n👋 Wrapping up call with {name}")

    return state


# --- Follow-Up Message Node ---
follow_up_llm = ChatOpenAI(model="gpt-4o", api_key=os.getenv("OPENAI_API_KEY"))

def follow_up_node(state: AgentState) -> AgentState:
    """Generates a personalized follow-up message after the call ends."""
    messages = state["messages"]
    history = "\n".join([f'{m["role"]}: {m["content"]}' for m in messages])
    score = state.get("interest_score", 0) or 0
    intent = state.get("intent", "undecided")
    name = state["name"]
    designation = state.get("designation", "")
    company = state.get("company", "")
    degree = state.get("degree", "")
    occupation = state.get("occupation", "")

    tone = FOLLOW_UP_TONE_INTERESTED if (intent == "interested" and score >= 0.6) else FOLLOW_UP_TONE_DEFAULT
    prompt = FOLLOW_UP_PROMPT.format(name=name, designation=designation, company=company, degree=degree, occupation=occupation, history=history, tone=tone, course_info_json=COURSE_INFO_JSON, registration_link=COURSE_INFO["registration_link"])

    response = follow_up_llm.invoke(prompt)
    message = response.content.strip()

    state["personalized_message"] = message
    state["messages"].append({"role": "system", "content": f"📩 Follow-up message generated:\n{message}"})
    push_event("follow_up_message", {"text": message})

    print(f"\n📩 Personalized follow-up for {name}:")
    print(message)

    return state


# --- Supabase Save Node ---


@tool
def save_to_supabase(state_json: str) -> str:
    """Saves the final call state to Supabase niat_leads_table."""
    from datetime import datetime, timezone

    state = json.loads(state_json)

    row = {
        "name": state.get("name") or "NA",
        "phone": state.get("phone") or "NA",
        "occupation": state.get("occupation") or "NA",
        "degree": state.get("degree") or "NA",
        "designation": state.get("designation") or "NA",
        "company": state.get("company") or "NA",
        "intent": state.get("intent") or "NA",
        "interest_score": state.get("interest_score") or 0,
        "turn_count": state.get("turn_count") or 0,
        "stage": state.get("stage") or "new",
        "next_action": state.get("next_action") or "none",
        "link_sent": state.get("next_action") == "send_link",
        "callback_required": state.get("next_action") == "schedule_callback",
        "follow_up_hours": state.get("follow_up_hours"),
        "messages": json.dumps(state.get("messages", [])),
        "personalized_message": state.get("personalized_message") or "NA",
        "objections": json.dumps(state.get("objections", [])),
        "call_ended_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        supabase_client.table("niat_leads_table").insert(row).execute()
        return f"✅ Saved lead {state.get('name')} to Supabase"
    except Exception as e:
        return f"❌ Supabase save failed: {e}"


def save_to_supabase_node(state: AgentState) -> AgentState:
    """Graph node that invokes the save_to_supabase tool."""
    result = save_to_supabase.invoke(json.dumps(state, default=str))

    print(f"\n{result}")
    push_event("supabase_saved" if "✅" in result else "supabase_error", {"message": result})

    return state


# Build the graph
graph = StateGraph(AgentState)
graph.add_node("dial_agent", dial_agent_node)
graph.add_node("intent", intent_node)
graph.add_node("interested", interested_node)
graph.add_node("wrap_up", wrap_up_node)
graph.add_node("follow_up", follow_up_node)
graph.add_node("save_to_supabase", save_to_supabase_node)

#edges
graph.add_edge(START, "dial_agent")
graph.add_edge("dial_agent", "intent")
graph.add_conditional_edges("intent", should_continue)
graph.add_edge("interested", "follow_up")
graph.add_edge("wrap_up", "follow_up")
graph.add_edge("follow_up", "save_to_supabase")
graph.add_edge("save_to_supabase", END)

app = graph.compile()

if __name__ == "__main__":
    initial_state: AgentState = {
        "name": "Gandharv",
        "phone": "+91-0000000000",
        "occupation": "Software Developer",
        "degree": "B.Tech in Computer Science",
        "designation": "Junior Developer",
        "company": "TCS",
        "messages": [],
        "intent": None,
        "interest_score": None,
        "objections": [],
        "next_action": None,
        "follow_up_hours": None,
        "personalized_message": None,
        "stage": "new",
        "turn_count": 0,
        "is_active": True,
    }

    result = app.invoke(initial_state)
    print("\n--- Final State ---")
    print(f"Turn count: {result['turn_count']}")
    print(f"Messages: {result['messages']}")
