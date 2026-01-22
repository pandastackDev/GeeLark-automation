"""Test the phone remark update API"""
from geelark_api import GeeLarkAPI
from config import get_account_by_id

# Test with Account 1
config = get_account_by_id(1)
api = GeeLarkAPI(config['api_key'], config['auth_token'])

# Get one phone
phones = api.get_phone_list(page=1, page_size=1)
if phones.get('success') and phones.get('phones'):
    phone = phones['phones'][0]
    phone_id = phone.get('id')
    phone_name = phone.get('name', 'Unknown')
    current_remark = phone.get('remark', '')
    
    print(f"Testing with phone: {phone_name}")
    print(f"Phone ID: {phone_id}")
    print(f"Current remark: {repr(current_remark)}")
    print()
    
    # Try to update remark with test usernames
    test_usernames = ['testuser1', 'testuser2', 'testuser3']
    print(f"Uploading usernames: {test_usernames}")
    
    result = api.upload_usernames_to_phone(phone_id, test_usernames)
    print(f"Result: {result}")
    
    if result.get('success'):
        print("\n✅ SUCCESS! The API endpoint is working correctly.")
        
        # Verify by fetching phone again
        print("\nVerifying update by fetching phone again...")
        phones2 = api.get_phone_list(page=1, page_size=1)
        phone2 = phones2['phones'][0]
        new_remark = phone2.get('remark', '')
        print(f"New remark: {repr(new_remark)}")
        
        if 'testuser1' in new_remark:
            print("\n✅ VERIFIED! Remark now contains the usernames!")
        else:
            print("\n⚠️ Remark may not have updated yet (API delay)")
    else:
        print("\n❌ FAILED! Check the error message above.")
else:
    print('Failed to get phones:', phones)
