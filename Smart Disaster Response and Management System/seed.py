from flask_bcrypt import Bcrypt
from app import app, db
from models import (
    Advisory,
    EmergencyRequest,
    MissingPerson,
    ReliefResource,
    RescueTeam,
    Shelter,
    User,
    Volunteer,
)

bcrypt = Bcrypt()


def run_seed():
    with app.app_context():
        db.create_all()

        demo_users = [
            ("Admin Officer", "admin@disaster.org", "Admin@123", "admin"),
            ("Rescue Lead", "rescue@disaster.org", "Rescue@123", "rescue"),
            ("Anita Nair", "volunteer@disaster.org", "Vol@123", "volunteer"),
            ("Abhijith P", "citizen@disaster.org", "Citizen@123", "citizen"),
        ]
        users_by_email = {}
        for name, email, pw, role in demo_users:
            user = User.query.filter_by(email=email).first()
            if not user:
                user = User(
                    name=name,
                    email=email,
                    password_hash=bcrypt.generate_password_hash(pw).decode("utf-8"),
                    role=role,
                )
                db.session.add(user)
                db.session.flush()
            users_by_email[email] = user

        if not Volunteer.query.filter_by(user_id=users_by_email["volunteer@disaster.org"].user_id).first():
            db.session.add(
                Volunteer(
                    user_id=users_by_email["volunteer@disaster.org"].user_id,
                    skills="First Aid, Boat Navigation, Crowd Support",
                    availability="Available",
                    assigned_activity="Changanassery Relief Camp Desk",
                )
            )

        teams_data = [
            ("NDRF Alpha Unit", "Available", 9.4465, 76.5364),
            ("KSDMA Water Rescue", "Deployed", 9.5916, 76.5222),
            ("Medical Rapid Response", "Available", 9.5380, 76.7860),
        ]
        for t_name, status, lat, lng in teams_data:
            if not RescueTeam.query.filter_by(team_name=t_name).first():
                db.session.add(RescueTeam(team_name=t_name, status=status, latitude=lat, longitude=lng))

        if Shelter.query.count() == 0:
            s1 = Shelter(
                name="St. Berchmans Relief Hall",
                location="Changanassery, Kottayam",
                latitude=9.4465,
                longitude=76.5364,
                capacity=300,
                occupancy=145,
            )
            s2 = Shelter(
                name="Kottayam Municipal Camp",
                location="Nagampadam, Kottayam",
                latitude=9.5916,
                longitude=76.5222,
                capacity=500,
                occupancy=280,
            )
            db.session.add_all([s1, s2])
            db.session.flush()

            db.session.add_all(
                [
                    ReliefResource(shelter_id=s1.shelter_id, item="Drinking Water (L)", quantity=2000, allocated=850),
                    ReliefResource(shelter_id=s1.shelter_id, item="Food Kits", quantity=600, allocated=240),
                    ReliefResource(shelter_id=s2.shelter_id, item="Medical Kits", quantity=180, allocated=75),
                    ReliefResource(shelter_id=s2.shelter_id, item="Blankets", quantity=900, allocated=410),
                ]
            )

        if EmergencyRequest.query.count() == 0:
            citizen = users_by_email["citizen@disaster.org"]
            db.session.add_all(
                [
                    EmergencyRequest(
                        user_id=citizen.user_id,
                        disaster_type="Flood",
                        people_trapped=10,
                        injuries_reported=True,
                        latitude=9.4465,
                        longitude=76.5364,
                        ai_priority="High",
                        status="Pending",
                    ),
                    EmergencyRequest(
                        user_id=citizen.user_id,
                        disaster_type="Landslide",
                        people_trapped=3,
                        injuries_reported=False,
                        latitude=9.5200,
                        longitude=76.7200,
                        ai_priority="Medium",
                        status="Pending",
                    ),
                ]
            )

        if MissingPerson.query.count() == 0:
            citizen = users_by_email["citizen@disaster.org"]
            db.session.add(
                MissingPerson(
                    reported_by=citizen.user_id,
                    name="Ramesh Kumar",
                    age=64,
                    last_seen_location="Near KSRTC Bus Stand, Changanassery",
                    contact_info="+91-9847000000",
                    status="Missing",
                )
            )

        if Advisory.query.count() == 0:
            db.session.add(
                Advisory(
                    title="Heavy Monsoon Alert — Kottayam District",
                    message="Avoid low-lying riverbanks. Use One-Tap SOS if stranded.",
                    severity="Warning",
                )
            )

        db.session.commit()
        print("Database seeded successfully.")


if __name__ == "__main__":
    run_seed()