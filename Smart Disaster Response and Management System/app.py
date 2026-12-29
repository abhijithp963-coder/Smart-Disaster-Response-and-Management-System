import os
import uuid
from functools import wraps
import joblib
import pandas as pd
import requests
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from flask_bcrypt import Bcrypt
from flask_login import LoginManager, current_user, login_required, login_user, logout_user
from werkzeug.utils import secure_filename

from config import Config
from models import (
    Advisory,
    Assignment,
    EmergencyRequest,
    MissingPerson,
    ReliefResource,
    RescueTeam,
    Shelter,
    User,
    Volunteer,
    db,
)

app = Flask(__name__)
app.config.from_object(Config)

os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
os.makedirs(os.path.dirname(app.config["MODEL_PATH"]), exist_ok=True)

db.init_app(app)
bcrypt = Bcrypt(app)
login_manager = LoginManager(app)
login_manager.login_view = "login"

priority_model = None
if os.path.exists(app.config["MODEL_PATH"]):
    try:
        priority_model = joblib.load(app.config["MODEL_PATH"])
    except Exception as exc:
        print(f"Warning: could not load priority model ({exc}); using fallback heuristic.")


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))


def roles_required(*roles):
    def decorator(fn):
        @wraps(fn)
        @login_required
        def wrapper(*args, **kwargs):
            if current_user.role not in roles:
                if request.is_json:
                    return jsonify({"error": "Forbidden"}), 403
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("index"))
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]


def predict_priority(disaster_type: str, people_trapped: int, injuries_reported: bool) -> str:
    if priority_model is not None:
        df = pd.DataFrame(
            [
                {
                    "disaster_type": disaster_type,
                    "people_trapped": int(people_trapped),
                    "injuries_reported": 1 if injuries_reported else 0,
                }
            ]
        )
        return str(priority_model.predict(df)[0])

    if disaster_type == "SOS" or people_trapped >= 8 or (injuries_reported and people_trapped >= 2):
        return "High"
    if people_trapped >= 1 or injuries_reported:
        return "Medium"
    return "Low"


@app.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "citizen")
        if role not in ("citizen", "volunteer", "rescue"):
            role = "citizen"

        if not name or not email or len(password) < 6:
            flash("Please provide a valid name, email, and password (min 6 chars).", "warning")
            return redirect(url_for("register"))

        if User.query.filter_by(email=email).first():
            flash("Email is already registered.", "danger")
            return redirect(url_for("register"))

        pw_hash = bcrypt.generate_password_hash(password).decode("utf-8")
        user = User(name=name, email=email, password_hash=pw_hash, role=role)
        db.session.add(user)
        db.session.commit()

        if role == "volunteer":
            db.session.add(Volunteer(user_id=user.user_id, skills="General Relief", availability="Available"))
            db.session.commit()

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        if user and bcrypt.check_password_hash(user.password_hash, password):
            login_user(user)
            flash(f"Welcome back, {user.name}.", "success")
            return redirect(request.args.get("next") or url_for("index"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/")
def index():
    emergencies = EmergencyRequest.query.order_by(EmergencyRequest.created_at.desc()).limit(50).all()
    advisories = Advisory.query.order_by(Advisory.created_at.desc()).limit(5).all()
    return render_template("index.html", emergencies=emergencies, advisories=advisories)


@app.route("/api/map-data")
def api_map_data():
    emergencies = EmergencyRequest.query.order_by(EmergencyRequest.created_at.desc()).all()
    teams = RescueTeam.query.all()
    shelters = Shelter.query.all()

    return jsonify(
        {
            "emergencies": [
                {
                    "id": e.request_id,
                    "reporter": e.reporter.name if e.reporter else "Citizen",
                    "disaster_type": e.disaster_type,
                    "people_trapped": e.people_trapped,
                    "injuries_reported": e.injuries_reported,
                    "lat": e.latitude,
                    "lng": e.longitude,
                    "ai_priority": e.ai_priority,
                    "status": e.status,
                    "is_sos": e.is_sos,
                    "photo_path": e.photo_path,
                }
                for e in emergencies
            ],
            "teams": [
                {
                    "id": t.team_id,
                    "name": t.team_name,
                    "status": t.status,
                    "lat": t.latitude,
                    "lng": t.longitude,
                }
                for t in teams
            ],
            "shelters": [
                {
                    "id": s.shelter_id,
                    "name": s.name,
                    "location": s.location,
                    "lat": s.latitude,
                    "lng": s.longitude,
                    "capacity": s.capacity,
                    "occupancy": s.occupancy,
                }
                for s in shelters
            ],
        }
    )


@app.route("/api/emergencies", methods=["POST"])
@login_required
def create_emergency():
    disaster_type = request.form.get("disaster_type", "Flood").strip()
    people_trapped = max(0, int(request.form.get("people_trapped", 0) or 0))
    injuries_reported = request.form.get("injuries_reported") in ("true", "1", "on", "yes")

    try:
        lat = float(request.form.get("latitude", 9.5916))
        lng = float(request.form.get("longitude", 76.5222))
    except ValueError:
        return jsonify({"error": "Invalid coordinates"}), 400

    photo_rel_path = None
    file = request.files.get("photo")
    if file and file.filename:
        if not allowed_file(file.filename):
            return jsonify({"error": "Unsupported image format"}), 400
        ext = file.filename.rsplit(".", 1)[1].lower()
        safe_name = secure_filename(f"{uuid.uuid4().hex}.{ext}")
        save_path = os.path.join(app.config["UPLOAD_FOLDER"], safe_name)
        file.save(save_path)
        photo_rel_path = f"uploads/{safe_name}"

    ai_priority = predict_priority(disaster_type, people_trapped, injuries_reported)

    req_obj = EmergencyRequest(
        user_id=current_user.user_id,
        disaster_type=disaster_type,
        people_trapped=people_trapped,
        injuries_reported=injuries_reported,
        latitude=lat,
        longitude=lng,
        photo_path=photo_rel_path,
        ai_priority=ai_priority,
        status="Pending",
        is_sos=False,
    )
    db.session.add(req_obj)
    db.session.commit()

    return jsonify(
        {
            "id": req_obj.request_id,
            "reporter": current_user.name,
            "disaster_type": req_obj.disaster_type,
            "people_trapped": req_obj.people_trapped,
            "ai_priority": req_obj.ai_priority,
            "status": req_obj.status,
        }
    ), 201


@app.route("/api/sos", methods=["POST"])
@login_required
def one_tap_sos():
    data = request.get_json(silent=True) or {}
    lat = float(data.get("latitude", 9.5916))
    lng = float(data.get("longitude", 76.5222))

    sos_req = EmergencyRequest(
        user_id=current_user.user_id,
        disaster_type="SOS",
        people_trapped=1,
        injuries_reported=True,
        latitude=lat,
        longitude=lng,
        ai_priority="High",
        status="Pending",
        is_sos=True,
    )
    db.session.add(sos_req)
    db.session.commit()
    return jsonify({"id": sos_req.request_id, "ai_priority": "High", "status": "Pending"}), 201


@app.route("/api/emergencies/<int:req_id>/resolve", methods=["POST"])
@roles_required("rescue", "admin")
def resolve_emergency(req_id):
    req_obj = EmergencyRequest.query.get_or_404(req_id)
    req_obj.status = "Resolved"
    db.session.commit()
    return jsonify({"id": req_obj.request_id, "status": req_obj.status})


@app.route("/api/weather")
def api_weather():
    lat = request.args.get("lat", "9.5916")
    lon = request.args.get("lon", "76.5222")
    api_key = app.config["OPENWEATHER_API_KEY"]

    if not api_key:
        return jsonify(
            {
                "source": "fallback",
                "city": "Kottayam (Demo)",
                "temp_c": 27.5,
                "condition": "Scattered Clouds",
                "humidity": 82,
            }
        )

    try:
        resp = requests.get(
            "https://api.openweathermap.org/data/2.5/weather",
            params={"lat": lat, "lon": lon, "appid": api_key, "units": "metric"},
            timeout=6,
        )
        resp.raise_for_status()
        payload = resp.json()
        return jsonify(
            {
                "source": "openweathermap",
                "city": payload.get("name", "Local Area"),
                "temp_c": payload["main"]["temp"],
                "condition": payload["weather"][0]["description"].title(),
                "humidity": payload["main"]["humidity"],
            }
        )
    except Exception:
        return jsonify({"source": "fallback", "city": "Unavailable", "temp_c": "--", "condition": "Offline", "humidity": "--"})


@app.route("/rescue")
@roles_required("rescue", "admin")
def rescue_page():
    emergencies = EmergencyRequest.query.order_by(EmergencyRequest.created_at.desc()).all()
    teams = RescueTeam.query.all()
    assignments = Assignment.query.order_by(Assignment.updated_at.desc()).all()
    return render_template("rescue.html", emergencies=emergencies, teams=teams, assignments=assignments)


@app.route("/api/assignments", methods=["POST"])
@roles_required("rescue", "admin")
def create_assignment():
    data = request.get_json(silent=True) or request.form
    req_id = int(data["request_id"])
    team_id = int(data["team_id"])
    op_status = data.get("operation_status", "Assigned")

    assignment = Assignment(request_id=req_id, team_id=team_id, operation_status=op_status)
    team = RescueTeam.query.get_or_404(team_id)
    team.status = "Deployed"
    db.session.add(assignment)
    db.session.commit()
    return redirect(url_for("rescue_page"))


@app.route("/api/assignments/<int:assignment_id>/status", methods=["POST"])
@roles_required("rescue", "admin")
def update_assignment_status(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    assignment.operation_status = request.form.get("operation_status", "En Route")
    if assignment.operation_status == "Completed":
        assignment.team.status = "Available"
    db.session.commit()
    flash("Operation status updated.", "success")
    return redirect(url_for("rescue_page"))


@app.route("/volunteers", methods=["GET", "POST"])
@login_required
def volunteers_page():
    if request.method == "POST":
        skills = request.form.get("skills", "General Relief").strip()
        vol = Volunteer.query.filter_by(user_id=current_user.user_id).first()
        if not vol:
            vol = Volunteer(user_id=current_user.user_id, skills=skills, availability="Available")
            db.session.add(vol)
        else:
            vol.skills = skills
            vol.availability = "Available"
        db.session.commit()
        flash("Volunteer profile updated.", "success")
        return redirect(url_for("volunteers_page"))

    volunteers = Volunteer.query.all()
    return render_template("volunteers.html", volunteers=volunteers)


@app.route("/api/volunteers/<int:vol_id>/assign", methods=["POST"])
@roles_required("admin")
def assign_volunteer(vol_id):
    vol = Volunteer.query.get_or_404(vol_id)
    vol.assigned_activity = request.form.get("assigned_activity", "").strip()
    vol.availability = request.form.get("availability", "Assigned")
    db.session.commit()
    flash("Volunteer assigned.", "success")
    return redirect(url_for("volunteers_page"))


@app.route("/shelters", methods=["GET", "POST"])
@login_required
def shelters_page():
    if request.method == "POST" and current_user.role == "admin":
        shelter = Shelter(
            name=request.form["name"].strip(),
            location=request.form["location"].strip(),
            latitude=float(request.form.get("latitude", 9.5916)),
            longitude=float(request.form.get("longitude", 76.5222)),
            capacity=int(request.form.get("capacity", 100)),
            occupancy=int(request.form.get("occupancy", 0)),
        )
        db.session.add(shelter)
        db.session.commit()
        flash("Shelter added.", "success")
        return redirect(url_for("shelters_page"))

    shelters = Shelter.query.all()
    return render_template("shelters.html", shelters=shelters)


@app.route("/api/resources", methods=["POST"])
@roles_required("admin", "rescue")
def add_resource():
    res = ReliefResource(
        shelter_id=int(request.form["shelter_id"]),
        item=request.form["item"].strip(),
        quantity=int(request.form["quantity"]),
        allocated=0,
    )
    db.session.add(res)
    db.session.commit()
    flash("Relief resource added.", "success")
    return redirect(url_for("shelters_page"))


@app.route("/api/resources/<int:res_id>/allocate", methods=["POST"])
@roles_required("admin", "rescue")
def allocate_resource(res_id):
    res = ReliefResource.query.get_or_404(res_id)
    amount = max(0, int(request.form.get("amount", 0)))
    res.allocated = min(res.quantity, res.allocated + amount)
    db.session.commit()
    flash("Resource allocation updated.", "success")
    return redirect(url_for("shelters_page"))


@app.route("/missing", methods=["GET", "POST"])
@login_required
def missing_page():
    if request.method == "POST":
        person = MissingPerson(
            reported_by=current_user.user_id,
            name=request.form["name"].strip(),
            age=int(request.form["age"]),
            last_seen_location=request.form["last_seen_location"].strip(),
            contact_info=request.form.get("contact_info", "").strip(),
            status="Missing",
        )
        db.session.add(person)
        db.session.commit()
        flash("Missing person report submitted.", "success")
        return redirect(url_for("missing_page"))

    q = request.args.get("q", "").strip()
    query = MissingPerson.query
    if q:
        query = query.filter(
            (MissingPerson.name.ilike(f"%{q}%")) | (MissingPerson.last_seen_location.ilike(f"%{q}%"))
        )
    persons = query.order_by(MissingPerson.created_at.desc()).all()
    return render_template("missing.html", persons=persons, q=q)


@app.route("/api/missing/<int:person_id>/found", methods=["POST"])
@login_required
def mark_found(person_id):
    person = MissingPerson.query.get_or_404(person_id)
    person.status = "Found"
    db.session.commit()
    flash("Status updated to Found.", "success")
    return redirect(url_for("missing_page"))


@app.route("/admin", methods=["GET", "POST"])
@roles_required("admin")
def admin_page():
    if request.method == "POST":
        adv = Advisory(
            title=request.form["title"].strip(),
            message=request.form["message"].strip(),
            severity=request.form.get("severity", "Warning"),
        )
        db.session.add(adv)
        db.session.commit()
        flash("Real-time advisory published.", "success")
        return redirect(url_for("admin_page"))

    advisories = Advisory.query.order_by(Advisory.created_at.desc()).all()
    return render_template("admin.html", advisories=advisories)


@app.route("/api/stats")
@roles_required("admin")
def api_stats():
    emergencies = EmergencyRequest.query.all()
    by_priority = {"High": 0, "Medium": 0, "Low": 0}
    by_status = {"Pending": 0, "Resolved": 0}
    for e in emergencies:
        by_priority[e.ai_priority] = by_priority.get(e.ai_priority, 0) + 1
        by_status[e.status] = by_status.get(e.status, 0) + 1

    shelters = Shelter.query.all()
    return jsonify(
        {
            "by_priority": by_priority,
            "by_status": by_status,
            "shelters": [
                {"name": s.name, "occupancy": s.occupancy, "capacity": s.capacity}
                for s in shelters
            ],
        }
    )


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
    app.run(debug=True)