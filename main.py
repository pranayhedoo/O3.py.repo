import os
import json
from datetime import datetime
from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import uvicorn
import requests
from dotenv import load_dotenv

# Import IRCTC integrationa
try:
    from irctc_api import get_trains_with_api_fallback, IRCTCAPIClient, ENHANCED_MOCK_TRAINS
    IRCTC_AVAILABLE = True
except ImportError:
    print("IRCTC API module not found, using basic mock data")
    IRCTC_AVAILABLE = False
    ENHANCED_MOCK_TRAINS = []

load_dotenv()  # Loads .env variables

app = FastAPI(
    title="Travel Booking API",
    description="A comprehensive travel booking system for hotels, flights, and trains",
    version="1.0.0"
)

# Global exception handler to catch unhandled exceptions and return JSON error responses
@app.exception_handler(Exception)
async def all_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": str(exc), "error_type": type(exc).__name__},
    )

# Enable CORS for all origins (adapt to your needs)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Data Storage Configuration ---
BOOKINGS_FILE = "bookings.json"
SEARCH_HISTORY_FILE = "search_history.json"
BOOKINGS_DATA_DIR = "booking_data"

# Create bookings data directory if it doesn't exist
if not os.path.exists(BOOKINGS_DATA_DIR):
    os.makedirs(BOOKINGS_DATA_DIR)

# --- Data Management Functions ---
def load_bookings():
    """Load bookings from JSON file"""
    try:
        if os.path.exists(BOOKINGS_FILE):
            with open(BOOKINGS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        print(f"Error loading bookings: {e}")
    return []

def save_bookings(bookings):
    """Save bookings to JSON file"""
    try:
        with open(BOOKINGS_FILE, 'w', encoding='utf-8') as f:
            json.dump(bookings, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"Error saving bookings: {e}")
        return False

def save_individual_booking(booking_data, filename):
    """Save individual booking to separate JSON file"""
    try:
        filepath = os.path.join(BOOKINGS_DATA_DIR, filename)
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(booking_data, f, indent=2, ensure_ascii=False)
        print(f"Individual booking saved to: {filepath}")
        return True
    except Exception as e:
        print(f"Error saving individual booking: {e}")
        return False

def load_search_history():
    """Load search history from JSON file"""
    try:
        if os.path.exists(SEARCH_HISTORY_FILE):
            with open(SEARCH_HISTORY_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception as e:
        print(f"Error loading search history: {e}")
    return []

def save_search_history(history):
    """Save search history to JSON file"""
    try:
        with open(SEARCH_HISTORY_FILE, 'w', encoding='utf-8') as f:
            json.dump(history, f, indent=2, ensure_ascii=False)
        return True
    except Exception as e:
        print(f"Error saving search history: {e}")
        return False

# --- Pydantic Models ---
class BookingIntent(BaseModel):
    destination: str
    start_date: str
    end_date: str
    budget: int
    travelers: int
    booking_type: str  # 'hotel', 'train', 'flight'
    from_city: Optional[str] = None  # For train/flight bookings
    candidate_name: Optional[str] = None  # New field for candidate name

class BookingConfirmation(BaseModel):
    booking_id: str
    hotel_id: Optional[str] = None
    hotel_name: Optional[str] = None
    item_id: Optional[str] = None
    item_name: Optional[str] = None
    destination: str
    start_date: str
    end_date: str
    budget: int
    travelers: int
    total_price: int
    booking_status: str = "confirmed"
    candidate_name: Optional[str] = None
    json_filename: Optional[str] = None
    booking_type: str = "hotel"

# --- Decision Engine ---
def score_option(option: Dict[str, Any], constraints: Dict[str, Any], booking_type: str) -> float:
    """Score booking options based on constraints and preferences"""
    score = 0
    
    # Price scoring
    if 'price' in option and 'budget' in constraints:
        if option['price'] > constraints['budget']:
            score -= (option['price'] - constraints['budget']) * 2
        else:
            score += (constraints['budget'] - option['price']) * 0.1
    
    # Rating scoring
    if 'rating' in option and 'min_rating' in constraints:
        if option['rating'] >= constraints['min_rating']:
            score += (option['rating'] - constraints['min_rating']) * 10
        else:
            score -= 50
    
    # Booking type specific scoring
    if booking_type == "hotel":
        if 'distance' in option and 'max_distance' in constraints:
            if option['distance'] <= constraints['max_distance']:
                score += (constraints['max_distance'] - option['distance']) * 5
            else:
                score -= 20
    
    elif booking_type == "flight":
        # For flights, shorter duration is better
        if 'duration' in option:
            try:
                duration_str = str(option['duration']).replace('h', '').replace('m', '').split()
                duration_hours = float(duration_str[0]) if duration_str else 3.0
                if duration_hours <= 3:  # Short flights get bonus
                    score += 30
                elif duration_hours <= 5:
                    score += 15
            except:
                pass  # Skip duration scoring if parsing fails
    
    elif booking_type == "train":
        # For trains, balance between price and comfort class
        if 'class' in option:
            class_name = str(option['class']).upper()
            if 'AC' in class_name:
                score += 20
            if '1-TIER' in class_name or '1AC' in class_name:
                score += 30
            elif '2-TIER' in class_name or '2AC' in class_name:
                score += 20
            elif '3-TIER' in class_name or '3AC' in class_name:
                score += 10
    
    return score

def choose_best_options(options: List[Dict[str, Any]], constraints: Dict[str, Any], booking_type: str) -> Dict[str, Any]:
    """Choose the best booking options based on scoring"""
    if not options:
        return {
            'best_option': None,
            'second_best': None,
            'all_scores': [],
            'justification': f"No {booking_type}s found"
        }
    
    scored = [{'option': opt, 'score': score_option(opt, constraints, booking_type)} for opt in options]
    scored_sorted = sorted(scored, key=lambda x: x['score'], reverse=True)
    
    best = scored_sorted[0] if scored_sorted else None
    second_best = scored_sorted[1] if len(scored_sorted) > 1 else None
    
    justification = f"No suitable {booking_type} found"
    if best and best['option']:
        price = best['option'].get('price', 'N/A')
        rating = best['option'].get('rating', 'N/A')
        justification = f"Chose {booking_type} with price ₹{price} and rating {rating}"
    
    return {
        'best_option': best['option'] if best else None,
        'second_best': second_best['option'] if second_best else None,
        'all_scores': scored_sorted,
        'justification': justification
    }

# --- Agent Logic ---
def process_booking_request(intent_data: dict):
    """Process booking request - can be extended with LLM integration"""
    return intent_data

# --- Mock Data ---
MOCK_HOTELS = [
    {"id": "H1", "name": "Hotel Paradise", "city": "Mumbai", "price": 4000, "rating": 4.5, "distance": 1.2, "type": "hotel"},
    {"id": "H2", "name": "City Inn", "city": "Mumbai", "price": 3000, "rating": 4.0, "distance": 2.5, "type": "hotel"},
    {"id": "H3", "name": "Luxury Stay", "city": "Delhi", "price": 6000, "rating": 4.8, "distance": 0.8, "type": "hotel"},
    {"id": "H4", "name": "Budget Hotel", "city": "Delhi", "price": 2500, "rating": 3.8, "distance": 3.5, "type": "hotel"},
    {"id": "H5", "name": "Grand Palace", "city": "Bangalore", "price": 5500, "rating": 4.7, "distance": 1.5, "type": "hotel"},
    {"id": "H6", "name": "Express Inn", "city": "Bangalore", "price": 3500, "rating": 4.2, "distance": 2.8, "type": "hotel"},
    {"id": "H7", "name": "Ocean View Resort", "city": "Goa", "price": 7000, "rating": 4.6, "distance": 0.5, "type": "hotel"},
    {"id": "H8", "name": "Mountain Lodge", "city": "Shimla", "price": 4500, "rating": 4.3, "distance": 2.0, "type": "hotel"},
    {"id": "H9", "name": "Heritage Hotel", "city": "Jaipur", "price": 5000, "rating": 4.4, "distance": 1.8, "type": "hotel"},
    {"id": "H10", "name": "Business Center", "city": "Pune", "price": 3800, "rating": 4.1, "distance": 2.2, "type": "hotel"},
    {"id": "H11", "name": "Seaside Resort", "city": "Chennai", "price": 6500, "rating": 4.5, "distance": 1.0, "type": "hotel"},
    {"id": "H12", "name": "Hill Station Inn", "city": "Manali", "price": 4200, "rating": 4.3, "distance": 1.5, "type": "hotel"},
    {"id": "H13", "name": "Royal Palace", "city": "Udaipur", "price": 8000, "rating": 4.8, "distance": 1.2, "type": "hotel"},
    {"id": "H14", "name": "Lake View Resort", "city": "Nainital", "price": 5200, "rating": 4.4, "distance": 0.8, "type": "hotel"},
    {"id": "H15", "name": "Beach Paradise", "city": "Goa", "price": 6800, "rating": 4.7, "distance": 0.3, "type": "hotel"},
    {"id": "H16", "name": "Metro Hotel", "city": "Hyderabad", "price": 4200, "rating": 4.2, "distance": 2.1, "type": "hotel"},
    {"id": "H17", "name": "Garden Resort", "city": "Ooty", "price": 4800, "rating": 4.5, "distance": 1.8, "type": "hotel"},
    {"id": "H18", "name": "City Plaza", "city": "Kolkata", "price": 3600, "rating": 4.0, "distance": 2.5, "type": "hotel"},
]

MOCK_FLIGHTS = [
    {"id": "F1", "airline": "Air India", "from": "Mumbai", "to": "Delhi", "price": 6500, "rating": 4.2, "duration": "2h 15m", "type": "flight"},
    {"id": "F2", "airline": "IndiGo", "from": "Mumbai", "to": "Delhi", "price": 5800, "rating": 4.4, "duration": "2h 10m", "type": "flight"},
    {"id": "F3", "airline": "SpiceJet", "from": "Mumbai", "to": "Bangalore", "price": 4500, "rating": 4.0, "duration": "1h 45m", "type": "flight"},
    {"id": "F4", "airline": "Vistara", "from": "Delhi", "to": "Bangalore", "price": 7200, "rating": 4.6, "duration": "2h 30m", "type": "flight"},
    {"id": "F5", "airline": "Air India", "from": "Delhi", "to": "Goa", "price": 8000, "rating": 4.3, "duration": "2h 45m", "type": "flight"},
    {"id": "F6", "airline": "IndiGo", "from": "Bangalore", "to": "Mumbai", "price": 4800, "rating": 4.5, "duration": "1h 50m", "type": "flight"},
    {"id": "F7", "airline": "GoAir", "from": "Pune", "to": "Delhi", "price": 5500, "rating": 3.9, "duration": "2h 20m", "type": "flight"},
    {"id": "F8", "airline": "Vistara", "from": "Jaipur", "to": "Mumbai", "price": 6800, "rating": 4.7, "duration": "2h 05m", "type": "flight"},
    {"id": "F9", "airline": "Air India", "from": "Chennai", "to": "Delhi", "price": 7500, "rating": 4.2, "duration": "2h 40m", "type": "flight"},
    {"id": "F10", "airline": "IndiGo", "from": "Mumbai", "to": "Goa", "price": 5200, "rating": 4.3, "duration": "1h 30m", "type": "flight"},
    {"id": "F11", "airline": "SpiceJet", "from": "Delhi", "to": "Chennai", "price": 7000, "rating": 4.1, "duration": "2h 35m", "type": "flight"},
    {"id": "F12", "airline": "Vistara", "from": "Bangalore", "to": "Hyderabad", "price": 3800, "rating": 4.4, "duration": "1h 15m", "type": "flight"},
    {"id": "F13", "airline": "IndiGo", "from": "Kolkata", "to": "Mumbai", "price": 6200, "rating": 4.2, "duration": "2h 50m", "type": "flight"},
    {"id": "F14", "airline": "Air India", "from": "Mumbai", "to": "Kolkata", "price": 6800, "rating": 4.0, "duration": "2h 45m", "type": "flight"},
    {"id": "F15", "airline": "GoAir", "from": "Chennai", "to": "Bangalore", "price": 3200, "rating": 4.1, "duration": "1h 10m", "type": "flight"},
]

MOCK_TRAINS = [
    {"id": "T1", "name": "Rajdhani Express", "from": "Mumbai", "to": "Delhi", "price": 2500, "rating": 4.3, "duration": "16h 30m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T2", "name": "Shatabdi Express", "from": "Mumbai", "to": "Pune", "price": 800, "rating": 4.5, "duration": "3h 15m", "class": "Chair Car", "type": "train"},
    {"id": "T3", "name": "Duronto Express", "from": "Delhi", "to": "Bangalore", "price": 3200, "rating": 4.2, "duration": "22h 45m", "class": "AC 2-Tier", "type": "train"},
    {"id": "T4", "name": "Garib Rath", "from": "Mumbai", "to": "Bangalore", "price": 1800, "rating": 4.0, "duration": "18h 20m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T5", "name": "Jan Shatabdi", "from": "Delhi", "to": "Jaipur", "price": 600, "rating": 4.1, "duration": "4h 30m", "class": "Chair Car", "type": "train"},
    {"id": "T6", "name": "Superfast Express", "from": "Bangalore", "to": "Goa", "price": 1200, "rating": 3.8, "duration": "12h 15m", "class": "Sleeper", "type": "train"},
    {"id": "T7", "name": "Intercity Express", "from": "Pune", "to": "Mumbai", "price": 300, "rating": 4.2, "duration": "3h 45m", "class": "Chair Car", "type": "train"},
    {"id": "T8", "name": "Mail Express", "from": "Jaipur", "to": "Delhi", "price": 450, "rating": 3.9, "duration": "5h 20m", "class": "Sleeper", "type": "train"},
    {"id": "T9", "name": "Chennai Express", "from": "Mumbai", "to": "Chennai", "price": 2200, "rating": 4.1, "duration": "20h 15m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T10", "name": "Howrah Express", "from": "Delhi", "to": "Kolkata", "price": 2800, "rating": 4.0, "duration": "18h 45m", "class": "AC 2-Tier", "type": "train"},
    {"id": "T11", "name": "Karnataka Express", "number": "12628", "from": "Bangalore", "to": "Delhi", "price": 3100, "rating": 4.4, "duration": "33h 20m", "class": "AC 2-Tier", "type": "train"},
    {"id": "T12", "name": "Tamil Nadu Express", "number": "12622", "from": "Chennai", "to": "Delhi", "price": 2900, "rating": 4.2, "duration": "28h 30m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T13", "name": "Goa Express", "number": "12779", "from": "Delhi", "to": "Goa", "price": 2600, "rating": 4.1, "duration": "26h 45m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T14", "name": "Hyderabad Express", "number": "12721", "from": "Delhi", "to": "Hyderabad", "price": 2400, "rating": 4.0, "duration": "24h 15m", "class": "AC 3-Tier", "type": "train"},
    {"id": "T15", "name": "Kolkata Mail", "number": "12841", "from": "Chennai", "to": "Kolkata", "price": 2100, "rating": 3.9, "duration": "26h 30m", "class": "AC 3-Tier", "type": "train"},
]

# --- Data Fetching Functions ---
def fetch_options_by_type(destination: str, booking_type: str, from_city: str = None, travel_date: str = None):
    """Fetch hotels, flights, or trains based on booking type"""
    MOCKAPI_BASE_URL = os.getenv("MOCKAPI_BASE_URL")
    
    # Special handling for trains with IRCTC API
    if booking_type == "train" and IRCTC_AVAILABLE and from_city and travel_date:
        print(f"Fetching trains from {from_city} to {destination} on {travel_date}")
        try:
            return get_trains_with_api_fallback(from_city, destination, travel_date)
        except Exception as e:
            print(f"Error fetching IRCTC data: {e}")
            # Fall back to mock data
    
    # Try MockAPI first for hotels and flights
    if MOCKAPI_BASE_URL:
        try:
            url = f"{MOCKAPI_BASE_URL}/{booking_type}s"  # hotels, flights, trains
            resp = requests.get(url, timeout=10)
            resp.raise_for_status()
            
            all_options = resp.json()
            if booking_type == "hotel":
                return [h for h in all_options if destination.lower() in h.get('city', '').lower()]
            elif booking_type == "flight":
                filtered = []
                for f in all_options:
                    if (destination.lower() in f.get('to', '').lower() and 
                        (not from_city or from_city.lower() in f.get('from', '').lower())):
                        filtered.append(f)
                return filtered
            elif booking_type == "train":
                filtered = []
                for t in all_options:
                    if (destination.lower() in t.get('to', '').lower() and 
                        (not from_city or from_city.lower() in t.get('from', '').lower())):
                        filtered.append(t)
                return filtered
                
        except requests.exceptions.RequestException as e:
            print(f"MockAPI request failed: {e}")
        except Exception as e:
            print(f"MockAPI error: {e}")
    
    # Fall back to mock data based on booking type
    if booking_type == "hotel":
        return [h for h in MOCK_HOTELS if destination.lower() in h['city'].lower()]
    elif booking_type == "flight":
        filtered = []
        for f in MOCK_FLIGHTS:
            if (destination.lower() in f.get('to', '').lower() and 
                (not from_city or from_city.lower() in f.get('from', '').lower())):
                filtered.append(f)
        return filtered
    elif booking_type == "train":
        # Use enhanced mock data if available
        if IRCTC_AVAILABLE and ENHANCED_MOCK_TRAINS:
            filtered = []
            for t in ENHANCED_MOCK_TRAINS:
                if (destination.lower() in t.get('name', '').lower() or 
                    destination.lower() in t.get('to', '').lower()):
                    if not from_city or from_city.lower() in t.get('from', '').lower():
                        filtered.append(t)
            return filtered[:10]  # Limit to 10 results
        else:
            filtered = []
            for t in MOCK_TRAINS:
                if (destination.lower() in t.get('to', '').lower() and 
                    (not from_city or from_city.lower() in t.get('from', '').lower())):
                    filtered.append(t)
            return filtered
    else:
        return []

# --- API Endpoints ---

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint - API health check"""
    return {
        "message": "Travel Booking API is running!",
        "status": "healthy",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "book_search": "/book",
            "book_confirm": "/book/confirm",
            "bookings": "/bookings",
            "search_history": "/search-history",
            "analytics": "/analytics"
        }
    }

@app.get("/health", tags=["Health"])
async def health_check():
    """Detailed health check endpoint"""
    return {
        "status": "healthy",
        "service": "booking-api",
        "timestamp": datetime.now().isoformat(),
        "data_directories": {
            "bookings_file": BOOKINGS_FILE,
            "search_history_file": SEARCH_HISTORY_FILE,
            "booking_data_dir": BOOKINGS_DATA_DIR
        },
        "integrations": {
            "irctc_available": IRCTC_AVAILABLE,
            "mock_api": bool(os.getenv("MOCKAPI_BASE_URL"))
        }
    }

# --- Test Booking Endpoint ---
@app.get("/book/test", tags=["Booking"])
async def test_booking():
    """Test endpoint for quick API testing"""
    test_intent = BookingIntent(
        destination="Mumbai",
        start_date="2025-08-25",
        end_date="2025-08-27",
        budget=5000,
        travelers=1,
        booking_type="hotel",
        candidate_name="Test User"
    )
    return await book_trip(test_intent)

# --- Main Booking Search Endpoint ---
@app.post("/book", tags=["Booking"])
async def book_trip(intent: BookingIntent):
    """Main booking search endpoint"""
    try:
        print(f"Received booking request: {intent.dict()}")
        
        # Save search to history
        search_history = load_search_history()
        search_record = {
            "timestamp": datetime.now().isoformat(),
            "candidate_name": intent.candidate_name,
            "destination": intent.destination,
            "start_date": intent.start_date,
            "end_date": intent.end_date,
            "budget": intent.budget,
            "travelers": intent.travelers,
            "booking_type": intent.booking_type,
            "from_city": intent.from_city
        }
        search_history.append(search_record)
        save_search_history(search_history)
        
        # Process booking request
        steps = process_booking_request(intent.dict())
        
        # Determine source city for train/flight bookings
        from_city = intent.from_city if intent.from_city else "Mumbai"  # Default source
        
        # Fetch options based on booking type
        options = fetch_options_by_type(
            destination=steps['destination'], 
            booking_type=steps['booking_type'],
            from_city=from_city if intent.booking_type in ["train", "flight"] else None,
            travel_date=intent.start_date
        )
        
        if not options:
            return {
                'best_option': None,
                'second_best': None,
                'all_scores': [],
                'justification': f"No {intent.booking_type}s found for destination: {intent.destination}" + 
                              (f" from {from_city}" if intent.booking_type in ["train", "flight"] else ""),
                'search_saved': True,
                'booking_type': intent.booking_type,
                'search_criteria': {
                    'destination': intent.destination,
                    'from_city': from_city if intent.booking_type in ["train", "flight"] else None,
                    'booking_type': intent.booking_type,
                    'budget': intent.budget
                }
            }
        
        # Normalize data types
        for option in options:
            try:
                option['price'] = int(float(option.get('price', 3000)))
                option['rating'] = float(option.get('rating', 4.0))
                if intent.booking_type == "hotel":
                    option['distance'] = float(option.get('distance', 2.0))
            except (ValueError, TypeError):
                option['price'] = 3000
                option['rating'] = 4.0
                if intent.booking_type == "hotel":
                    option['distance'] = 2.0
        
        # Set constraints
        constraints = {
            'budget': steps['budget'],
            'min_rating': 3.5,  # Lower minimum rating for better matches
            'max_distance': 5.0,  # Increased max distance
        }
        
        result = choose_best_options(options, constraints, intent.booking_type)
        result['search_saved'] = True
        result['booking_type'] = intent.booking_type
        result['total_options_found'] = len(options)
        result['search_criteria'] = {
            'destination': intent.destination,
            'from_city': from_city if intent.booking_type in ["train", "flight"] else None,
            'booking_type': intent.booking_type,
            'budget': intent.budget,
            'travelers': intent.travelers
        }
        
        print(f"Returning result with {len(options)} options found")
        return result
        
    except Exception as e:
        print(f"Error in book_trip: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- Confirm Booking Endpoint ---
@app.post("/book/confirm", tags=["Booking"])
async def confirm_booking(booking_data: dict):
    """Confirm and save booking"""
    try:
        # Generate unique booking ID
        booking_id = f"BK{datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Generate JSON filename if not provided
        candidate_name = booking_data.get("candidate_name", "unknown_candidate")
        booking_type = booking_data.get("booking_type", "hotel")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        if not booking_data.get("json_filename"):
            # Clean candidate name for filename
            clean_candidate = candidate_name.replace(' ', '_').replace('-', '_').lower()
            clean_candidate = ''.join(c for c in clean_candidate if c.isalnum() or c == '_')
            json_filename = f"{clean_candidate}_{booking_type}_{timestamp}.json"
        else:
            json_filename = booking_data.get("json_filename")
        
        # Create comprehensive booking record
        booking_record = {
            "booking_id": booking_id,
            "candidate_name": candidate_name,
            "json_filename": json_filename,
            "item_id": booking_data.get("item_id") or booking_data.get("hotel_id") or booking_data.get("id"),
            "item_name": booking_data.get("item_name") or booking_data.get("hotel_name") or booking_data.get("name"),
            "booking_type": booking_type,
            "destination": booking_data.get("destination"),
            "start_date": booking_data.get("start_date"),
            "end_date": booking_data.get("end_date"),
            "budget": booking_data.get("budget", 0),
            "travelers": booking_data.get("travelers", 1),
            "total_price": booking_data.get("total_price") or booking_data.get("price", 0),
            "booking_status": "confirmed",
            "booking_date": datetime.now().isoformat(),
            "customer_email": booking_data.get("customer_email", ""),
            "customer_phone": booking_data.get("customer_phone", ""),
            # Additional details based on booking type
            "details": {
                "airline": booking_data.get("airline"),
                "from": booking_data.get("from") or booking_data.get("from_city"),
                "to": booking_data.get("to") or booking_data.get("destination"),
                "duration": booking_data.get("duration"),
                "class": booking_data.get("class"),
                "distance": booking_data.get("distance"),
                "rating": booking_data.get("rating"),
                "city": booking_data.get("city")
            }
        }
        
        # Load existing bookings and add new one
        bookings = load_bookings()
        bookings.append(booking_record)
        
        # Save to main bookings file
        if save_bookings(bookings):
            # Also save individual booking to separate JSON file
            individual_booking_data = {
                "booking_record": booking_record,
                "booking_details": booking_data,
                "created_at": datetime.now().isoformat(),
                "booking_summary": {
                    "candidate": candidate_name,
                    "type": booking_type,
                    "destination": booking_data.get("destination"),
                    "total_amount": booking_record["total_price"],
                    "status": "confirmed",
                    "booking_id": booking_id
                }
            }
            
            save_individual_booking(individual_booking_data, json_filename)
            
            print(f"Booking {booking_id} saved successfully")
            return {
                "success": True,
                "booking_id": booking_id,
                "json_filename": json_filename,
                "message": "Booking confirmed successfully!",
                "booking_details": booking_record
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to save booking")
            
    except Exception as e:
        print(f"Error confirming booking: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# --- Get All Bookings ---
@app.get("/bookings", tags=["Booking Management"])
async def get_all_bookings():
    """Get all bookings with optional filtering"""
    try:
        bookings = load_bookings()
        return {
            "bookings": bookings,
            "total_bookings": len(bookings),
            "confirmed_bookings": len([b for b in bookings if b.get("booking_status") == "confirmed"]),
            "cancelled_bookings": len([b for b in bookings if b.get("booking_status") == "cancelled"])
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



# --- Get Specific Booking ---
@app.get("/bookings/{booking_id}", tags=["Booking Management"])
async def get_booking(booking_id: str):
    """Get specific booking by ID"""
    try:
        bookings = load_bookings()
        booking = next((b for b in bookings if b["booking_id"] == booking_id), None)
        
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
            
        return booking
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Get Individual Booking File ---
@app.get("/bookings/{booking_id}/file", tags=["Booking Management"])
async def get_booking_file(booking_id: str):
    """Get individual booking file data"""
    try:
        bookings = load_bookings()
        booking = next((b for b in bookings if b["booking_id"] == booking_id), None)
        
        if not booking:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        json_filename = booking.get("json_filename")
        if not json_filename:
            raise HTTPException(status_code=404, detail="JSON file not found for this booking")
        
        filepath = os.path.join(BOOKINGS_DATA_DIR, json_filename)
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="Booking file not found on disk")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            file_data = json.load(f)
        
        return {
            "booking_id": booking_id,
            "filename": json_filename,
            "file_data": file_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Search History ---
@app.get("/search-history", tags=["Analytics"])
async def get_search_history(limit: int = 50):
    """Get search history with optional limit"""
    try:
        history = load_search_history()
        limited_history = history[-limit:] if limit > 0 else history
        
        return {
            "search_history": limited_history,
            "total_searches": len(history),
            "returned_searches": len(limited_history)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Cancel Booking ---
@app.put("/bookings/{booking_id}/cancel", tags=["Booking Management"])
async def cancel_booking(booking_id: str):
    """Cancel a specific booking"""
    try:
        bookings = load_bookings()
        booking_index = next((i for i, b in enumerate(bookings) if b["booking_id"] == booking_id), None)
        
        if booking_index is None:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        if bookings[booking_index].get("booking_status") == "cancelled":
            return {
                "success": False,
                "message": f"Booking {booking_id} is already cancelled",
                "booking": bookings[booking_index]
            }
        
        bookings[booking_index]["booking_status"] = "cancelled"
        bookings[booking_index]["cancellation_date"] = datetime.now().isoformat()
        
        if save_bookings(bookings):
            # Also update the individual JSON file
            json_filename = bookings[booking_index].get("json_filename")
            if json_filename:
                filepath = os.path.join(BOOKINGS_DATA_DIR, json_filename)
                if os.path.exists(filepath):
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            file_data = json.load(f)
                        
                        file_data["booking_record"]["booking_status"] = "cancelled"
                        file_data["booking_record"]["cancellation_date"] = datetime.now().isoformat()
                        file_data["booking_summary"]["status"] = "cancelled"
                        
                        with open(filepath, 'w', encoding='utf-8') as f:
                            json.dump(file_data, f, indent=2, ensure_ascii=False)
                    except Exception as e:
                        print(f"Error updating individual booking file: {e}")
            
            return {
                "success": True,
                "message": f"Booking {booking_id} cancelled successfully",
                "booking": bookings[booking_index]
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to update booking")
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Analytics Endpoint ---
@app.get("/analytics", tags=["Analytics"])
async def get_analytics():
    """Get comprehensive booking analytics"""
    try:
        bookings = load_bookings()
        search_history = load_search_history()
        
        # Calculate analytics
        total_bookings = len(bookings)
        confirmed_bookings = [b for b in bookings if b.get("booking_status") == "confirmed"]
        cancelled_bookings = [b for b in bookings if b.get("booking_status") == "cancelled"]
        
        total_revenue = sum(b.get("total_price", 0) for b in confirmed_bookings)
        popular_destinations = {}
        top_candidates = {}
        booking_type_stats = {}
        monthly_bookings = {}
        
        for booking in bookings:
            # Destinations
            dest = booking.get("destination", "Unknown")
            popular_destinations[dest] = popular_destinations.get(dest, 0) + 1
            
            # Candidates
            candidate = booking.get("candidate_name", "Unknown")
            top_candidates[candidate] = top_candidates.get(candidate, 0) + 1
            
            # Booking types
            booking_type = booking.get("booking_type", "hotel")
            booking_type_stats[booking_type] = booking_type_stats.get(booking_type, 0) + 1
            
            # Monthly bookings
            try:
                booking_date = booking.get("booking_date", "")
                if booking_date:
                    month_key = booking_date[:7]  # YYYY-MM
                    monthly_bookings[month_key] = monthly_bookings.get(month_key, 0) + 1
            except:
                pass
        
        # Sort by popularity
        popular_destinations = dict(sorted(popular_destinations.items(), key=lambda x: x[1], reverse=True))
        top_candidates = dict(sorted(top_candidates.items(), key=lambda x: x[1], reverse=True))
        monthly_bookings = dict(sorted(monthly_bookings.items()))
        
        # Calculate conversion rate
        total_searches = len(search_history)
        conversion_rate = (total_bookings / max(total_searches, 1)) * 100
        
        return {
            "summary": {
                "total_bookings": total_bookings,
                "confirmed_bookings": len(confirmed_bookings),
                "cancelled_bookings": len(cancelled_bookings),
                "total_searches": total_searches,
                "conversion_rate": round(conversion_rate, 2),
                "total_revenue": total_revenue,
                "average_booking_value": round(total_revenue / max(len(confirmed_bookings), 1), 2)
            },
            "destinations": {
                "popular_destinations": popular_destinations,
                "total_unique_destinations": len(popular_destinations)
            },
            "candidates": {
                "top_candidates": top_candidates,
                "total_unique_candidates": len(top_candidates)
            },
            "booking_types": booking_type_stats,
            "trends": {
                "monthly_bookings": monthly_bookings
            },
            "files": {
                "booking_data_directory": BOOKINGS_DATA_DIR,
                "total_individual_files": len([f for f in os.listdir(BOOKINGS_DATA_DIR) if f.endswith('.json')]) if os.path.exists(BOOKINGS_DATA_DIR) else 0
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- List Individual Booking Files ---
@app.get("/bookings/files/list", tags=["File Management"])
async def list_booking_files():
    """List all individual booking files"""
    try:
        if not os.path.exists(BOOKINGS_DATA_DIR):
            return {"files": [], "total_files": 0}
        
        files = [f for f in os.listdir(BOOKINGS_DATA_DIR) if f.endswith('.json')]
        file_details = []
        
        for filename in files:
            filepath = os.path.join(BOOKINGS_DATA_DIR, filename)
            try:
                stat = os.stat(filepath)
                file_details.append({
                    "filename": filename,
                    "size": stat.st_size,
                    "size_kb": round(stat.st_size / 1024, 2),
                    "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
                    "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
                })
            except Exception as e:
                file_details.append({
                    "filename": filename,
                    "size": 0,
                    "size_kb": 0,
                    "created": "Unknown",
                    "modified": "Unknown",
                    "error": str(e)
                })
        
        # Sort by creation time (newest first)
        file_details.sort(key=lambda x: x.get('created', ''), reverse=True)
        
        return {
            "files": file_details,
            "total_files": len(files),
            "directory": BOOKINGS_DATA_DIR,
            "total_size_kb": sum(f.get('size_kb', 0) for f in file_details)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Get Individual File Content ---
@app.get("/bookings/files/{filename}", tags=["File Management"])
async def get_booking_file_by_name(filename: str):
    """Get individual booking file content by filename"""
    try:
        if not filename.endswith('.json'):
            raise HTTPException(status_code=400, detail="Invalid file format. Only JSON files are supported.")
        
        filepath = os.path.join(BOOKINGS_DATA_DIR, filename)
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="File not found")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            file_data = json.load(f)
        
        # Get file stats
        stat = os.stat(filepath)
        
        return {
            "filename": filename,
            "file_info": {
                "size": stat.st_size,
                "size_kb": round(stat.st_size / 1024, 2),
                "created": datetime.fromtimestamp(stat.st_ctime).isoformat(),
                "modified": datetime.fromtimestamp(stat.st_mtime).isoformat()
            },
            "file_data": file_data
        }
        
    except HTTPException:
        raise
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="Invalid JSON file format")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Delete Individual Booking File ---
@app.delete("/bookings/files/{filename}", tags=["File Management"])
async def delete_booking_file(filename: str):
    """Delete individual booking file"""
    try:
        if not filename.endswith('.json'):
            raise HTTPException(status_code=400, detail="Invalid file format. Only JSON files can be deleted.")
        
        filepath = os.path.join(BOOKINGS_DATA_DIR, filename)
        if not os.path.exists(filepath):
            raise HTTPException(status_code=404, detail="File not found")
        
        # Remove the file
        os.remove(filepath)
        
        return {
            "success": True,
            "message": f"File {filename} deleted successfully",
            "deleted_file": filename
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Booking Status Update ---
@app.put("/bookings/{booking_id}/status", tags=["Booking Management"])
async def update_booking_status(booking_id: str, new_status: str):
    """Update booking status"""
    try:
        valid_statuses = ["confirmed", "cancelled", "pending", "completed"]
        if new_status not in valid_statuses:
            raise HTTPException(status_code=400, detail=f"Invalid status. Must be one of: {valid_statuses}")
        
        bookings = load_bookings()
        booking_index = next((i for i, b in enumerate(bookings) if b["booking_id"] == booking_id), None)
        
        if booking_index is None:
            raise HTTPException(status_code=404, detail="Booking not found")
        
        old_status = bookings[booking_index].get("booking_status")
        bookings[booking_index]["booking_status"] = new_status
        bookings[booking_index]["status_updated_date"] = datetime.now().isoformat()
        
        if save_bookings(bookings):
            # Also update the individual JSON file
            json_filename = bookings[booking_index].get("json_filename")
            if json_filename:
                filepath = os.path.join(BOOKINGS_DATA_DIR, json_filename)
                if os.path.exists(filepath):
                    try:
                        with open(filepath, 'r', encoding='utf-8') as f:
                            file_data = json.load(f)
                        
                        file_data["booking_record"]["booking_status"] = new_status
                        file_data["booking_record"]["status_updated_date"] = datetime.now().isoformat()
                        file_data["booking_summary"]["status"] = new_status
                        
                        with open(filepath, 'w', encoding='utf-8') as f:
                            json.dump(file_data, f, indent=2, ensure_ascii=False)
                    except Exception as e:
                        print(f"Error updating individual booking file: {e}")
            
            return {
                "success": True,
                "message": f"Booking {booking_id} status updated from {old_status} to {new_status}",
                "booking": bookings[booking_index]
            }
        else:
            raise HTTPException(status_code=500, detail="Failed to update booking")
            
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Search Bookings ---
@app.get("/bookings/search/{query}", tags=["Booking Management"])
async def search_bookings(query: str):
    """Search bookings by candidate name, destination, or booking ID"""
    try:
        bookings = load_bookings()
        query_lower = query.lower()
        
        matching_bookings = []
        for booking in bookings:
            # Search in multiple fields
            search_fields = [
                booking.get("booking_id", ""),
                booking.get("candidate_name", ""),
                booking.get("destination", ""),
                booking.get("item_name", ""),
                booking.get("booking_type", "")
            ]
            
            if any(query_lower in str(field).lower() for field in search_fields):
                matching_bookings.append(booking)
        
        return {
            "query": query,
            "matching_bookings": matching_bookings,
            "total_matches": len(matching_bookings),
            "total_bookings": len(bookings)
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Export Data ---
@app.get("/export/bookings", tags=["Export"])
async def export_bookings():
    """Export all bookings data"""
    try:
        bookings = load_bookings()
        search_history = load_search_history()
        
        export_data = {
            "export_info": {
                "timestamp": datetime.now().isoformat(),
                "total_bookings": len(bookings),
                "total_searches": len(search_history)
            },
            "bookings": bookings,
            "search_history": search_history
        }
        
        return export_data
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Clear Data (Admin) ---
@app.delete("/admin/clear-data", tags=["Admin"])
async def clear_all_data(confirm: str = None):
    """Clear all data (use with caution)"""
    if confirm != "YES_DELETE_ALL":
        return {
            "message": "To confirm deletion, add ?confirm=YES_DELETE_ALL to the URL",
            "warning": "This will delete ALL booking data and search history!"
        }
    
    try:
        # Clear main files
        if os.path.exists(BOOKINGS_FILE):
            os.remove(BOOKINGS_FILE)
        if os.path.exists(SEARCH_HISTORY_FILE):
            os.remove(SEARCH_HISTORY_FILE)
        
        # Clear individual booking files
        if os.path.exists(BOOKINGS_DATA_DIR):
            import shutil
            shutil.rmtree(BOOKINGS_DATA_DIR)
            os.makedirs(BOOKINGS_DATA_DIR)
        
        return {
            "success": True,
            "message": "All data cleared successfully",
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# --- Run Server ---
if __name__ == "__main__":
    print("=" * 60)
    print("🚀 Starting Travel Booking API Server")
    print("=" * 60)
    print(f"📁 Data will be stored in: {os.path.abspath('.')}")
    print(f"📄 Bookings file: {BOOKINGS_FILE}")
    print(f"📄 Search history file: {SEARCH_HISTORY_FILE}")
    print(f"📁 Individual booking files directory: {BOOKINGS_DATA_DIR}")
    print(f"🔌 IRCTC integration: {'✅ Available' if IRCTC_AVAILABLE else '❌ Not available'}")
    print(f"🌐 MockAPI URL: {os.getenv('MOCKAPI_BASE_URL', '❌ Not configured')}")
    print("=" * 60)
    print("📝 Available endpoints:")
    print("   GET  / - API info")
    print("   GET  /health - Health check")
    print("   POST /book - Search bookings")
    print("   POST /book/confirm - Confirm booking")
    print("   GET  /bookings - List all bookings")
    print("   GET  /analytics - Booking analytics")
    print("   GET  /search-history - Search history")
    print("=" * 60)
    print("🌍 Server will be available at: http://localhost:8000")
    print("📚 API documentation at: http://localhost:8000/docs")
    print("=" * 60)
    
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)