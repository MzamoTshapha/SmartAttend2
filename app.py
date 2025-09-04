import face_recognition
import cv2
import os
import numpy as np
import io
import sqlite3
from PIL import Image
# --- Add these imports ---
from flask import Flask, request, jsonify, render_template, send_from_directory, session, redirect, url_for
# ------------------------
import datetime
import csv
from flask import make_response

# Configure Flask with proper static and template folders
app = Flask(__name__,
           static_folder='static',
           template_folder='templates')

# --- Add Secret Key for Sessions (CHANGE THIS IN PRODUCTION!) ---
app.secret_key = 'your_very_secret_key_here_change_this_f6c9e3b4a2d81750123456789' # TODO: Change this!
# -----------------------------------------------------------------

# Configuration
KNOWN_FACES_DIR = "known_faces"
TOLERANCE = 0.38
DATABASE = 'students.db'

# Create directories if they don't exist
os.makedirs(KNOWN_FACES_DIR, exist_ok=True)
os.makedirs('static', exist_ok=True)
os.makedirs('templates', exist_ok=True)
print(f"Known faces directory: {os.path.abspath(KNOWN_FACES_DIR)}")

# --- Add login_required decorator ---
def login_required(f):
    from functools import wraps
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session or not session['logged_in']:
            # Redirect to login page if not logged in
            # Pass the original requested URL to redirect back after login (optional enhancement)
            return redirect(url_for('login_page'))
        return f(*args, **kwargs)
    return decorated_function
# ------------------------------------

def init_db():
    """Initialize the database with required tables"""
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    # Create students table (existing)
    c.execute('''CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                face_image_path TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')

    # Create attendance table (NEW)
    c.execute('''CREATE TABLE IF NOT EXISTS attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id TEXT NOT NULL,
                date TEXT NOT NULL,
                time TEXT NOT NULL,
                status TEXT NOT NULL,  -- 'Present' or 'Absent'
                marks INTEGER DEFAULT 5,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(student_id, date))''')

    conn.commit()
    conn.close()
    print("Database initialized successfully")

def get_db_connection():
    """Create and return a database connection"""
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def load_known_faces():
    """Load known faces from database and directory"""
    encodings = []
    names = []
    student_ids = []
    emails = []

    conn = get_db_connection()
    students = conn.execute('SELECT * FROM students').fetchall()
    conn.close()

    for student in students:
        image_path = student['face_image_path']

        if os.path.exists(image_path):
            try:
                image = face_recognition.load_image_file(image_path)
                face_encodings = face_recognition.face_encodings(image)

                if face_encodings:
                    encodings.append(face_encodings[0])
                    names.append(student['name'])
                    student_ids.append(student['student_id'])
                    emails.append(student['email'])
                    print(f"Loaded: {student['name']} (ID: {student['student_id']})")
                else:
                    print(f"No face found in {image_path}")
            except Exception as e:
                print(f"Error loading {image_path}: {str(e)}")
        else:
            print(f"Image file not found: {image_path}")

    return encodings, names, student_ids, emails

# Add this function to mark attendance
def mark_attendance(student_id, name, status="Present", marks=5):
    """Mark attendance for a student"""
    today = datetime.date.today().strftime('%Y-%m-%d')
    current_time = datetime.datetime.now().strftime('%H:%M:%S')

    conn = get_db_connection()

    try:
        # Check if attendance already exists for today
        existing = conn.execute(
            'SELECT * FROM attendance WHERE student_id = ? AND date = ?',
            (student_id, today)
        ).fetchone()

        if existing:
            # Don't update if already marked
            print(f"Attendance already marked for {student_id} today")
            return False

        # Insert new attendance record
        conn.execute(
            'INSERT INTO attendance (student_id, date, time, status, marks) VALUES (?, ?, ?, ?, ?)',
            (student_id, today, current_time, status, marks)
        )
        conn.commit()
        print(f"Attendance marked for {name} ({student_id}): {status}")
        return True

    except Exception as e:
        print(f"Error marking attendance: {str(e)}")
        return False
    finally:
        conn.close()

# Add this function to mark absent students
def mark_absent_students():
    """Mark all registered students as absent if not already marked for today"""
    today = datetime.date.today().strftime('%Y-%m-%d')

    conn = get_db_connection()

    try:
        # Get all registered students
        students = conn.execute('SELECT student_id, name FROM students').fetchall()

        for student in students:
            student_id = student['student_id']
            name = student['name']

            # Check if attendance already exists for today
            existing = conn.execute(
                'SELECT * FROM attendance WHERE student_id = ? AND date = ?',
                (student_id, today)
            ).fetchone()

            if not existing:
                # Mark as absent
                current_time = datetime.datetime.now().strftime('%H:%M:%S')
                conn.execute(
                    'INSERT INTO attendance (student_id, date, time, status, marks) VALUES (?, ?, ?, ?, ?)',
                    (student_id, today, current_time, 'Absent', 0)  # 0 marks for absent
                )
                print(f"Marked {name} ({student_id}) as Absent")

        conn.commit()
        return True

    except Exception as e:
        print(f"Error marking absent students: {str(e)}")
        return False
    finally:
        conn.close()

# Initialize database
init_db()

# Load known faces
known_encodings, known_names, known_student_ids, known_emails = load_known_faces()
print(f"Loaded {len(known_encodings)} known faces from {len(known_names)} students")

# --- NEW LOGIN/LOGOUT ROUTES ---

@app.route('/login', methods=['GET', 'POST'])
def login_page():
    """Serve the login page and handle login logic"""
    if request.method == 'POST':
        # Get form data
        username = request.form.get('username')
        password = request.form.get('password')
        # In a real app, you'd get the role from the form or determine it
        # For this example, we'll use a simple check and default to lecturer
        # You might need to adjust how role is determined or passed from the frontend

        # --- DEMO CREDENTIAL CHECK (Replace with database check) ---
        # Define valid credentials (in practice, store hashed passwords in DB)
        valid_credentials = {
            'admin': {'username': 'admin', 'password': 'admin123'},
            'lecturer': {'username': 'lecturer', 'password': 'lecturer123'}
        }

        # Determine role (simple logic for demo - check both)
        # A better way is to have a hidden input in the login form for role
        role = None
        if username == valid_credentials['admin']['username'] and password == valid_credentials['admin']['password']:
            role = 'admin'
        elif username == valid_credentials['lecturer']['username'] and password == valid_credentials['lecturer']['password']:
            role = 'lecturer'

        if role:
            # Login successful
            session['logged_in'] = True
            session['username'] = username
            session['role'] = role
            # Redirect to dashboard or a default page after login
            return redirect(url_for('dashboard_page'))
        else:
            # Invalid credentials
            return render_template('login.html', error_message="Invalid username or password.")

    # If GET request or login failed, display the login form
    error_message = request.args.get('error_message', '')
    return render_template('login.html', error_message=error_message)

@app.route('/logout')
def logout():
    """Log the user out"""
    session.clear() # Clear all session data
    return redirect(url_for('login_page'))

# --- END LOGIN/LOGOUT ROUTES ---

# --- MODIFIED EXISTING ROUTES WITH @login_required ---



@app.route('/api/students/<student_id>', methods=['DELETE'])
@login_required
def delete_student(student_id):
    """Delete a student by ID"""
    try:
        conn = get_db_connection()
        
        # First, get the student's image path
        student = conn.execute(
            'SELECT face_image_path FROM students WHERE student_id = ?', 
            (student_id,)
        ).fetchone()
        
        if not student:
            return jsonify({"error": "Student not found"}), 404
            
        image_path = student['face_image_path']
        
        # Delete from database
        conn.execute('DELETE FROM students WHERE student_id = ?', (student_id,))
        conn.execute('DELETE FROM attendance WHERE student_id = ?', (student_id,))  # Also delete attendance records
        conn.commit()
        conn.close()
        
        # Delete face image file if it exists
        if image_path and os.path.exists(image_path):
            try:
                os.remove(image_path)
            except Exception as e:
                print(f"Warning: Could not delete image file {image_path}: {str(e)}")
        
        # Reload known faces
        global known_encodings, known_names, known_student_ids, known_emails
        known_encodings, known_names, known_student_ids, known_emails = load_known_faces()
        
        return jsonify({
            "status": "success", 
            "message": f"Student {student_id} deleted successfully"
        })
        
    except Exception as e:
        import traceback
        print(f"Error deleting student: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to delete student"}), 500





# Make the root URL redirect to the login page initially
@app.route('/')
def index():
    """Redirect to login page"""
    return redirect(url_for('login_page'))

@app.route('/dashboard')
@login_required
def dashboard_page():
    """Serve the dashboard page"""
    # Pass user info to template if needed
    return render_template('dashboard.html', user=session)

@app.route('/recognition') # Changed route name to match your navigation
@login_required
def recognition_page():
    """Serve the face recognition page"""
    return render_template('index.html', user=session)

@app.route('/register')
@login_required
def registration_page():
    """Serve the student registration page"""
    # Role check can be done in template or here
    # For now, pass role info to template
    return render_template('register.html', user=session)

@app.route('/attendance')
@login_required
def attendance_page():
    """Serve the attendance records page"""
    return render_template('attendance.html', user=session)

@app.route('/students')
@login_required
def students_page():
    """Serve the registered students page"""
    return render_template('registeredStudents.html', user=session)

# --- API ROUTES (Protected by login_required if they are accessed via frontend that requires login) ---
# Note: API routes might need different protection logic if accessed by external services
# For simplicity, we'll protect them too. Adjust as needed.

@app.route('/api/students', methods=['GET'])
@login_required
def get_registered_students():
    """Get all registered students"""
    try:
        conn = get_db_connection()
        students = conn.execute('SELECT * FROM students ORDER BY created_at DESC').fetchall()
        conn.close()

        # Convert to list of dictionaries
        students_list = []
        for student in students:
            students_list.append({
                'id': student['id'],
                'student_id': student['student_id'],
                'name': student['name'],
                'email': student['email'],
                'created_at': student['created_at']
            })

        return jsonify({
            'status': 'success',
            'students': students_list
        })

    except Exception as e:
        import traceback
        print(f"Error fetching students: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to fetch students"}), 500

@app.route('/api/recognize', methods=['POST'])
@login_required
def recognize():
    """Recognize faces and return student information"""
    if 'frame' not in request.files:
        return jsonify({"error": "No frame provided"}), 400

    file = request.files['frame']

    try:
        # Convert image to RGB
        image_bytes = file.read()
        image = Image.open(io.BytesIO(image_bytes))
        rgb_image = np.array(image)

        # Process image
        small_frame = cv2.resize(rgb_image, (0, 0), fx=0.25, fy=0.25)
        face_locations = face_recognition.face_locations(small_frame)
        face_encodings = face_recognition.face_encodings(small_frame, face_locations)

        results = []

        for (top, right, bottom, left), face_encoding in zip(face_locations, face_encodings):
            # Scale back up face locations
            top *= 4
            right *= 4
            bottom *= 4
            left *= 4

            # Compare with known faces
            matches = face_recognition.compare_faces(known_encodings, face_encoding, tolerance=TOLERANCE)
            student_id = None
            name = "Unknown"
            email = ""
            confidence = 0

            if True in matches:
                face_distances = face_recognition.face_distance(known_encodings, face_encoding)
                best_match_index = np.argmin(face_distances)

                if matches[best_match_index]:
                    name = known_names[best_match_index]
                    student_id = known_student_ids[best_match_index]
                    email = known_emails[best_match_index]
                    confidence = max(0, int((1 - face_distances[best_match_index]) * 100))

                    # ✅ Mark attendance automatically when face is recognized
                    if student_id:
                        mark_attendance(student_id, name, "Present", 5)

            results.append({
                "name": name,
                "student_id": student_id,
                "email": email,
                "confidence": confidence,
                "bbox": [int(left), int(top), int(right), int(bottom)]
            })

        return jsonify({
            "faces": results,
            "status": "success"
        })

    except Exception as e:
        import traceback
        print(f"Error processing image: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": str(e)}), 500

@app.route('/api/register', methods=['POST'])
@login_required
def register_student():
    """Register a new student with face and details"""
    # Example of role check within an API route (optional, UI check is primary)
    # if session.get('role') != 'admin':
    #     return jsonify({"error": "Access denied. Admins only."}), 403

    if 'frame' not in request.files:
        return jsonify({"error": "No frame provided"}), 400
    if 'student_id' not in request.form or 'name' not in request.form or 'email' not in request.form:
        return jsonify({"error": "Missing required student information"}), 400

    student_id = request.form['student_id'].strip()
    name = request.form['name'].strip()
    email = request.form['email'].strip()
    file = request.files['frame']

    # Validate inputs
    if not student_id or not name or not email:
        return jsonify({"error": "All fields are required"}), 400

    # Basic email validation
    if '@' not in email or '.' not in email:
        return jsonify({"error": "Invalid email format"}), 400

    # Sanitize inputs
    safe_student_id = "".join(c for c in student_id if c.isalnum() or c in " _-")[:20].strip()
    safe_name = "".join(c for c in name if c.isalnum() or c in " _-")[:50].strip()
    safe_email = email[:100].strip().lower()

    if not safe_student_id or not safe_name:
        return jsonify({"error": "Invalid student ID or name format"}), 400

    try:
        # Process image to verify face exists
        image_bytes = file.read()
        image = Image.open(io.BytesIO(image_bytes))
        rgb_image = np.array(image)

        # Check for faces
        face_encodings = face_recognition.face_encodings(rgb_image)
        if not face_encodings:
            return jsonify({"error": "No face detected in image"}), 400

        # Save image with student ID
        image_filename = f"{safe_student_id}.jpg"
        image_path = os.path.join(KNOWN_FACES_DIR, image_filename)
        image.save(image_path, "JPEG", quality=95)#------------------------------------------------------------------

        # Store in database
        conn = get_db_connection()

        try:
            # Check if student ID already exists
            existing = conn.execute('SELECT * FROM students WHERE student_id = ?',
                                  (safe_student_id,)).fetchone()

            if existing:
                # Update existing record
                conn.execute('UPDATE students SET name = ?, email = ?, face_image_path = ? WHERE student_id = ?',
                           (safe_name, safe_email, image_path, safe_student_id))
                message = f"Student record updated: {safe_name} (ID: {safe_student_id})"
            else:
                # Insert new record
                conn.execute('INSERT INTO students (student_id, name, email, face_image_path) VALUES (?, ?, ?, ?)',
                           (safe_student_id, safe_name, safe_email, image_path))
                message = f"Student registered: {safe_name} (ID: {safe_student_id})"

            conn.commit()
        except sqlite3.IntegrityError:
            conn.close()
            return jsonify({"error": "Student ID already exists"}), 400
        finally:
            conn.close()

        # Reload known faces
        global known_encodings, known_names, known_student_ids, known_emails
        known_encodings, known_names, known_student_ids, known_emails = load_known_faces()

        return jsonify({
            "status": "success",
            "message": message,
            "student_id": safe_student_id,
            "name": safe_name,
            "email": safe_email
        })

    except Exception as e:
        import traceback
        print(f"Registration error: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to process registration"}), 500

# ✅ NEW ATTENDANCE ROUTES:

@app.route('/api/attendance', methods=['POST'])
@login_required
def mark_attendance_api():
    """API endpoint to mark attendance when face is recognized"""
    try:
        data = request.get_json()
        student_id = data.get('student_id')
        name = data.get('name')
        status = data.get('status', 'Present')
        marks = data.get('marks', 5)

        if not student_id or not name:
            return jsonify({"error": "Missing student information"}), 400

        # Mark attendance
        success = mark_attendance(student_id, name, status, marks)

        if success:
            return jsonify({"status": "success", "message": f"Attendance marked for {name}"})
        else:
            return jsonify({"status": "info", "message": f"Attendance already marked for {name} today"})

    except Exception as e:
        import traceback
        print(f"Error marking attendance: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to mark attendance"}), 500

@app.route('/api/attendance/records', methods=['GET'])
@login_required
def get_attendance_records():
    """Get attendance records with optional filters"""
    try:
        date_filter = request.args.get('date')
        search_filter = request.args.get('search')
        status_filter = request.args.get('status')

        conn = get_db_connection()

        # Build query with filters
        query = '''
            SELECT a.*, s.name
            FROM attendance a
            JOIN students s ON a.student_id = s.student_id
        '''
        params = []

        conditions = []
        if date_filter:
            conditions.append("a.date = ?")
            params.append(date_filter)
        if search_filter:
            conditions.append("(s.name LIKE ? OR s.student_id LIKE ?)")
            params.extend([f"%{search_filter}%", f"%{search_filter}%"])
        if status_filter and status_filter != 'All Status' and status_filter != '':
            conditions.append("a.status = ?")
            params.append(status_filter)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY a.date DESC, a.time DESC"

        records = conn.execute(query, params).fetchall()
        conn.close()

        # Convert to list of dictionaries
        records_list = []
        for record in records:
            records_list.append({
                'id': record['id'],
                'student_id': record['student_id'],
                'name': record['name'],
                'date': record['date'],
                'time': record['time'],
                'status': record['status'],
                'marks': record['marks']
            })

        return jsonify({
            'status': 'success',
            'records': records_list
        })

    except Exception as e:
        import traceback
        print(f"Error fetching attendance records: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to fetch attendance records"}), 500

@app.route('/api/attendance/mark-absent', methods=['POST'])
@login_required
def mark_absent_api():
    """API endpoint to mark all absent students"""
    try:
        success = mark_absent_students()
        if success:
            return jsonify({"status": "success", "message": "All absent students marked"})
        else:
            return jsonify({"error": "Failed to mark absent students"}), 500
    except Exception as e:
        import traceback
        print(f"Error marking absent students: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to mark absent students"}), 500

@app.route('/api/attendance/export', methods=['GET'])
@login_required
def export_attendance():
    """Export attendance data as CSV"""
    try:
        from_date = request.args.get('from_date')
        to_date = request.args.get('to_date')

        conn = get_db_connection()

        # Build query with date range
        query = '''
            SELECT a.*, s.name, s.email
            FROM attendance a
            JOIN students s ON a.student_id = s.student_id
        '''
        params = []

        conditions = []
        if from_date:
            conditions.append("a.date >= ?")
            params.append(from_date)
        if to_date:
            conditions.append("a.date <= ?")
            params.append(to_date)

        if conditions:
            query += " WHERE " + " AND ".join(conditions)

        query += " ORDER BY a.date DESC, a.time DESC"

        records = conn.execute(query, params).fetchall()
        conn.close()

        # Create CSV
        output = io.StringIO()
        writer = csv.writer(output)

        # Write header
        writer.writerow(['Student ID', 'Name', 'Email', 'Date', 'Time', 'Status', 'Marks'])

        # Write data
        for record in records:
            writer.writerow([
                record['student_id'],
                record['name'],
                record['email'],
                record['date'],
                record['time'],
                record['status'],
                record['marks']
            ])

        # Create response
        csv_data = output.getvalue()
        output.close()

        response = make_response(csv_data)
        response.headers['Content-Type'] = 'text/csv'
        response.headers['Content-Disposition'] = 'attachment; filename=attendance_export.csv'

        return response

    except Exception as e:
        import traceback
        print(f"Error exporting attendance: {str(e)}")
        print(traceback.format_exc())
        return jsonify({"error": "Failed to export attendance data"}), 500

# Serve static files (CSS, JS, images)
@app.route('/static/<path:filename>')
def static_files(filename):
    return send_from_directory('static', filename)

if __name__ == "__main__":
    app.run(debug=True, port=5000, threaded=False)
