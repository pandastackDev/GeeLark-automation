#!/usr/bin/env python3
"""
GeeLark Flow ID Finder - For All Accounts
Finds flow IDs for each configured GeeLark account.

Usage:
    python get_all_flow_ids.py
"""
import os
import requests
from dotenv import load_dotenv

load_dotenv()


def get_flows_for_account(account_num: int, auth_token: str, app_id: str):
    """Query flows for a specific account"""
    print(f"\n{'='*60}")
    print(f"Account {account_num}: {app_id}")
    print("=" * 60)
    
    url = "https://openapi.geelark.com/open/v1/task/flow/list"
    headers = {
        "Authorization": f"Bearer {auth_token}",
        "Content-Type": "application/json"
    }
    payload = {"page": 1, "pageSize": 100}
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        result = response.json()
        
        if result.get("code") == 0:
            data = result.get("data", {})
            items = data.get("items", [])
            total = data.get("total", len(items))
            
            print(f"✅ Found {total} flows")
            
            # Find follow-related flows
            follow_flows = []
            for item in items:
                title = item.get("title", "")
                flow_id = item.get("id")
                
                if "follow" in title.lower():
                    follow_flows.append(item)
                    print(f"\n🎯 FOLLOW FLOW FOUND:")
                    print(f"   Title: {title}")
                    print(f"   ID: {flow_id}")
            
            if follow_flows:
                best_flow = follow_flows[0]
                print(f"\n📋 Add to .env:")
                print(f"   GEELARK{account_num}_FLOW_ID={best_flow.get('id')}")
            else:
                print("\n⚠️ No follow flow found. Available flows:")
                for item in items[:10]:
                    print(f"   - {item.get('title')}: {item.get('id')}")
                if len(items) > 10:
                    print(f"   ... and {len(items) - 10} more")
        else:
            print(f"❌ Error: {result.get('msg')}")
    except Exception as e:
        print(f"❌ Request failed: {e}")


def main():
    print("\n" + "=" * 60)
    print("GeeLark Flow ID Finder - All Accounts")
    print("=" * 60)
    
    # Find all configured accounts
    for i in range(1, 10):
        auth_token = os.getenv(f"GEELARK{i}_AUTH_TOKEN")
        app_id = os.getenv(f"GEELARK{i}_APP_ID")
        
        if auth_token and app_id:
            get_flows_for_account(i, auth_token, app_id)
    
    print("\n" + "=" * 60)
    print("Done! Update .env with the flow IDs shown above.")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
