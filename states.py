from typing import TypedDict, List, Dict, Optional

class AgentState(TypedDict):
    # Lead info
    name: str
    phone: str
    occupation: Optional[str]
    degree: Optional[str]
    designation: Optional[str]
    company: Optional[str]

    # Conversation
    messages: List[Dict[str, str]]  # [{"role": "user", "content": "..."}]

    # Understanding
    intent: Optional[str]           # interested / busy / not_interested
    interest_score: Optional[float]
    objections: List[str]

    # Decision
    next_action: Optional[str]      # send_link / schedule_callback / drop
    follow_up_hours: Optional[int]

    # Lifecycle
    stage: str                     # new / contacted / warm / cold / converted

    # Follow-up
    personalized_message: Optional[str]

    # System
    turn_count: int
    is_active: bool