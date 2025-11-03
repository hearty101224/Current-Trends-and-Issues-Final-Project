from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from config import db_config
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'your_secret_key'

UPLOAD_FOLDER = 'static/uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER


# ---------------------------
# DATABASE CONNECTION
# ---------------------------
def get_db_connection():
    return mysql.connector.connect(**db_config)


# ---------------------------
# HOME
# ---------------------------
@app.route('/')
def index():
    return render_template('index.html')


# ---------------------------
# REGISTER
# ---------------------------
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("INSERT INTO users (name, email, password, role) VALUES (%s,%s,%s,%s)",
                    (name, email, password, role))
        conn.commit()
        cur.close()
        conn.close()
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


# ---------------------------
# LOGIN
# ---------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM users WHERE email=%s AND password=%s", (email, password))
        user = cur.fetchone()
        cur.close()
        conn.close()

        if user:
            session['user_id'] = user['id']
            session['role'] = user['role']
            session['name'] = user['name']
            if user['role'] == 'teacher':
                return redirect(url_for('teacher_dashboard'))
            else:
                return redirect(url_for('student_dashboard'))
        else:
            flash('Invalid email or password', 'danger')
    return render_template('login.html')


# ---------------------------
# DASHBOARDS
# ---------------------------
@app.route('/teacher_dashboard')
def teacher_dashboard():
    if 'role' in session and session['role'] == 'teacher':
        return render_template('teacher_dashboard.html', name=session['name'])
    return redirect(url_for('login'))


@app.route('/student_dashboard')
def student_dashboard():
    if 'role' in session and session['role'] == 'student':
        return render_template('student_dashboard.html', name=session['name'])
    return redirect(url_for('login'))


# ---------------------------
# UPLOAD MATERIAL
# ---------------------------
@app.route('/upload_material', methods=['GET', 'POST'])
def upload_material():
    if 'role' in session and session['role'] == 'teacher':
        if request.method == 'POST':
            title = request.form['title']
            file = request.files['file']
            if file:
                filename = file.filename
                filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(filepath)

                conn = get_db_connection()
                cur = conn.cursor()
                cur.execute("INSERT INTO materials (title, filename, uploaded_by) VALUES (%s,%s,%s)",
                            (title, filename, session['user_id']))
                conn.commit()
                cur.close()
                conn.close()
                flash('Material uploaded successfully!', 'success')
                return redirect(url_for('teacher_dashboard'))
        return render_template('upload_material.html')
    return redirect(url_for('login'))


# ---------------------------
# DELETE MATERIAL
# ---------------------------
@app.route('/delete_material/<int:material_id>')
def delete_material(material_id):
    if 'role' not in session or session['role'] != 'teacher':
        flash('Unauthorized access.', 'danger')
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT filename FROM materials WHERE id = %s AND uploaded_by = %s", (material_id, session['user_id']))
    material = cur.fetchone()

    if not material:
        flash('Material not found or you do not have permission to delete it.', 'warning')
        cur.close()
        conn.close()
        return redirect(url_for('materials'))

    # Delete the file from storage
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], material['filename'])
    if os.path.exists(file_path):
        os.remove(file_path)

    # Delete the record from database
    cur.execute("DELETE FROM materials WHERE id = %s", (material_id,))
    conn.commit()
    cur.close()
    conn.close()

    flash('Material deleted successfully!', 'success')
    return redirect(url_for('materials'))


# ---------------------------
# VIEW MATERIALS
# ---------------------------
@app.route('/materials')
def materials():
    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT m.*, u.name as uploader FROM materials m JOIN users u ON m.uploaded_by = u.id")
    data = cur.fetchall()

    for d in data:
        if d.get('uploaded_at'):
            try:
                d['uploaded_at'] = d['uploaded_at'].strftime("%b %d, %Y • %I:%M %p")
            except:
                pass

    cur.close()
    conn.close()
    return render_template('materials.html', materials=data)


# ---------------------------
# DISCUSSION FORUM
# ---------------------------
@app.route('/discussion/<int:material_id>', methods=['GET', 'POST'])
def discussion(material_id):
    if 'user_id' not in session:
        flash('Please log in first.', 'warning')
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    if request.method == 'POST':
        message = request.form['message']
        parent_id = request.form.get('parent_id')
        cur.execute("""
            INSERT INTO discussions (material_id, user_id, message, parent_id)
            VALUES (%s, %s, %s, %s)
        """, (material_id, session['user_id'], message, parent_id))
        conn.commit()
        flash('Your comment was posted!', 'success')

    cur.execute("SELECT * FROM materials WHERE id = %s", (material_id,))
    material = cur.fetchone()
    if material and material.get('uploaded_at'):
        try:
            material['uploaded_at'] = material['uploaded_at'].strftime("%b %d, %Y • %I:%M %p")
        except:
            pass

    cur.execute("""
        SELECT d.*, u.name AS user_name, u.role
        FROM discussions d
        JOIN users u ON d.user_id = u.id
        WHERE d.material_id = %s
        ORDER BY d.posted_at ASC
    """, (material_id,))
    all_comments = cur.fetchall()

    for c in all_comments:
        if c.get('posted_at'):
            try:
                c['posted_at'] = c['posted_at'].strftime("%b %d, %Y • %I:%M %p")
            except:
                pass

    # Build threaded replies
    comment_dict = {c['id']: c for c in all_comments}
    for c in all_comments:
        c['replies'] = []
    root_comments = []
    for c in all_comments:
        if c['parent_id']:
            parent = comment_dict.get(c['parent_id'])
            if parent:
                parent['replies'].append(c)
        else:
            root_comments.append(c)

    cur.close()
    conn.close()
    return render_template('discussion.html', material=material, comments=root_comments)


# ---------------------------
# ANALYTICS DASHBOARD
# ---------------------------
@app.route('/analytics')
def analytics():
    if 'user_id' not in session:
        flash('Please log in first.', 'warning')
        return redirect(url_for('login'))

    conn = get_db_connection()
    cur = conn.cursor(dictionary=True)

    cur.execute("SELECT role, COUNT(*) AS count FROM users GROUP BY role")
    user_stats = cur.fetchall()

    cur.execute("""
        SELECT u.name AS teacher, COUNT(m.id) AS uploads
        FROM materials m
        JOIN users u ON m.uploaded_by = u.id
        WHERE u.role = 'teacher'
        GROUP BY u.id
    """)
    upload_stats = cur.fetchall()

    cur.close()
    conn.close()
    return render_template('analytics.html', user_stats=user_stats, upload_stats=upload_stats)


# ---------------------------
# LOGOUT
# ---------------------------
@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out successfully', 'info')
    return redirect(url_for('index'))


# ---------------------------
# RUN APP
# ---------------------------
if __name__ == '__main__':
    app.run(debug=True)
