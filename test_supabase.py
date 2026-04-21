import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_ANON_API_KEY")

print(f"URL: {url}")
print(f"Key: {key[:20]}..." if key else "Key: None")

client = create_client(url, key)

# Test: fetch rows from niat_leads_table
try:
    result = client.table("niat_leads_table").select("*").limit(5).execute()
    print(f"\n✅ Connected! Rows found: {len(result.data)}")
    for row in result.data:
        print(f"  - {row.get('name')} | {row.get('intent')} | {row.get('stage')}")
except Exception as e:
    print(f"\n❌ Failed: {e}")
