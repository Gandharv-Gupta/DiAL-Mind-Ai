-- Run this in Supabase SQL Editor

CREATE TABLE niat_leads_table (
    id BIGSERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT,
    occupation TEXT,
    degree TEXT,
    designation TEXT,
    company TEXT,

    -- Conversation
    intent TEXT,                    -- interested / busy / not_interested / undecided
    interest_score NUMERIC,        -- 0.0 to 1.0
    turn_count INT DEFAULT 0,
    stage TEXT DEFAULT 'new',      -- new / contacted / warm / cold / converted

    -- Actions
    next_action TEXT,              -- send_link / schedule_callback / drop / none
    link_sent BOOLEAN DEFAULT FALSE,
    callback_required BOOLEAN DEFAULT FALSE,
    callback_scheduled_at TIMESTAMPTZ,
    follow_up_hours INT,

    -- Conversation log
    messages JSONB DEFAULT '[]',
    personalized_message TEXT,
    objections JSONB DEFAULT '[]',

    -- Metadata
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    call_ended_at TIMESTAMPTZ
);

-- Auto-update updated_at on row changes
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_update_updated_at
    BEFORE UPDATE ON niat_leads_table
    FOR EACH ROW
    EXECUTE FUNCTION update_updated_at();
