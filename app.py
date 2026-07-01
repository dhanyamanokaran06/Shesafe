from flask import Flask, render_template, request, redirect, session
import firebase_admin
from firebase_admin import credentials, firestore
from burst_camera import capture_burst_images
import random
from datetime import datetime
import webbrowser

app = Flask(__name__)
app.secret_key = "secret123"

# -------- FIREBASE SETUP --------
cred = credentials.Certificate("firebase_key.json")
firebase_admin.initialize_app(cred)
db = firestore.client()


# ---------------- ROOT ----------------
@app.route("/")
def root():
    return redirect("/login")


# ---------------- LOGIN ----------------
@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":
        username = request.form["username"]
        password = request.form["password"]

        if username == "admin" and password == "123":
            session["user"] = username
            return redirect("/home")
        else:
            return "Invalid Login"

    return render_template("login.html")


# ---------------- LOGOUT ----------------
@app.route("/logout")
def logout():
    session.pop("user", None)
    return redirect("/login")


# ---------------- HOME ----------------
@app.route("/home")
def home():

    if "user" not in session:
        return redirect("/login")

    return render_template("home.html")


# ---------------- CONTACT ----------------
@app.route("/contact", methods=["GET", "POST"])
def contact():

    if "user" not in session:
        return redirect("/login")

    if request.method == "POST":
        phone = request.form["phone"]

        db.collection("users").document(session["user"]).set({
            "phone": phone
        })

        return redirect("/home")

    return render_template("contact.html")


# ---------------- SOS PAGE ----------------
@app.route("/sos_page")
def sos_page():

    if "user" not in session:
        return redirect("/login")

    user = db.collection("users").document(session["user"]).get()
    phone = ""

    if user.exists:
        phone = user.to_dict().get("phone", "")

    return render_template("sos.html", phone=phone)


# ---------------- SOS ALERT (CAMERA + LINK) ----------------
@app.route("/sos", methods=["POST"])
def sos():

    if "user" not in session:
        return redirect("/login")

    lat = request.form["lat"]
    lon = request.form["lon"]

    # 📸 CAPTURE 3 BURST IMAGES (PC CAMERA)
    image_files = capture_burst_images()  # list of file paths

    risk = random.randint(70, 100)


    alert_ref = db.collection("alerts").add({
        "user": session["user"],
        "latitude": lat,
        "longitude": lon,
        "risk_score": risk,
        "status": "Emergency",
        "evidence_images": image_files,
        "ai_voice_played": True,
        "live_tracking": "active",
        "time": datetime.utcnow()
    })

    alert_id = alert_ref[1].id

    # 🔗 EVIDENCE LINK (IMAGES + LOCATION)
    evidence_link = f"http://{request.host}/evidence/{alert_id}"

    # 📩 SEND WHATSAPP ALERT
    user = db.collection("users").document(session["user"]).get()
    if user.exists:
        phone = user.to_dict().get("phone")

        if phone:
            msg = (
                "🚨 EMERGENCY ALERT\n\n"
                "I am in danger. Please help me immediately.\n\n"
                f"📍 Location:\nhttps://maps.google.com/?q={lat},{lon}\n\n"
                f"📸 Evidence Link:\n{evidence_link}"
            )

            webbrowser.open(f"https://wa.me/{phone}?text={msg}")

    return redirect("/tracking")


# ---------------- EVIDENCE PAGE ----------------
@app.route("/evidence/<alert_id>")
def evidence(alert_id):

    doc = db.collection("alerts").document(alert_id).get()

    if not doc.exists:
        return "Evidence not found", 404

    data = doc.to_dict()

    return render_template(
        "evidence.html",
        images=data.get("evidence_images", []),
        lat=data.get("latitude"),
        lon=data.get("longitude"),
        time=data.get("time")
    )


# ---------------- LIVE TRACKING PAGE ----------------
@app.route("/tracking")
def tracking():

    if "user" not in session:
        return redirect("/login")

    return render_template("tracking.html")


# ---------------- RISK PAGE ----------------
@app.route("/risk_page")
def risk_page():

    if "user" not in session:
        return redirect("/login")

    return render_template("risk.html")


# ---------------- RISK CALC ----------------
@app.route("/risk", methods=["POST"])
def risk():

    if "user" not in session:
        return redirect("/login")

    hour = int(request.form["hour"])
    density = int(request.form["density"])

    score = 0

    if hour >= 20 or hour <= 5:
        score += 40
    else:
        score += 10

    if density < 5:
        score += 30
    else:
        score += 10

    score += random.randint(10, 20)

    level = "SAFE"
    if score > 70:
        level = "HIGH RISK"
    elif score > 40:
        level = "MODERATE"

    return f"Risk Score: {score} → {level}"


# ---------------- ALERTS PAGE ----------------
@app.route("/alerts")
def alerts():

    if "user" not in session:
        return redirect("/login")

    alerts = db.collection("alerts") \
        .order_by("time", direction=firestore.Query.DESCENDING) \
        .stream()

    data = [a.to_dict() for a in alerts]
    return render_template("alerts.html", alerts=data)


# ---------------- RUN ----------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)