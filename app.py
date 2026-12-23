"""TravelGo — Cloud-Based Travel Booking Platform (Flask + DynamoDB + SNS + IAM)."""

from datetime import date, timedelta
from functools import wraps
from flask import (
    Flask,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from catalog import (
    BUSES,
    CITIES,
    FLIGHTS,
    HOTELS,
    TRAINS,
    get_item_by_id,
    search_hotels,
    search_transport,
)
from config import Config
from services.notifications import get_local_alerts, send_booking_alert
from services.storage import get_store

app = Flask(__name__)
app.config.from_object(Config)


@app.context_processor
def inject_globals():
    return {
        "current_user": session.get("user"),
        "currency": Config.CURRENCY_SYMBOL,
        "use_aws": Config.USE_AWS,
        "aws_region": Config.AWS_REGION,
        "today_str": date.today().isoformat(),
        "tomorrow_str": (date.today() + timedelta(days=1)).isoformat(),
        "cities": CITIES,
    }


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user"):
            flash("Please log in to continue with your booking.", "warning")
            return redirect(url_for("login", next=request.full_path))
        return view(*args, **kwargs)

    return wrapped


def _safe_next_url(target: str | None) -> str:
    if target and target.startswith("/") and not target.startswith("//"):
        return target
    return url_for("index")


def _compute_nights(check_in: str, check_out: str) -> int:
    try:
        d1 = date.fromisoformat(check_in)
        d2 = date.fromisoformat(check_out)
        diff = (d2 - d1).days
        return diff if diff > 0 else 1
    except (TypeError, ValueError):
        return 1


def _build_seat_rows(bus: dict, booked_seats: set[str]) -> list[dict]:
    """Generate a 2+2 aisle seating layout (rows 1..8, seats A/B | aisle | C/D)."""
    total_rows = max(1, bus.get("total_seats", 32) // 4)
    rows = []
    for row_num in range(1, total_rows + 1):
        left = []
        right = []
        for col in ("A", "B"):
            code = f"{row_num}{col}"
            left.append({"code": code, "booked": code in booked_seats})
        for col in ("C", "D"):
            code = f"{row_num}{col}"
            right.append({"code": code, "booked": code in booked_seats})
        rows.append({"row_num": row_num, "left": left, "right": right})
    return rows


# ---------------------------------------------------------------------------
# Public Routes
# ---------------------------------------------------------------------------


@app.route("/")
def index():
    featured_hotels = [HOTELS[0], HOTELS[1], HOTELS[2], HOTELS[6]]
    stats = {
        "buses": len(BUSES),
        "trains": len(TRAINS),
        "flights": len(FLIGHTS),
        "hotels": len(HOTELS),
    }
    return render_template("index.html", featured_hotels=featured_hotels, stats=stats)


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "service": "TravelGo",
            "mode": "aws" if Config.USE_AWS else "local",
            "region": Config.AWS_REGION if Config.USE_AWS else "local",
        }
    )


@app.route("/search")
def search():
    mode = request.args.get("mode", "bus").lower()
    if mode not in ("bus", "train", "flight", "hotel"):
        mode = "bus"

    origin = request.args.get("origin", "").strip()
    destination = request.args.get("destination", "").strip()
    city = request.args.get("city", "").strip()
    category = request.args.get("category", "All").strip()
    travel_date = request.args.get("travel_date", date.today().isoformat()).strip()
    check_out = request.args.get("check_out", (date.today() + timedelta(days=1)).isoformat()).strip()
    sort_by = request.args.get("sort", "recommended").strip()
    try:
        passengers = max(1, min(6, int(request.args.get("passengers", 1))))
    except ValueError:
        passengers = 1

    if mode == "hotel":
        results = search_hotels(city=city, category=category)
    else:
        results = search_transport(mode=mode, origin=origin, destination=destination)

    if sort_by == "price_asc":
        results = sorted(results, key=lambda x: x["price"])
    elif sort_by == "price_desc":
        results = sorted(results, key=lambda x: x["price"], reverse=True)
    elif sort_by == "rating":
        results = sorted(results, key=lambda x: x["rating"], reverse=True)

    return render_template(
        "search.html",
        mode=mode,
        origin=origin,
        destination=destination,
        city=city,
        category=category,
        travel_date=travel_date,
        check_out=check_out,
        passengers=passengers,
        sort_by=sort_by,
        results=results,
    )


# ---------------------------------------------------------------------------
# Authentication Routes
# ---------------------------------------------------------------------------


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user"):
        return redirect(url_for("index"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if len(name) < 2:
            flash("Please enter your full name.", "danger")
        elif "@" not in email or "." not in email:
            flash("Please enter a valid email address.", "danger")
        elif len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
        elif password != confirm:
            flash("Passwords do not match.", "danger")
        else:
            store = get_store()
            if store.get_user(email):
                flash("An account with this email already exists. Please log in.", "warning")
                return redirect(url_for("login"))

            password_hash = generate_password_hash(password)
            user = store.create_user(name=name, email=email, password_hash=password_hash)
            session["user"] = {"name": user["name"], "email": user["email"]}
            flash(f"Welcome to TravelGo, {user['name']}! Your account is ready.", "success")
            return redirect(_safe_next_url(request.args.get("next")))

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user"):
        return redirect(url_for("index"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        store = get_store()
        user = store.get_user(email)
        if not user or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password. Please try again.", "danger")
        else:
            session["user"] = {"name": user["name"], "email": user["email"]}
            flash(f"Welcome back, {user['name']}!", "success")
            return redirect(_safe_next_url(request.form.get("next") or request.args.get("next")))

    return render_template("login.html", next_url=request.args.get("next", ""))


@app.route("/logout", methods=["POST"])
def logout():
    session.pop("user", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Bus Seat Selection & Booking Routes
# ---------------------------------------------------------------------------


@app.route("/bus/<item_id>/seats")
@login_required
def bus_seats(item_id):
    bus = get_item_by_id(item_id)
    if not bus or bus["type"] != "bus":
        abort(404)

    travel_date = request.args.get("travel_date", date.today().isoformat()).strip()
    store = get_store()
    booked_seats = set(bus.get("default_booked", []))
    booked_seats.update(store.get_booked_seats(item_id, travel_date))

    seat_rows = _build_seat_rows(bus, booked_seats)
    return render_template(
        "bus_seats.html",
        bus=bus,
        travel_date=travel_date,
        seat_rows=seat_rows,
        booked_count=len(booked_seats),
        max_seats=Config.MAX_SEATS_PER_BOOKING,
    )


@app.route("/book/<item_id>", methods=["GET"])
@login_required
def confirm_booking(item_id):
    item = get_item_by_id(item_id)
    if not item:
        abort(404)

    travel_date = request.args.get("travel_date", date.today().isoformat()).strip()
    check_out = request.args.get("check_out", (date.today() + timedelta(days=1)).isoformat()).strip()
    if item["type"] == "bus":
        return redirect(url_for("bus_seats", item_id=item_id, travel_date=travel_date))

    try:
        passengers = max(1, min(6, int(request.args.get("passengers", 1))))
    except ValueError:
        passengers = 1

    nights = _compute_nights(travel_date, check_out) if item["type"] == "hotel" else 0
    total_amount = item["price"] * nights * (1 if passengers <= 2 else 2) if item["type"] == "hotel" else item["price"] * passengers

    return render_template(
        "confirm_booking.html",
        item=item,
        travel_date=travel_date,
        check_out=check_out,
        passengers=passengers,
        nights=nights,
        total_amount=total_amount,
    )


@app.route("/book", methods=["POST"])
@login_required
def create_booking():
    item_id = request.form.get("item_id", "").strip()
    item = get_item_by_id(item_id)
    if not item:
        flash("Selected travel option was not found.", "danger")
        return redirect(url_for("index"))

    user = session["user"]
    travel_date = request.form.get("travel_date", date.today().isoformat()).strip()
    check_out = request.form.get("check_out", "").strip()
    passenger_name = request.form.get("passenger_name", user["name"]).strip() or user["name"]
    contact_phone = request.form.get("contact_phone", "").strip()
    store = get_store()

    seats = []
    nights = 0

    if item["type"] == "bus":
        raw_seats = request.form.get("selected_seats", "").strip()
        seats = sorted({s.strip().upper() for s in raw_seats.split(",") if s.strip()})
        if not seats:
            flash("Please select at least one seat before confirming.", "danger")
            return redirect(url_for("bus_seats", item_id=item_id, travel_date=travel_date))
        if len(seats) > Config.MAX_SEATS_PER_BOOKING:
            flash(f"You can select up to {Config.MAX_SEATS_PER_BOOKING} seats per booking.", "danger")
            return redirect(url_for("bus_seats", item_id=item_id, travel_date=travel_date))

        already_booked = set(item.get("default_booked", []))
        already_booked.update(store.get_booked_seats(item_id, travel_date))
        conflict = [s for s in seats if s in already_booked]
        if conflict:
            flash(f"Seat(s) {', '.join(conflict)} are already booked. Please choose different seats.", "danger")
            return redirect(url_for("bus_seats", item_id=item_id, travel_date=travel_date))

        passengers = len(seats)
        total_amount = item["price"] * passengers
        title = item["operator"]
        subtitle = f"{item['origin']} → {item['destination']} ({item['departure']} - {item['arrival']})"
        category = item["bus_class"]

    elif item["type"] == "hotel":
        try:
            passengers = max(1, min(6, int(request.form.get("passengers", 1))))
        except ValueError:
            passengers = 1
        if not check_out:
            check_out = (date.fromisoformat(travel_date) + timedelta(days=1)).isoformat()
        nights = _compute_nights(travel_date, check_out)
        rooms = 1 if passengers <= 2 else 2
        total_amount = item["price"] * nights * rooms
        title = item["name"]
        subtitle = f"{item['city']} · {item['neighborhood']} ({rooms} room{'s' if rooms > 1 else ''}, {nights} night{'s' if nights > 1 else ''})"
        category = item["category"]

    else:
        try:
            passengers = max(1, min(6, int(request.form.get("passengers", 1))))
        except ValueError:
            passengers = 1
        total_amount = item["price"] * passengers
        title = item["operator"]
        subtitle = f"{item['origin']} → {item['destination']} ({item['departure']} - {item['arrival']})"
        category = item.get("travel_class", "")

    booking_payload = {
        "user_email": user["email"],
        "service_type": item["type"],
        "item_id": item["id"],
        "title": title,
        "subtitle": subtitle,
        "category": category,
        "travel_date": travel_date,
        "check_out": check_out if item["type"] == "hotel" else "",
        "nights": nights,
        "seats": seats,
        "passengers": passengers,
        "passenger_name": passenger_name,
        "contact_phone": contact_phone,
        "amount": total_amount,
        "status": "Confirmed",
    }

    booking = store.create_booking(booking_payload)
    alert_result = send_booking_alert(booking, action="confirmed")

    session["last_alert"] = alert_result
    if alert_result.get("sent"):
        flash(f"Booking confirmed! Alert dispatched via {alert_result['channel']}.", "success")
    else:
        flash("Booking confirmed, though email alert delivery encountered an error.", "warning")

    return redirect(url_for("booking_summary", booking_id=booking["booking_id"]))


@app.route("/summary/<booking_id>")
@login_required
def booking_summary(booking_id):
    store = get_store()
    booking = store.get_booking(session["user"]["email"], booking_id)
    if not booking:
        abort(404)
    last_alert = session.pop("last_alert", None)
    return render_template("summary.html", booking=booking, last_alert=last_alert)


@app.route("/history")
@login_required
def history():
    status_filter = request.args.get("status", "All").strip()
    store = get_store()
    all_bookings = store.get_bookings_for_user(session["user"]["email"])

    if status_filter in ("Confirmed", "Cancelled"):
        bookings = [b for b in all_bookings if b.get("status") == status_filter]
    else:
        status_filter = "All"
        bookings = all_bookings

    counts = {
        "all": len(all_bookings),
        "confirmed": sum(1 for b in all_bookings if b.get("status") == "Confirmed"),
        "cancelled": sum(1 for b in all_bookings if b.get("status") == "Cancelled"),
    }
    local_alerts = get_local_alerts(session["user"]["email"])
    return render_template(
        "history.html",
        bookings=bookings,
        status_filter=status_filter,
        counts=counts,
        local_alerts=local_alerts,
    )


@app.route("/cancel/<booking_id>", methods=["POST"])
@login_required
def cancel_booking(booking_id):
    store = get_store()
    existing = store.get_booking(session["user"]["email"], booking_id)
    if not existing:
        abort(404)
    if existing.get("status") == "Cancelled":
        flash("This booking is already cancelled.", "info")
        return redirect(url_for("history"))

    updated = store.cancel_booking(session["user"]["email"], booking_id)
    alert_result = send_booking_alert(updated, action="cancelled")
    if alert_result.get("sent"):
        flash(
            f"Booking {booking_id} cancelled. Cancellation alert sent via {alert_result['channel']}.",
            "info",
        )
    else:
        flash(f"Booking {booking_id} cancelled, but email alert could not be sent.", "warning")

    return redirect(url_for("history"))


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------


@app.errorhandler(404)
def page_not_found(_err):
    return (
        render_template(
            "error.html",
            code=404,
            title="Page not found",
            message="The page or booking record you're looking for doesn't exist.",
        ),
        404,
    )


@app.errorhandler(500)
def server_error(_err):
    return (
        render_template(
            "error.html",
            code=500,
            title="Something went wrong",
            message="An unexpected server error occurred. Please try again in a moment.",
        ),
        500,
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=not Config.USE_AWS)
