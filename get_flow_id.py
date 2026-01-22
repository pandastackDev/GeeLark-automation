"""
GeeLark Flow ID Finder
Uses the correct API: POST /task/flow/list
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()

AUTH_TOKEN = os.getenv("GEELARK1_AUTH_TOKEN")

print("=" * 60)
print("GeeLark Flow ID Finder")
print("=" * 60)

if not AUTH_TOKEN:
    print("❌ Missing GEELARK1_AUTH_TOKEN in .env")
    exit(1)

# Query task flows using correct endpoint
print("\n🔍 Querying task flows...")
url = "https://openapi.geelark.com/open/v1/task/flow/list"
headers = {
    "Authorization": f"Bearer {AUTH_TOKEN}",
    "Content-Type": "application/json"
}
payload = {
    "page": 1,
    "pageSize": 100
}

response = requests.post(url, headers=headers, json=payload, timeout=30)

print(f"   Status: {response.status_code}")

try:
    result = response.json()
    print(f"   Code: {result.get('code')}")
    print(f"   Message: {result.get('msg')}")
    
    if result.get("code") == 0:
        data = result.get("data", {})
        total = data.get("total", 0)
        items = data.get("items", [])
        
        print(f"\n✅ Found {total} task flows:\n")
        print("-" * 70)
        print(f"{'Flow ID':<25} {'Title':<35} {'Params'}")
        print("-" * 70)
        
        follow_flow = None
        for item in items:
            flow_id = item.get("id", "N/A")
            title = item.get("title", "N/A")
            params = item.get("params", [])
            params_str = ", ".join(params) if params else "(none)"
            
            print(f"{flow_id:<25} {title:<35} {params_str}")
            
            # Check if this is the Follow flow
            if "follow" in title.lower():
                follow_flow = item
                print(f"  ⬆️  THIS IS YOUR FOLLOW FLOW!")
        
        print("-" * 70)
        
        if follow_flow:
            print(f"\n🎯 FOUND YOUR FLOW:")
            print(f"   Title: {follow_flow.get('title')}")
            print(f"   Flow ID: {follow_flow.get('id')}")
            print(f"   Params: {follow_flow.get('params', [])}")
            print(f"\n📋 Add this to your .env file:")
            print(f"   GEELARK_FLOW_ID={follow_flow.get('id')}")
        else:
            print(f"\n⚠️ Could not auto-detect the Follow flow.")
            print(f"   Look at the list above and find your flow.")
            print(f"   Then add to .env: GEELARK_FLOW_ID=<your_flow_id>")
    else:
        print(f"\n❌ API Error: {result.get('msg')}")
        
except Exception as e:
    print(f"\n❌ Error parsing response: {e}")
    print(f"   Raw response: {response.text[:500]}")

print("\n" + "=" * 60)