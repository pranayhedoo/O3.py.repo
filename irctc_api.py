import requests
import json
from datetime import datetime, timedelta
import os
from typing import List, Dict, Any, Optional

class IRCTCAPIClient:
    """IRCTC API Client for train booking data"""
    
    def __init__(self):
        # IRCTC API endpoints
        self.base_url = "https://www.irctc.co.in/online/rest"
        self.api_key = os.getenv("IRCTC_API_KEY")
        
        # Enhanced station codes mapping
        self.station_codes = {
            "mumbai": "CSMT",
            "mumbai central": "BCT",
            "delhi": "NDLS",
            "new delhi": "NDLS",
            "bangalore": "SBC",
            "bengaluru": "SBC",
            "pune": "PUNE",
            "chennai": "MAS",
            "kolkata": "HWH",
            "hyderabad": "SC",
            "jaipur": "JP",
            "goa": "MAO",
            "madgaon": "MAO",
            "ahmedabad": "ADI",
            "lucknow": "LJN",
            "kochi": "ERS",
            "trivandrum": "TVC",
            "bhopal": "BPL",
            "indore": "INDB",
            "nagpur": "NGP",
            "surat": "ST",
            "vadodara": "BRC",
            "rajkot": "RJT",
            "jodhpur": "JU",
            "udaipur": "UDZ",
            "agra": "AGC",
            "kanpur": "CNB",
            "allahabad": "ALD",
            "varanasi": "BSB"
        }
        
        self.headers = {
            'Content-Type': 'application/json',
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'application/json'
        }

    def get_station_code(self, city_name: str) -> str:
        """Get IRCTC station code for a city"""
        city_lower = city_name.lower().strip()
        return self.station_codes.get(city_lower, city_lower.upper()[:4])

    def search_trains_between_stations(self, from_station: str, to_station: str, date: str) -> List[Dict]:
        """Search trains between two stations for a given date"""
        try:
            from_code = self.get_station_code(from_station)
            to_code = self.get_station_code(to_station)
            
            # Format: DD-MM-YYYY
            formatted_date = datetime.strptime(date, "%Y-%m-%d").strftime("%d-%m-%Y")
            
            endpoint = f"{self.base_url}/trainBtwnStnsList"
            payload = {
                "fromStn": from_code,
                "toStn": to_code,
                "journeyDate": formatted_date,
                "quota": "GN",
                "currentBooking": "false"
            }
            
            response = requests.post(
                endpoint,
                headers=self.headers,
                json=payload,
                timeout=15
            )
            
            if response.status_code == 200:
                data = response.json()
                return self.parse_train_data(data, from_station, to_station)
            else:
                print(f"IRCTC API error: {response.status_code}")
                return []
                
        except Exception as e:
            print(f"Error fetching IRCTC data: {e}")
            return []

    def parse_train_data(self, api_data: Dict, from_city: str, to_city: str) -> List[Dict]:
        """Parse IRCTC API response to standard format"""
        trains = []
        
        if 'trainBtwnStnsList' in api_data:
            for train in api_data['trainBtwnStnsList']:
                parsed_train = {
                    "id": f"T_{train.get('trainNumber', 'Unknown')}",
                    "name": train.get('trainName', 'Unknown'),
                    "number": train.get('trainNumber', 'Unknown'),
                    "from": from_city,
                    "to": to_city,
                    "from_code": train.get('fromStnCode', ''),
                    "to_code": train.get('toStnCode', ''),
                    "departure_time": train.get('departureTime', 'Unknown'),
                    "arrival_time": train.get('arrivalTime', 'Unknown'),
                    "duration": train.get('duration', 'Unknown'),
                    "available_classes": train.get('avlClasses', []),
                    "price": self.calculate_price(train),
                    "rating": 4.2,  # Default rating
                    "type": "train",
                    "run_days": train.get('runningDays', 'Unknown'),
                    "distance": train.get('distance', 'Unknown'),
                    "class": self.get_best_class(train.get('avlClasses', []))
                }
                trains.append(parsed_train)
        
        return trains

    def calculate_price(self, train_data: Dict) -> int:
        """Calculate approximate price based on class availability"""
        classes = train_data.get('avlClasses', [])
        base_price = 500
        
        if 'SL' in classes:  # Sleeper
            return base_price
        elif '3A' in classes:  # AC 3-Tier
            return base_price * 3
        elif '2A' in classes:  # AC 2-Tier
            return base_price * 4
        elif '1A' in classes:  # AC First Class
            return base_price * 8
        elif 'CC' in classes:  # Chair Car
            return base_price * 2
        else:
            return base_price

    def get_best_class(self, classes: List[str]) -> str:
        """Get the best available class"""
        if '1A' in classes:
            return 'AC First Class'
        elif '2A' in classes:
            return 'AC 2-Tier'
        elif '3A' in classes:
            return 'AC 3-Tier'
        elif 'CC' in classes:
            return 'Chair Car'
        elif 'SL' in classes:
            return 'Sleeper'
        else:
            return 'General'

# Alternative: RailwayAPI.in integration
class RailwayAPIClient:
    """Alternative Railway API client"""
    
    def __init__(self):
        self.base_url = "http://api.railwayapi.com/v2"
        self.api_key = os.getenv("RAILWAY_API_KEY")
        
    def search_trains(self, from_station: str, to_station: str, date: str) -> List[Dict]:
        """Search trains using Railway API"""
        
        if not self.api_key:
            print("Railway API key not found")
            return []
        
        # Clean the date format for the API
        clean_date = date.replace('-', '-')
        endpoint = f"{self.base_url}/between/source/{from_station}/dest/{to_station}/date/{clean_date}/apikey/{self.api_key}/"
        
        try:
            response = requests.get(endpoint, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                
                if data.get('response_code') == 200:
                    trains = []
                    for train in data.get('train', []):
                        parsed_train = {
                            "id": f"T_{train.get('number', 'Unknown')}",
                            "name": train.get('name', 'Unknown'),
                            "number": train.get('number', 'Unknown'),
                            "from": from_station,
                            "to": to_station,
                            "departure_time": train.get('src_departure_time', {}).get('time', ''),
                            "arrival_time": train.get('dest_arrival_time', {}).get('time', ''),
                            "duration": train.get('travel_time', ''),
                            "price": 1500,  # Default price
                            "rating": 4.1,
                            "type": "train",
                            "class": "AC 3-Tier",  # Default class
                            "run_days": train.get('days', [])
                        }
                        trains.append(parsed_train)
                    return trains
                else:
                    print(f"Railway API error: {data.get('error', 'Unknown error')}")
                    return []
            else:
                print(f"Railway API HTTP error: {response.status_code}")
                return []
                
        except Exception as e:
            print(f"Error fetching Railway API data: {e}")
            return []

# Enhanced mock train data with comprehensive routes
ENHANCED_MOCK_TRAINS = [
    # Mumbai to Delhi routes
    {"id": "T_12952", "name": "Mumbai Rajdhani Express", "number": "12952", "from": "Mumbai", "to": "Delhi", "price": 2850, "rating": 4.5, "duration": "16h 25m", "class": "AC 2-Tier", "type": "train", "departure_time": "17:00", "arrival_time": "09:25"},
    {"id": "T_12954", "name": "August Kranti Rajdhani Express", "number": "12954", "from": "Mumbai", "to": "Delhi", "price": 2650, "rating": 4.3, "duration": "15h 50m", "class": "AC 3-Tier", "type": "train", "departure_time": "17:35", "arrival_time": "09:25"},
    {"id": "T_11077", "name": "Jhelum Express", "number": "11077", "from": "Mumbai", "to": "Delhi", "price": 1200, "rating": 4.0, "duration": "19h 30m", "class": "Sleeper", "type": "train", "departure_time": "21:25", "arrival_time": "16:55"},
    
    # Bangalore to Delhi routes  
    {"id": "T_12628", "name": "Karnataka Express", "number": "12628", "from": "Bangalore", "to": "Delhi", "price": 3200, "rating": 4.4, "duration": "33h 20m", "class": "AC 2-Tier", "type": "train", "departure_time": "19:15", "arrival_time": "04:35"},
    {"id": "T_12649", "name": "Sampark Kranti Express", "number": "12649", "from": "Bangalore", "to": "Delhi", "price": 2800, "rating": 4.2, "duration": "34h 45m", "class": "AC 3-Tier", "type": "train", "departure_time": "11:30", "arrival_time": "22:15"},
    {"id": "T_22692", "name": "Bangalore Rajdhani Express", "number": "22692", "from": "Bangalore", "to": "Delhi", "price": 3500, "rating": 4.6, "duration": "32h 30m", "class": "AC 1-Tier", "type": "train", "departure_time": "20:00", "arrival_time": "04:30"},
    
    # Delhi to Bangalore routes
    {"id": "T_12627", "name": "Karnataka Express", "number": "12627", "from": "Delhi", "to": "Bangalore", "price": 3100, "rating": 4.4, "duration": "34h 40m", "class": "AC 2-Tier", "type": "train", "departure_time": "20:20", "arrival_time": "07:00"},
    {"id": "T_22691", "name": "Bangalore Rajdhani Express", "number": "22691", "from": "Delhi", "to": "Bangalore", "price": 3400, "rating": 4.6, "duration": "33h 10m", "class": "AC 1-Tier", "type": "train", "departure_time": "15:50", "arrival_time": "01:00"},
    
    # Delhi to Mumbai routes
    {"id": "T_12951", "name": "Mumbai Rajdhani Express", "number": "12951", "from": "Delhi", "to": "Mumbai", "price": 2750, "rating": 4.5, "duration": "15h 50m", "class": "AC 2-Tier", "type": "train", "departure_time": "16:30", "arrival_time": "08:20"},
    {"id": "T_12953", "name": "August Kranti Rajdhani Express", "number": "12953", "from": "Delhi", "to": "Mumbai", "price": 2550, "rating": 4.3, "duration": "16h 35m", "class": "AC 3-Tier", "type": "train", "departure_time": "17:00", "arrival_time": "09:35"},
    
    # Pune routes
    {"id": "T_11301", "name": "Udyan Express", "number": "11301", "from": "Mumbai", "to": "Bangalore", "price": 1800, "rating": 4.2, "duration": "24h 15m", "class": "AC 3-Tier", "type": "train", "departure_time": "08:05", "arrival_time": "08:20"},
    {"id": "T_16339", "name": "Nagarcoil Express", "number": "16339", "from": "Mumbai", "to": "Chennai", "price": 2200, "rating": 4.1, "duration": "21h 45m", "class": "AC 3-Tier", "type": "train", "departure_time": "11:40", "arrival_time": "09:25"},
    
    # Chennai routes
    {"id": "T_12640", "name": "Brindavan Express", "number": "12640", "from": "Bangalore", "to": "Chennai", "price": 800, "rating": 4.4, "duration": "4h 50m", "class": "Chair Car", "type": "train", "departure_time": "15:00", "arrival_time": "19:50"},
    {"id": "T_12008", "name": "Shatabdi Express", "number": "12008", "from": "Chennai", "to": "Bangalore", "price": 850, "rating": 4.5, "duration": "4h 45m", "class": "Chair Car", "type": "train", "departure_time": "06:00", "arrival_time": "10:45"},
    
    # Additional popular routes
    {"id": "T_19038", "name": "Avadh Express", "number": "19038", "from": "Delhi", "to": "Bangalore", "price": 1800, "rating": 4.0, "duration": "35h 20m", "class": "Sleeper", "type": "train", "departure_time": "14:25", "arrival_time": "01:45"},
    {"id": "T_12432", "name": "Trivandrum Rajdhani Express", "number": "12432", "from": "Delhi", "to": "Trivandrum", "price": 3800, "rating": 4.7, "duration": "42h 30m", "class": "AC 1-Tier", "type": "train", "departure_time": "11:45", "arrival_time": "06:15"},
]

def get_trains_with_api_fallback(from_city: str, to_city: str, date: str) -> List[Dict]:
    """
    Get trains with IRCTC API, falling back to Railway API, then enhanced mock data
    """
    print(f"Searching trains from {from_city} to {to_city} on {date}")
    
    # Try IRCTC API first
    irctc_client = IRCTCAPIClient()
    trains = irctc_client.search_trains_between_stations(from_city, to_city, date)
    
    if trains:
        print("Found trains from IRCTC API")
        return trains
    
    # Try Railway API as fallback
    railway_client = RailwayAPIClient()
    trains = railway_client.search_trains(from_city, to_city, date)
    
    if trains:
        print("Found trains from Railway API")
        return trains
    
    # Fall back to enhanced mock data
    print("Using enhanced mock train data")
    
    # Improved filtering logic
    filtered_trains = []
    from_city_lower = from_city.lower().strip()
    to_city_lower = to_city.lower().strip()
    
    for train in ENHANCED_MOCK_TRAINS:
        train_from = train.get('from', '').lower()
        train_to = train.get('to', '').lower()
        train_name = train.get('name', '').lower()
        
        # Match by exact city names or partial matches
        from_match = (from_city_lower in train_from or 
                     train_from in from_city_lower or
                     from_city_lower in train_name)
        
        to_match = (to_city_lower in train_to or 
                   train_to in to_city_lower or
                   to_city_lower in train_name)
        
        if from_match and to_match:
            # Update the from/to fields to match the search query
            train_copy = train.copy()
            train_copy['from'] = from_city
            train_copy['to'] = to_city
            filtered_trains.append(train_copy)
    
    # If no exact matches, try reverse direction
    if not filtered_trains:
        print(f"No direct routes found, checking reverse direction...")
        for train in ENHANCED_MOCK_TRAINS:
            train_from = train.get('from', '').lower()
            train_to = train.get('to', '').lower()
            
            # Check reverse direction
            from_match = (to_city_lower in train_from or train_from in to_city_lower)
            to_match = (from_city_lower in train_to or train_to in from_city_lower)
            
            if from_match and to_match:
                # Create reverse route with adjusted pricing
                train_copy = train.copy()
                train_copy['from'] = from_city
                train_copy['to'] = to_city
                train_copy['id'] = f"{train['id']}_REV"
                train_copy['name'] = f"{train['name']} (Return)"
                train_copy['price'] = int(train['price'] * 1.1)  # Slightly higher for return
                filtered_trains.append(train_copy)
    
    # If still no matches, provide some default options
    if not filtered_trains:
        print("No specific routes found, providing default options")
        default_trains = [
            {
                "id": "T_DEF_001",
                "name": f"{from_city} - {to_city} Express",
                "number": "12345",
                "from": from_city,
                "to": to_city,
                "price": 2000,
                "rating": 4.0,
                "duration": "18h 30m",
                "class": "AC 3-Tier",
                "type": "train",
                "departure_time": "20:00",
                "arrival_time": "14:30"
            },
            {
                "id": "T_DEF_002", 
                "name": f"{from_city} - {to_city} Mail",
                "number": "12346",
                "from": from_city,
                "to": to_city,
                "price": 1200,
                "rating": 3.8,
                "duration": "22h 45m",
                "class": "Sleeper",
                "type": "train",
                "departure_time": "15:30",
                "arrival_time": "14:15"
            }
        ]
        return default_trains
    
    print(f"Found {len(filtered_trains)} train(s) for {from_city} to {to_city}")
    return filtered_trains[:8]  # Return top 8 matches
