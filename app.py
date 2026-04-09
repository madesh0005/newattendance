import os
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)

# --- DATABASE & PATH CONFIGURATION ---
# os.path.abspath is critical for hosting; it ensures the .db file is 
# created and found in the same folder as this script.
basedir = os.path.abspath(os.path.dirname(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'attendance.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'pec_attendance_system_secret'

db = SQLAlchemy(app)

# --- DATABASE MODELS ---

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    roll = db.Column(db.String(20), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    dept = db.Column(db.String(50), nullable=False)
    batch = db.Column(db.String(20), nullable=False) # e.g., 2022-2026
    sec = db.Column(db.String(10), nullable=False)

class Attendance(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    roll = db.Column(db.String(20), db.ForeignKey('student.roll'), nullable=False)
    date = db.Column(db.String(20), nullable=False) # Format: YYYY-MM-DD
    period = db.Column(db.String(5), nullable=False) # P1, P2... P8
    status = db.Column(db.String(10), nullable=False) # P, A, OD
    subject = db.Column(db.String(100))

# --- PAGE ROUTES ---

@app.route('/')
def admin_stats():
    """Renders the main Admin Dashboard."""
    return render_template('admin_stats.html')

@app.route('/faculty')
def faculty_mark():
    """Renders the Faculty Marking Portal."""
    return render_template('faculty_mark.html')

@app.route('/logout')
def logout():
    return "Logged out successfully", 200

# --- SHARED API ROUTES ---

@app.route('/api/admin/get_structure')
def get_structure():
    """Returns the Department -> Batch -> Section hierarchy for filter dropdowns."""
    # This can be made dynamic by querying the Student table for unique values
    structure = {
        "CSE": {
            "2022-2026": {"A": {}, "B": {}},
            "2023-2027": {"A": {}, "B": {}}
        },
        "IT": {
            "2022-2026": {"A": {}},
            "2024-2028": {"A": {}, "B": {}}
        },
        "ECE": {
            "2022-2026": {"A": {}, "B": {}, "C": {}}
        }
    }
    return jsonify(structure)

# --- ADMIN ANALYTICS API ---

@app.route('/api/admin/get_report')
def get_report():
    """Fetches attendance for a specific class on a specific date."""
    dept = request.args.get('dept')
    batch = request.args.get('batch')
    sec = request.args.get('sec')
    date = request.args.get('date')

    students = Student.query.filter_by(dept=dept, batch=batch, sec=sec).all()
    
    report = []
    for s in students:
        records = Attendance.query.filter_by(roll=s.roll, date=date).all()
        # Initialize periods with "-" (Pending)
        att_dict = {f"P{i}": {"status": "-", "subject": ""} for i in range(1, 9)}
        
        for r in records:
            att_dict[r.period] = {"status": r.status, "subject": r.subject}
            
        report.append({
            "roll": s.roll,
            "name": s.name,
            "attendance": att_dict
        })
    return jsonify(report)

@app.route('/api/admin/get_student_cumulative_stats')
def get_cumulative():
    """Calculates subject-wise attendance percentage for a single student."""
    roll = request.args.get('roll')
    records = Attendance.query.filter_by(roll=roll).all()
    
    stats = {}
    for r in records:
        if r.subject not in stats:
            stats[r.subject] = {"attended": 0, "total": 0}
        stats[r.subject]["total"] += 1
        # Include OD as 'Attended'
        if r.status in ['P', 'OD', 'Present']:
            stats[r.subject]["attended"] += 1
            
    return jsonify(stats)

# --- FACULTY MARKING API ---

@app.route('/api/faculty/get_students')
def get_faculty_students():
    """Fetches list of student names/rolls for the marking screen."""
    dept = request.args.get('dept')
    sec = request.args.get('sec')
    batch = request.args.get('batch', '2022-2026')
    
    students = Student.query.filter_by(dept=dept, sec=sec, batch=batch).all()
    return jsonify([{"roll": s.roll, "name": s.name} for s in students])

@app.route('/api/faculty/submit_attendance', methods=['POST'])
def submit_attendance():
    """Bulk records attendance for a whole class for one period."""
    data = request.json
    try:
        date = data.get('date')
        period = data.get('period')
        subject = data.get('subject')
        attendance_entries = data.get('attendance') # List of {roll, status}

        for entry in attendance_entries:
            # Upsert logic: Update if existing, otherwise create
            record = Attendance.query.filter_by(roll=entry['roll'], date=date, period=period).first()
            if record:
                record.status = entry['status']
                record.subject = subject
            else:
                new_rec = Attendance(
                    roll=entry['roll'], date=date, period=period,
                    status=entry['status'], subject=subject
                )
                db.session.add(new_rec)
        
        db.session.commit()
        return jsonify({"status": "success"})
    except Exception as e:
        db.session.rollback()
        return jsonify({"status": "error", "message": str(e)}), 500

# --- SERVER INITIALIZATION ---

if __name__ == '__main__':
    with app.app_context():
        # Auto-create tables on start
        db.create_all()
        
        # Seed dummy data if Student table is empty
        if not Student.query.first():
            demo_students = [
                Student(roll="22CS001", name="Arun Kumar", dept="CSE", batch="2022-2026", sec="A"),
                Student(roll="22CS002", name="Bhavya S", dept="CSE", batch="2022-2026", sec="A")
            ]
            db.session.bulk_save_objects(demo_students)
            db.session.commit()
            print("Database initialized with demo students.")

    # Note: Use Gunicorn for production instead of app.run()
    app.run(debug=True)
