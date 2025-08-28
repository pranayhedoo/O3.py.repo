import requests
import json
from datetime import datetime
import streamlit as st

st.set_page_config(layout="wide", page_title="One Touch Booking Demo")

# Backend URL configuration
BACKEND_URL = "http://127.0.0.1:8000"

# --- Check Backend Connection ---
def check_backend_connection():
    try:
        response = requests.get(f"{BACKEND_URL}/health", timeout=5)
        return response.status_code == 200
    except:
        return False

# --- Page Navigation ---
st.sidebar.title("Navigation")
page = st.sidebar.selectbox("Choose a page", [
    "🏨 Search Hotels", 
    "📋 My Bookings", 
    "📊 Analytics", 
    "🔍 Search History",
    "👤 Candidate Management"  # New page for candidate management
])

st.title("One Touch Bookings (Demo)")
st.markdown("This PoC autonomously books hotels using AI and external web sources.")

# Display connection status
if check_backend_connection():
    st.success("✅ Backend is connected and running")
else:
    st.error("❌ Backend is not reachable. Make sure FastAPI server is running on port 8000")
    st.info("Run: `python main.py` in your terminal to start the backend")

# --- SEARCH HOTELS PAGE ---
if page == "🏨 Search Hotels":
    st.header("🏨 Search & Book Hotels")
    
    # --- Booking Form ---
    with st.form("booking_form"):
        st.subheader("Enter Booking Details")
        
        col1, col2 = st.columns(2)
        with col1:
            destination = st.text_input(
                "Destination (city)", 
                placeholder="e.g., Mumbai, Delhi, Bangalore, Goa, Shimla",
                help="Enter the city name where you want to book a hotel"
            )
        with col2:
            # NEW: Candidate selection
            candidate_name = st.text_input(
                "Candidate Name", 
                placeholder="e.g., John Doe, Jane Smith",
                help="Enter the name of the person for whom this booking is made"
            )
        
        col2, col3 = st.columns(2)
        with col2:
            booking_type = st.selectbox("Booking type", ['hotel', 'train', 'flight'])
        with col3:
            # Show "From City" only for train and flight bookings
            if booking_type in ['train', 'flight']:
                from_city = st.text_input(
                    "From City", 
                    value="Mumbai",
                    placeholder="e.g., Mumbai, Delhi, Bangalore",
                    help="Starting point for your journey"
                )
            else:
                from_city = None
        
        col3, col4 = st.columns(2)
        with col3:
            start_date = st.date_input("Start date")
        with col4:
            end_date = st.date_input("End date")
        
        col5, col6 = st.columns(2)
        with col5:
            budget = st.number_input("Budget (INR)", min_value=1000, max_value=50000, value=5000)
        with col6:
            travelers = st.number_input("Number of travelers", min_value=1, value=1)
        
        submitted = st.form_submit_button("🔍 Find Hotels", use_container_width=True)

    if submitted:
        # Validation
        if not destination.strip():
            st.error("Please enter a destination")
            st.stop()
        
        if not candidate_name.strip():
            st.error("Please enter candidate name")
            st.stop()
        
        if start_date >= end_date:
            st.error("End date must be after start date")
            st.stop()
        
        with st.spinner("🔍 Searching for the best options..."):
            payload = {
                "destination": destination.strip(),
                "start_date": str(start_date),
                "end_date": str(end_date),
                "budget": int(budget),
                "travelers": int(travelers),
                "booking_type": booking_type,
                "from_city": from_city if from_city else None,
                "candidate_name": candidate_name.strip()  # NEW: Include candidate name
            }
            
            try:
                response = requests.post(
                    f"{BACKEND_URL}/book", 
                    json=payload,
                    timeout=30,
                    headers={"Content-Type": "application/json"}
                )
                
                if response.status_code == 200:
                    result = response.json()
                    booking_type = result.get("booking_type", "hotel")
                    
                    st.success(f"🎉 {booking_type.title()} Search Results for {candidate_name}!")
                    
                    # Best Option
                    if result.get("best_option"):
                        st.write("### 🏆 Best Option")
                        best = result["best_option"]
                        
                        # Display different info based on booking type
                        if booking_type == "hotel":
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                st.metric("Hotel", best.get("name", "N/A"))
                            with col2:
                                st.metric("Price", f"₹{best.get('price', 'N/A')}")
                            with col3:
                                st.metric("Rating", f"{best.get('rating', 'N/A')}⭐")
                            with col4:
                                st.metric("Distance", f"{best.get('distance', 'N/A')} km")
                                
                        elif booking_type == "flight":
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                st.metric("Airline", best.get("airline", "N/A"))
                            with col2:
                                st.metric("Price", f"₹{best.get('price', 'N/A')}")
                            with col3:
                                st.metric("Rating", f"{best.get('rating', 'N/A')}⭐")
                            with col4:
                                st.metric("Duration", best.get("duration", "N/A"))
                            
                            st.write(f"**Route:** {best.get('from', 'N/A')} → {best.get('to', 'N/A')}")
                            
                        elif booking_type == "train":
                            col1, col2, col3, col4 = st.columns(4)
                            with col1:
                                st.metric("Train", best.get("name", "N/A"))
                            with col2:
                                st.metric("Price", f"₹{best.get('price', 'N/A')}")
                            with col3:
                                st.metric("Rating", f"{best.get('rating', 'N/A')}⭐")
                            with col4:
                                st.metric("Class", best.get("class", "N/A"))
                            
                            st.write(f"**Route:** {best.get('from', 'N/A')} → {best.get('to', 'N/A')}")
                            st.write(f"**Duration:** {best.get('duration', 'N/A')}")
                        
                        # Show candidate name
                        st.info(f"👤 **Booking for:** {candidate_name}")
                        
                        # Booking confirmation
                        book_button_text = f"✅ Book This {booking_type.title()}"
                        if st.button(book_button_text, key="book_best"):
                            booking_data = {
                                "item_id": best.get("id"),
                                "item_name": best.get("name") or best.get("airline"),
                                "booking_type": booking_type,
                                "destination": destination,
                                "start_date": str(start_date),
                                "end_date": str(end_date),
                                "budget": budget,
                                "travelers": travelers,
                                "total_price": best.get("price") * travelers,
                                "customer_email": "demo@example.com",
                                "customer_phone": "+91-9999999999",
                                "candidate_name": candidate_name,  # NEW: Include candidate name
                                # Additional details
                                "airline": best.get("airline"),
                                "from": best.get("from"),
                                "to": best.get("to"),
                                "duration": best.get("duration"),
                                "class": best.get("class"),
                                "distance": best.get("distance")
                            }
                            
                            confirm_response = requests.post(
                                f"{BACKEND_URL}/book/confirm",
                                json=booking_data
                            )
                            
                            if confirm_response.status_code == 200:
                                booking_result = confirm_response.json()
                                st.success(f"🎉 {booking_type.title()} Booking Confirmed for {candidate_name}! Booking ID: {booking_result['booking_id']}")
                                
                                # Show JSON file information
                                json_filename = f"{booking_result['booking_id']}_booking.json"
                                st.info(f"📄 **Booking saved to:** `{json_filename}`")
                                
                                st.balloons()
                            else:
                                st.error("Booking failed. Please try again.")
                    
                    # Second Best Option
                    if result.get("second_best"):
                        st.write("### 🥈 Alternative Option")
                        second = result["second_best"]
                        
                        col1, col2, col3, col4 = st.columns(4)
                        with col1:
                            st.metric("Hotel", second.get("name", "N/A"))
                        with col2:
                            st.metric("Price", f"₹{second.get('price', 'N/A')}")
                        with col3:
                            st.metric("Rating", f"{second.get('rating', 'N/A')}⭐")
                        with col4:
                            st.metric("Distance", f"{second.get('distance', 'N/A')} km")
                        
                        # Booking confirmation for second best
                        if st.button("✅ Book This Hotel", key="book_second"):
                            booking_data = {
                                "hotel_id": second.get("id"),
                                "hotel_name": second.get("name"),
                                "destination": destination,
                                "start_date": str(start_date),
                                "end_date": str(end_date),
                                "budget": budget,
                                "travelers": travelers,
                                "total_price": second.get("price") * travelers,
                                "customer_email": "demo@example.com",
                                "customer_phone": "+91-9999999999",
                                "candidate_name": candidate_name  # NEW: Include candidate name
                            }
                            
                            confirm_response = requests.post(
                                f"{BACKEND_URL}/book/confirm",
                                json=booking_data
                            )
                            
                            if confirm_response.status_code == 200:
                                booking_result = confirm_response.json()
                                st.success(f"🎉 Booking Confirmed for {candidate_name}! Booking ID: {booking_result['booking_id']}")
                                
                                # Show JSON file information
                                json_filename = f"{booking_result['booking_id']}_booking.json"
                                st.info(f"📄 **Booking saved to:** `{json_filename}`")
                                
                                st.balloons()
                            else:
                                st.error("Booking failed. Please try again.")
                    
                    # Justification
                    if result.get("justification"):
                        st.info(f"**Decision Logic:** {result['justification']}")
                    
                    # Show all options in expander
                    if result.get("all_scores"):
                        with st.expander("View All Available Hotels"):
                            for i, scored_option in enumerate(result["all_scores"], 1):
                                option = scored_option["option"]
                                score = scored_option["score"]
                                st.write(f"**{i}. {option.get('name', 'N/A')}** - Score: {score:.1f}")
                                st.write(f"   Price: ₹{option.get('price', 'N/A')} | Rating: {option.get('rating', 'N/A')}⭐ | Distance: {option.get('distance', 'N/A')}km")
                                st.write("---")
                
                else:
                    st.error(f"Search failed with status code: {response.status_code}")
                    st.write("Response content:", response.text)
                    
            except requests.exceptions.ConnectionError:
                st.error("❌ Cannot connect to backend server")
                st.info("Make sure your FastAPI server is running: `python main.py`")
                
            except Exception as e:
                st.error(f"Unexpected error: {str(e)}")

# --- MY BOOKINGS PAGE ---
elif page == "📋 My Bookings":
    st.header("📋 My Bookings")
    
    try:
        response = requests.get(f"{BACKEND_URL}/bookings")
        if response.status_code == 200:
            data = response.json()
            bookings = data.get("bookings", [])
            
            if bookings:
                st.success(f"Found {len(bookings)} booking(s)")
                
                for booking in reversed(bookings):  # Show latest first
                    candidate_name = booking.get('candidate_name', 'Unknown')
                    item_name = booking.get('hotel_name') or booking.get('item_name', 'N/A')
                    
                    with st.expander(f"👤 {candidate_name} - {item_name} - {booking.get('booking_id')}"):
                        col1, col2 = st.columns(2)
                        
                        with col1:
                            st.write(f"**Booking ID:** {booking.get('booking_id')}")
                            st.write(f"**Candidate:** {candidate_name}")  # NEW: Show candidate name
                            st.write(f"**{booking.get('booking_type', 'hotel').title()}:** {item_name}")
                            st.write(f"**Destination:** {booking.get('destination')}")
                            st.write(f"**Dates:** {booking.get('start_date')} to {booking.get('end_date')}")
                        
                        with col2:
                            st.write(f"**Status:** {booking.get('booking_status').title()}")
                            st.write(f"**Travelers:** {booking.get('travelers')}")
                            st.write(f"**Total Price:** ₹{booking.get('total_price')}")
                            st.write(f"**Booked on:** {booking.get('booking_date', '').split('T')[0]}")
                            
                            # NEW: Show JSON file name
                            json_filename = f"{booking.get('booking_id')}_booking.json"
                            st.write(f"**JSON File:** `{json_filename}`")
                        
                        # Cancel booking option
                        if booking.get('booking_status') == 'confirmed':
                            if st.button(f"❌ Cancel Booking", key=f"cancel_{booking.get('booking_id')}"):
                                cancel_response = requests.put(f"{BACKEND_URL}/bookings/{booking.get('booking_id')}/cancel")
                                if cancel_response.status_code == 200:
                                    st.success("Booking cancelled successfully!")
                                    st.experimental_rerun()
                                else:
                                    st.error("Failed to cancel booking")
            else:
                st.info("No bookings found. Make your first booking in the 'Search Hotels' section!")
        else:
            st.error("Failed to load bookings")
    except:
        st.error("Could not connect to booking service")

# --- ANALYTICS PAGE ---
elif page == "📊 Analytics":
    st.header("📊 Booking Analytics")
    
    try:
        response = requests.get(f"{BACKEND_URL}/analytics")
        if response.status_code == 200:
            analytics = response.json()
            
            # Key Metrics
            col1, col2, col3, col4 = st.columns(4)
            
            with col1:
                st.metric(
                    label="Total Bookings",
                    value=analytics.get("total_bookings", 0)
                )
            
            with col2:
                st.metric(
                    label="Total Searches",
                    value=analytics.get("total_searches", 0)
                )
            
            with col3:
                st.metric(
                    label="Total Revenue",
                    value=f"₹{analytics.get('total_revenue', 0):,.0f}"
                )
            
            with col4:
                st.metric(
                    label="Avg Booking Value",
                    value=f"₹{analytics.get('average_booking_value', 0):,.0f}"
                )
            
            # Popular Destinations
            st.subheader("🌍 Popular Destinations")
            destinations = analytics.get("popular_destinations", {})
            if destinations:
                for dest, count in destinations.items():
                    st.write(f"**{dest}:** {count} booking(s)")
            else:
                st.info("No destination data available yet")
                
            # NEW: Popular Candidates Analytics
            st.subheader("👤 Top Candidates")
            candidates = analytics.get("popular_candidates", {})
            if candidates:
                for candidate, count in candidates.items():
                    st.write(f"**{candidate}:** {count} booking(s)")
            else:
                st.info("No candidate data available yet")
        else:
            st.error("Failed to load analytics")
    except:
        st.error("Could not connect to analytics service")

# --- SEARCH HISTORY PAGE ---
elif page == "🔍 Search History":
    st.header("🔍 Search History")
    
    try:
        response = requests.get(f"{BACKEND_URL}/search-history")
        if response.status_code == 200:
            data = response.json()
            history = data.get("search_history", [])
            
            if history:
                st.success(f"Found {len(history)} search(es)")
                
                for search in reversed(history[-20:]):  # Show last 20 searches, latest first
                    candidate_name = search.get('candidate_name', 'Unknown')
                    with st.expander(f"🔍 {candidate_name} - {search.get('destination')} - {search.get('timestamp', '').split('T')[0]}"):
                        col1, col2 = st.columns(2)
                        
                        with col1:
                            st.write(f"**Candidate:** {candidate_name}")  # NEW: Show candidate name
                            st.write(f"**Destination:** {search.get('destination')}")
                            st.write(f"**Dates:** {search.get('start_date')} to {search.get('end_date')}")
                            st.write(f"**Budget:** ₹{search.get('budget')}")
                        
                        with col2:
                            st.write(f"**Travelers:** {search.get('travelers')}")
                            st.write(f"**Type:** {search.get('booking_type')}")
                            st.write(f"**Searched on:** {search.get('timestamp', '').split('T')[0]}")
            else:
                st.info("No search history found. Start searching for hotels!")
        else:
            st.error("Failed to load search history")
    except:
        st.error("Could not connect to search history service")

# --- NEW: CANDIDATE MANAGEMENT PAGE ---
elif page == "👤 Candidate Management":
    st.header("👤 Candidate Management")
    
    try:
        # Get all bookings to extract candidate information
        response = requests.get(f"{BACKEND_URL}/bookings")
        if response.status_code == 200:
            data = response.json()
            bookings = data.get("bookings", [])
            
            # Extract unique candidates
            candidates = {}
            for booking in bookings:
                candidate_name = booking.get('candidate_name', 'Unknown')
                if candidate_name not in candidates:
                    candidates[candidate_name] = {
                        'name': candidate_name,
                        'total_bookings': 0,
                        'total_spent': 0,
                        'destinations': set(),
                        'booking_types': set(),
                        'json_files': []
                    }
                
                candidates[candidate_name]['total_bookings'] += 1
                candidates[candidate_name]['total_spent'] += booking.get('total_price', 0)
                candidates[candidate_name]['destinations'].add(booking.get('destination', ''))
                candidates[candidate_name]['booking_types'].add(booking.get('booking_type', 'hotel'))
                candidates[candidate_name]['json_files'].append(f"{booking.get('booking_id')}_booking.json")
            
            # Convert sets to lists for display
            for candidate in candidates.values():
                candidate['destinations'] = list(candidate['destinations'])
                candidate['booking_types'] = list(candidate['booking_types'])
            
            if candidates:
                st.success(f"Found {len(candidates)} candidate(s)")
                
                # Summary metrics
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.metric("Total Candidates", len(candidates))
                with col2:
                    total_candidate_bookings = sum(c['total_bookings'] for c in candidates.values())
                    st.metric("Total Candidate Bookings", total_candidate_bookings)
                with col3:
                    total_candidate_spending = sum(c['total_spent'] for c in candidates.values())
                    st.metric("Total Spending", f"₹{total_candidate_spending:,.0f}")
                
                st.markdown("---")
                
                # Detailed candidate information
                for candidate_name, info in candidates.items():
                    with st.expander(f"👤 {candidate_name} - {info['total_bookings']} booking(s)"):
                        col1, col2 = st.columns(2)
                        
                        with col1:
                            st.write(f"**Total Bookings:** {info['total_bookings']}")
                            st.write(f"**Total Spent:** ₹{info['total_spent']:,.0f}")
                            st.write(f"**Average per Booking:** ₹{(info['total_spent'] / max(info['total_bookings'], 1)):,.0f}")
                            st.write(f"**Destinations Visited:** {', '.join(info['destinations']) if info['destinations'] else 'None'}")
                        
                        with col2:
                            st.write(f"**Booking Types:** {', '.join(info['booking_types']) if info['booking_types'] else 'None'}")
                            st.write("**JSON Files:**")
                            for json_file in info['json_files']:
                                st.write(f"   📄 `{json_file}`")
            else:
                st.info("No candidates found. Make some bookings to see candidate data!")
        else:
            st.error("Failed to load candidate data")
    except Exception as e:
        st.error(f"Could not connect to booking service: {str(e)}")

# Footer
st.markdown("---")
st.markdown("💡 **Tip:** All your data is stored locally in JSON files on the server. Each booking generates a unique JSON file named with the booking ID.")