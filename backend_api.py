import json
import threading
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
from dial_agent import app as dial_graph, event_queue, push_event
import dial_agent
from states import AgentState

api = FastAPI(title="DialMind AI", version="1.0.0")

# Serve frontend
api.mount("/static", StaticFiles(directory="static"), name="static")


@api.get("/")
async def index():
    return FileResponse("static/index.html")


class LeadRequest(BaseModel):
    lead_id: int = 1
    name: str = "Gandharv"
    phone: str = "+91-0000000000"
    occupation: Optional[str] = "Software Developer"
    degree: Optional[str] = "B.Tech in Computer Science"
    designation: Optional[str] = "Junior Developer"
    company: Optional[str] = "TCS"


@api.post("/stop")
async def stop_call():
    """Signals the running call to stop."""
    dial_agent.stop_flag = True
    return {"status": "stopping"}


# Only one call at a time
_call_lock = threading.Lock()


@api.post("/chat")
async def chat(lead: LeadRequest):
    """Streams the graph execution events as Server-Sent Events (SSE)."""
    if not _call_lock.acquire(blocking=False):
        return {"error": "A call is already in progress. Please wait."}

    dial_agent.stop_flag = False
    # Drain any leftover events from a previous call
    while not event_queue.empty():
        event_queue.get_nowait()

    initial_state: AgentState = {
        "lead_id": lead.lead_id,
        "name": lead.name,
        "phone": lead.phone,
        "occupation": lead.occupation,
        "degree": lead.degree,
        "designation": lead.designation,
        "company": lead.company,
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

    def event_stream():
        graph_done = threading.Event()
        final_result = [None]

        def run_graph():
            try:
                for event in dial_graph.stream(initial_state, stream_mode="updates"):
                    if dial_agent.stop_flag:
                        break
                    final_result[0] = event
                    # Flush any tool events that happened during this node
                    while not event_queue.empty():
                        pass  # drained below in main loop
                    push_event("node_update", event)
            finally:
                graph_done.set()

        t = threading.Thread(target=run_graph, daemon=True)
        t.start()

        while not graph_done.is_set() or not event_queue.empty():
            try:
                evt = event_queue.get(timeout=0.2)
            except Exception:
                continue

            if evt["type"] == "node_update":
                # This is a graph node completing
                for node_name, node_output in evt["data"].items():
                    msgs = node_output.get("messages", [])

                    payload = {
                        "event": "node",
                        "node": node_name,
                        "turn_count": node_output.get("turn_count"),
                        "intent": node_output.get("intent"),
                        "interest_score": node_output.get("interest_score"),
                        "is_active": node_output.get("is_active"),
                        "stage": node_output.get("stage"),
                        "messages": msgs if msgs else None,
                    }
                    payload = {k: v for k, v in payload.items() if v is not None}
                    print(f"📡 SSE node={node_name} msgs={len(msgs)}")
                    yield f"data: {json.dumps(payload)}\n\n"
            else:
                # Tool event (listening, speaking, recording_done)
                payload = {"event": evt["type"]}
                if evt.get("data"):
                    payload.update(evt["data"])
                yield f"data: {json.dumps(payload)}\n\n"

        yield "data: [DONE]\n\n"
        _call_lock.release()

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@api.get("/health")
async def health():
    return {"status": "ok"}
