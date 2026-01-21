from flask import Flask, render_template, request, redirect, url_for, session
from flask_sqlalchemy import SQLAlchemy
from flask_mail import Mail, Message
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///app.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = "swetha"

# ----------------- Flask-Mail Config -----------------
app.config['MAIL_SERVER'] = 'smtp.gmail.com'
app.config['MAIL_PORT'] = 587
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('MAIL_USERNAME')
app.config['MAIL_PASSWORD'] = os.getenv('MAIL_PASSWORD')

mail = Mail(app)
db = SQLAlchemy(app)

# ----------------- Admin Credentials -----------------
ADMIN_USERNAME = "admin"
ADMIN_PASSWORD = "admin123"

# ----------------- Database Models -----------------
class Patient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(100))

class Doctor(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    specialty = db.Column(db.String(100), nullable=False)

class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('patient.id'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctor.id'), nullable=False)
    date = db.Column(db.String(50), nullable=False)
    time = db.Column(db.String(50), nullable=False)
    status = db.Column(db.String(20), default='Booked')

    patient = db.relationship('Patient', backref='appointments')
    doctor = db.relationship('Doctor', backref='appointments')

# ----------------- Helper Functions -----------------
def send_email(to_email, subject, body):
    try:
        msg = Message(subject=subject,
                      sender=app.config['MAIL_USERNAME'],
                      recipients=[to_email])
        msg.body = body
        mail.send(msg)
        print(f"Email sent to {to_email}")
    except Exception as e:
        print(f"Failed to send email: {e}")

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not session.get('admin_logged_in'):
            return redirect(url_for('admin_login'))
        return f(*args, **kwargs)
    return decorated_function

# ----------------- Routes for Patients -----------------
@app.route('/')
def home():
    return render_template('home.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        hashed_password = generate_password_hash(password)
        new_patient = Patient(name=name, email=email, password=hashed_password)
        try:
            db.session.add(new_patient)
            db.session.commit()
            return "<h3 style='color:green;text-align:center;'>Registration successful! <a href='/login'>Login here</a></h3>"
        except IntegrityError:
            db.session.rollback()
            return "<h3 style='color:red;text-align:center;'>Email already exists!</h3>"
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        patient = Patient.query.filter_by(email=email).first()
        if patient and check_password_hash(patient.password, password):
            session['user_id'] = patient.id
            session['user_name'] = patient.name
            return redirect(url_for('dashboard'))
        else:
            return "<h3 style='color:red;text-align:center;'>Invalid Email or Password</h3>"
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    patient_id = session['user_id']
    appointments = Appointment.query.filter_by(patient_id=patient_id).all()
    return render_template('dashboard.html', appointments=appointments, patient_name=session['user_name'])

@app.route('/book', methods=['GET', 'POST'])
def book():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    doctors = Doctor.query.all()
    if request.method == 'POST':
        doctor_id = request.form['doctor_id']
        date = request.form['date']
        time = request.form['time']

        # Prevent double booking
        existing = Appointment.query.filter_by(doctor_id=doctor_id, date=date, time=time).first()
        if existing:
            return "<h3 style='color:red;text-align:center;'>This slot is already booked.</h3>"

        new_appointment = Appointment(patient_id=session['user_id'], doctor_id=doctor_id, date=date, time=time)
        db.session.add(new_appointment)
        db.session.commit()

        # Send confirmation email
        send_email(
            to_email=Patient.query.get(session['user_id']).email,
            subject="Appointment Confirmed",
            body=f"Your appointment with {Doctor.query.get(doctor_id).name} on {date} at {time} is confirmed."
        )
        return "<h3 style='color:green;text-align:center;'>Appointment booked successfully!</h3>"

    return render_template('book.html', doctors=doctors)

@app.route('/cancel/<int:appointment_id>')
def cancel_appointment(appointment_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    appointment = Appointment.query.get(appointment_id)
    if appointment and appointment.patient_id == session['user_id']:
        db.session.delete(appointment)
        db.session.commit()
        send_email(
            to_email=Patient.query.get(session['user_id']).email,
            subject="Appointment Cancelled",
            body=f"Your appointment with {Doctor.query.get(appointment.doctor_id).name} on {appointment.date} at {appointment.time} was cancelled."
        )
        return "<h3 style='color:green;text-align:center;'>Appointment cancelled!</h3>"
    return "<h3 style='color:red;text-align:center;'>Invalid operation!</h3>"

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('user_name', None)
    return redirect(url_for('home'))

# ----------------- Admin Routes -----------------
@app.route('/admin/login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
            session['admin_logged_in'] = True
            return redirect(url_for('admin_dashboard'))
        return "<h3 style='color:red;text-align:center;'>Invalid admin credentials</h3>"
    return render_template('admin_login.html')

@app.route('/admin/dashboard')
@admin_required
def admin_dashboard():
    doctors = Doctor.query.all()
    patients = Patient.query.all()
    appointments = Appointment.query.all()
    return render_template('admin_dashboard.html', doctors=doctors, patients=patients, appointments=appointments)

@app.route('/admin/add_doctor', methods=['GET', 'POST'])
@admin_required
def add_doctor():
    if request.method == 'POST':
        name = request.form['name']
        specialty = request.form['specialty']
        db.session.add(Doctor(name=name, specialty=specialty))
        db.session.commit()
        return redirect(url_for('admin_dashboard'))
    return render_template('add_doctor.html')

@app.route('/admin/delete_doctor/<int:doctor_id>')
@admin_required
def delete_doctor(doctor_id):
    doctor = Doctor.query.get(doctor_id)
    if doctor:
        db.session.delete(doctor)
        db.session.commit()
    return redirect(url_for('admin_dashboard'))

@app.route('/admin/logout')
@admin_required
def admin_logout():
    session.pop('admin_logged_in', None)
    return redirect(url_for('admin_login'))

# ----------------- Initialize DB -----------------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()

        # Pre-populate doctors if empty
        if Doctor.query.count() == 0:
            doctors = [
                Doctor(name="Dr. Smith", specialty="Cardiology"),
                Doctor(name="Dr. Lee", specialty="Dermatology"),
                Doctor(name="Dr. Patel", specialty="Neurology"),
                Doctor(name="Dr. Kumar", specialty="Orthopedics"),
                Doctor(name="Dr. Sharma", specialty="Pediatrics"),
                Doctor(name="Dr. Rao", specialty="Gastroenterology"),
                Doctor(name="Dr. Mehta", specialty="Oncology"),
                Doctor(name="Dr. Gupta", specialty="ENT"),
                Doctor(name="Dr. Iyer", specialty="Ophthalmology"),
                Doctor(name="Dr. Joshi", specialty="Psychiatry")
            ]
            db.session.add_all(doctors)
            db.session.commit()

    app.run(debug=True)

