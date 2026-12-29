from datetime import datetime
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()


class User(UserMixin, db.Model):
    __tablename__ = "users"

    user_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="citizen")  # citizen|volunteer|rescue|admin
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    emergencies = db.relationship("EmergencyRequest", backref="reporter", lazy=True)
    volunteer_profile = db.relationship("Volunteer", backref="user", uselist=False, lazy=True)
    missing_reports = db.relationship("MissingPerson", backref="reporter", lazy=True)

    def get_id(self):
        return str(self.user_id)


class EmergencyRequest(db.Model):
    __tablename__ = "emergency_requests"

    request_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    disaster_type = db.Column(db.String(50), nullable=False)  # Flood, Landslide, Fire, Cyclone, SOS
    people_trapped = db.Column(db.Integer, nullable=False, default=0)
    injuries_reported = db.Column(db.Boolean, nullable=False, default=False)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    photo_path = db.Column(db.String(255), nullable=True)
    ai_priority = db.Column(db.String(20), nullable=False, default="Medium")  # High|Medium|Low
    status = db.Column(db.String(20), nullable=False, default="Pending")  # Pending|Resolved
    is_sos = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    assignments = db.relationship("Assignment", backref="emergency", lazy=True, cascade="all, delete-orphan")


class RescueTeam(db.Model):
    __tablename__ = "rescue_teams"

    team_id = db.Column(db.Integer, primary_key=True)
    team_name = db.Column(db.String(120), nullable=False, unique=True)
    status = db.Column(db.String(30), nullable=False, default="Available")  # Available|Deployed|Standby
    latitude = db.Column(db.Float, nullable=False, default=9.5916)
    longitude = db.Column(db.Float, nullable=False, default=76.5222)

    assignments = db.relationship("Assignment", backref="team", lazy=True)


class Assignment(db.Model):
    __tablename__ = "assignments"

    assignment_id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("emergency_requests.request_id"), nullable=False)
    team_id = db.Column(db.Integer, db.ForeignKey("rescue_teams.team_id"), nullable=False)
    operation_status = db.Column(db.String(40), nullable=False, default="Assigned")  # Assigned|En Route|On Scene|Completed
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Volunteer(db.Model):
    __tablename__ = "volunteers"

    volunteer_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False, unique=True)
    skills = db.Column(db.String(200), nullable=False)
    availability = db.Column(db.String(40), nullable=False, default="Available")
    assigned_activity = db.Column(db.String(200), nullable=True)


class Shelter(db.Model):
    __tablename__ = "shelters"

    shelter_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    location = db.Column(db.String(180), nullable=False)
    latitude = db.Column(db.Float, nullable=False, default=9.5916)
    longitude = db.Column(db.Float, nullable=False, default=76.5222)
    capacity = db.Column(db.Integer, nullable=False, default=100)
    occupancy = db.Column(db.Integer, nullable=False, default=0)

    resources = db.relationship("ReliefResource", backref="shelter", lazy=True, cascade="all, delete-orphan")


class ReliefResource(db.Model):
    __tablename__ = "relief_resources"

    resource_id = db.Column(db.Integer, primary_key=True)
    shelter_id = db.Column(db.Integer, db.ForeignKey("shelters.shelter_id"), nullable=False)
    item = db.Column(db.String(120), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=0)
    allocated = db.Column(db.Integer, nullable=False, default=0)


class MissingPerson(db.Model):
    __tablename__ = "missing_persons"

    person_id = db.Column(db.Integer, primary_key=True)
    reported_by = db.Column(db.Integer, db.ForeignKey("users.user_id"), nullable=False)
    name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    last_seen_location = db.Column(db.String(200), nullable=False)
    contact_info = db.Column(db.String(120), nullable=True)
    status = db.Column(db.String(20), nullable=False, default="Missing")  # Missing|Found
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Advisory(db.Model):
    __tablename__ = "advisories"

    advisory_id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(160), nullable=False)
    message = db.Column(db.Text, nullable=False)
    severity = db.Column(db.String(20), nullable=False, default="Info")  # Info|Warning|Critical
    created_at = db.Column(db.DateTime, default=datetime.utcnow)