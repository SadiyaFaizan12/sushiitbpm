import requests

def fetch_npi_realtime(npi_number):
    """
    Connects to the CMS NPPES API to fetch real-time provider data.
    Source: https://npiregistry.cms.hhs.gov/api/
    """
    # The official public API endpoint (No API Key required for basic use)
    url = "https://npiregistry.cms.hhs.gov/api/"
    
    params = {
        'number': npi_number,
        'version': '2.1'  # Current API version
    }
    
    try:
        response = requests.get(url, params=params, timeout=5)
        response.raise_for_status()
        data = response.json()
        
        # Check if any provider was found
        if data.get('result_count', 0) > 0:
            provider = data['results'][0]
            
            # Extract useful details for validation
            basic_info = provider.get('basic', {})
            addresses = provider.get('addresses', [])
            
            # Get the primary practice address
            practice_addr = next((addr for addr in addresses 
                                if addr.get('address_purpose') == 'LOCATION'), {})
            
            return {
                "found": True,
                "first_name": basic_info.get('first_name', ''),
                "last_name": basic_info.get('last_name', ''),
                "org_name": basic_info.get('organization_name', ''), # For hospitals/clinics
                "status": basic_info.get('status', 'Unknown'), # Active/Inactive
                "address_city": practice_addr.get('city', ''),
                "address_state": practice_addr.get('state', '')
            }
            
    except Exception as e:
        print(f"API Connection Error: {e}")
        return {"found": False, "error": "API Error"}

    return {"found": False, "error": "NPI Not Found"}