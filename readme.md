<div align="center">

# 🧠 DialMind AI

### Agentic Outbound Lead Conversion System

*An AI-powered calling agent that automates outbound sales calls using voice, real-time intent classification, and personalized follow-ups — built with LangGraph, OpenAI, and Whisper.*

[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![LangGraph](https://img.shields.io/badge/LangGraph-State_Machine-blue)](https://github.com/langchain-ai/langgraph)
[![OpenAI](https://img.shields.io/badge/OpenAI-gpt--4o-412991?logo=openai)](https://openai.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-SSE_Streaming-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Supabase](https://img.shields.io/badge/Supabase-Postgres-3ECF8E?logo=supabase)](https://supabase.com)

</div>

---

## 🎯 What is DialMind AI?

DialMind AI is a fully autonomous outbound calling agent that:

1. **Calls a lead** and greets them by name
2. **Pitches a course** (NIAT AI Bootcamp) personalized to their background
3. **Listens and responds** in real-time using Speech-to-Text and Text-to-Speech
4. **Classifies intent** after every turn (interested / undecided / not interested)
5. **Generates a personalized follow-up message** based on the conversation
6. **Saves everything to Supabase** — lead data, conversation, intent, score, and follow-up

---

## 🏗️ Architecture

```
📋 Lead Form → 📞 FastAPI /chat → 🤖 LangGraph StateGraph
                                        │
                                   ┌─────┴─────┐
                                   │ Dial Agent │ (ReAct Agent, gpt-4o)
                                   │  ┌──────┐  │
                                   │  │Tools │  │
                                   │  │• speak│  │  ← gTTS + afplay
                                   │  │• listen│ │  ← Whisper STT
                                   │  │• clarify││  ← Course info lookup
                                   │  │• silence││  ← Audio energy check
                                   │  └──────┘  │
                                   └─────┬─────┘
                                         │
                                   🧠 Intent Node (gpt-4o)
                                    ╱        ╲
                            Interested    Wrap Up
                                 ╲        ╱
                              📩 Follow-Up Node (gpt-4o)
                                     │
                              💾 Save to Supabase
                                     │
                                 📴 Call Ended
```

> Full Mermaid diagram available in [`mermaid.mmd`](mermaid.mmd)

---

## ⚡ Tech Stack

| Layer | Technology |
|-------|-----------|
| **Agent Framework** | LangGraph `StateGraph` + LangChain ReAct Agent |
| **LLM** | OpenAI `gpt-4o` (calling, intent classification, follow-up generation) |
| **Speech-to-Text** | OpenAI Whisper (local, `base` model) |
| **Text-to-Speech** | Google TTS (`gTTS`) + `afplay` (macOS) |
| **Backend** | FastAPI with Server-Sent Events (SSE) streaming |
| **Frontend** | Vanilla HTML/CSS/JS with waveform animation |
| **Database** | Supabase (PostgreSQL) |
| **State Management** | Python `TypedDict` (`AgentState`) |

---

## 📂 Project Structure

```
DialMind-Ai/
├── dial_agent.py         # LangGraph agent, tools, nodes, graph definition
├── backend_api.py        # FastAPI server with SSE streaming
├── states.py             # AgentState TypedDict definition
├── system_prompts.py     # All prompts as string templates
├── schema.sql            # Supabase table schema
├── requirements.txt      # Python dependencies
├── mermaid.mmd           # Architecture diagram (Mermaid)
├── static/
│   └── index.html        # Frontend UI (chat + audio waveform + follow-up panel)
├── .env                  # API keys and config (not committed)
└── .gitignore
```

---

## 🚀 Getting Started

### Prerequisites

- Python 3.10+
- macOS (for `afplay` TTS playback) or modify TTS playback for your OS
- Microphone access
- OpenAI API key
- Supabase project (free tier works)

### 1. Clone & Install

```bash
git clone https://github.com/YOUR_USERNAME/DialMind-Ai.git
cd DialMind-Ai
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Set up Environment Variables

Create a `.env` file:

```env
OPENAI_API_KEY=sk-...
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_ANON_API_KEY=eyJ...

# Audio settings
RATE=16000
RECORD_SECONDS=5
MODEL_SIZE=base
WAIT_SECONDS=0
SILENCE_THRESHOLD=500
```

### 3. Set up Supabase

Run the SQL in [`schema.sql`](schema.sql) in your Supabase SQL Editor to create the `niat_leads_table`.

### 4. Run the Server

```bash
uvicorn backend_api:api --reload --port 8000
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

---

## ⚙️ How It Works

### The Call Flow

1. **Fill the lead form** on the web UI (name, phone, company, degree, etc.)
2. **Click "Start Call"** — the agent greets the lead and starts pitching
3. **The agent speaks** (TTS) → **records your response** (STT) → **analyzes intent** (LLM)
4. **Loop continues** until the lead is interested, not interested, or max turns reached
5. **Follow-up message** is generated and displayed on the UI
6. **All data is saved** to Supabase automatically

### Agent Tools (Hub & Spoke)

| Tool | Purpose |
|------|---------|
| `speak_text` | Converts agent response to speech via gTTS |
| `listen` | Records audio and transcribes via Whisper |
| `clarification` | Looks up course info to answer specific questions |
| `check_silence` | Detects if the user is silent to re-engage |

### Graph Nodes

| Node | Role |
|------|------|
| `dial_agent` | Main conversational loop — speak, listen, respond |
| `intent` | Classifies user intent after each turn |
| `interested` | Shares course highlights when user is interested |
| `wrap_up` | Gentle goodbye after 8+ turns with no clear interest |
| `follow_up` | Generates personalized follow-up message |
| `save_to_supabase` | Persists all call data to the database |

---

## 🖥️ Frontend Features

- 🌊 **Waveform animation** during speaking/listening
- 💬 **Real-time chat panel** with typewriter effect
- 📊 **Intent bar** showing live intent, score, and turn count
- 📩 **Follow-up panel** with rendered markdown and copy button
- 🎨 **Dark theme** with glassmorphism design
- 📱 **Responsive layout** — chat panel + audio panel side by side

---

## 📊 Data Stored in Supabase

Each call creates a row with:

| Field | Description |
|-------|-------------|
| `name`, `phone`, `company`, `degree` | Lead info |
| `intent` | interested / busy / not_interested / undecided |
| `interest_score` | 0.0 to 1.0 |
| `turn_count` | Number of conversation turns |
| `stage` | new / contacted / warm / cold / converted |
| `messages` | Full conversation log (JSONB) |
| `personalized_message` | AI-generated follow-up text |
| `next_action` | send_link / schedule_callback / none |
| `call_ended_at` | Timestamp |

---

## 🔮 Future Enhancements

- [ ] Twilio/VoIP integration for real phone calls
- [ ] Grafana/Streamlit analytics dashboard
- [ ] Batch calling from CSV upload
- [ ] Multi-language support
- [ ] Webhook for follow-up delivery (WhatsApp/Email)
- [ ] Agent memory across multiple calls to the same lead

---

## 📄 License

This project is for educational and demonstration purposes.
