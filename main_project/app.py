from flask import Flask, render_template, request, redirect, session, url_for, send_file
from models import db, User, Student, Marks
from flask_migrate import Migrate
from werkzeug.security import generate_password_hash, check_password_hash
import io
from reportlab.pdfgen import canvas
import os
from openpyxl import Workbook


# -------- APP SETUP --------
base_dir = os.path.abspath(os.path.dirname(__file__))
template_dir = os.path.join(base_dir, 'templates')

app = Flask(__name__, template_folder=template_dir)
app.secret_key = "secret"


app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///db.sqlite3'

db.init_app(app)
migrate = Migrate(app, db)

# -------- LOGIN --------
@app.route("/", methods=["GET", "POST"])
def login():
    if not User.query.first():
        return redirect(url_for("register"))

    if "user" in session:
        if session.get("role") == "admin":
            return redirect(url_for("dashboard"))
        else:
            return redirect(url_for("student_dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        user = User.query.filter_by(username=username).first()

        if user and check_password_hash(user.password, password):
            session["user"] = user.username
            session["user_id"] = user.id
            session["role"] = user.role

            if user.role == "admin":
                return redirect(url_for("dashboard"))
            else:
                return redirect(url_for("student_dashboard"))

        return render_template("login.html", error="Invalid Username or Password")

    return render_template("login.html", success=request.args.get("success"))


# -------- REGISTER --------
@app.route("/register", methods=["GET", "POST"])
@app.route("/register_student", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")
        role = request.form.get("role")

        existing = User.query.filter_by(username=username).first()
        if existing:
            return render_template("register.html", error="User already exists")

        hashed_password = generate_password_hash(password)

        new_user = User(
            username=username,
            password=hashed_password,
            role=role,
            photo=None
        )

        db.session.add(new_user)
        db.session.commit()

        if role == "student":
            student = Student(
                name=username,
                user_id=new_user.id
            )
            db.session.add(student)
            db.session.commit()

        return redirect(url_for("login", success="Account created successfully"))

    return render_template("register.html")

@app.route("/forgot", methods=["GET", "POST"])
def forgot():
    if request.method == "POST":
        username = request.form.get("username")
        new_password = request.form.get("password")

        user = User.query.filter_by(username=username).first()

        if not user:
            return render_template("forgot.html", error="User not found")

        user.password = generate_password_hash(new_password)
        db.session.commit()

        return redirect(url_for("login", success="Password updated"))

    return render_template("forgot.html")


# -------- DASHBOARD --------
@app.route('/dashboard')
def dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        return redirect(url_for("student_dashboard"))
    search = request.args.get("search") 

    search = request.args.get("search")

    if search:
        students = Student.query.filter(
            Student.name.ilike(f"%{search}%")
        ).all()
    else:
        students = Student.query.all()

    student_data = []

    for s in students:
        marks = Marks.query.filter_by(student_id=s.id).all()
        
        total = sum([m.marks for m in marks])
        percentage = total / len(marks) if marks else 0

        if percentage >= 75:
            grade = "A"
        elif percentage >= 50:
            grade = "B"
        else:
            grade = "Fail"
            
        latest_mark_id = marks[0].id if marks else None     

        student_data.append({
            "id": s.id,
            "name": s.name,
            "photo": s.photo,   # ✅ ADD THIS LINE
            "total": total,
            "percentage": round(percentage, 2),
            "grade": grade,
            "mark_id": latest_mark_id
        })
    # 👉 CALCULATE AVERAGE MARKS
    if student_data:
        avg_marks = sum([s["total"] for s in student_data]) / len(student_data)
    else:
        avg_marks = 0    

    # 👉 RANKING (INSIDE FUNCTION ✅)
    student_data = sorted(student_data, key=lambda x: x["total"], reverse=True)

    for i, s in enumerate(student_data):
        s["rank"] = i + 1

    # 👉 SUBJECT ANALYTICS (INSIDE FUNCTION ✅)
    from collections import defaultdict

    subject_totals = defaultdict(int)
    subject_counts = defaultdict(int)

    for s in students:
        marks = Marks.query.filter_by(student_id=s.id).all()
        for m in marks:
            subject_totals[m.subject] += m.marks
            subject_counts[m.subject] += 1

    subjects = list(subject_totals.keys())
    totals = [
        subject_totals[sub] / subject_counts[sub]
        for sub in subjects
    ]
    

    return render_template(
        'dashboard.html',
        data=student_data,
        subjects=subjects,
        totals=totals,
        avg_marks=round(avg_marks, 2)
    )

#SEARCH STUDENT    
from sqlalchemy import or_

@app.route('/search', methods=["GET", "POST"])
def search():
    if "user" not in session:
        return redirect(url_for("login"))

    results = []

    if request.method == "POST":
        keyword = request.form.get("keyword")

        print("KEYWORD:", keyword)  # DEBUG

        if keyword:
            results = Student.query.outerjoin(User).filter(
                or_(
                    Student.name.ilike(f"%{keyword.strip()}%"),
                    User.username.ilike(f"%{keyword.strip()}%")
                )
            ).all()

        print("RESULTS:", results)  # DEBUG

    return render_template("search.html", results=results)

#ADD STUDENT    
from werkzeug.utils import secure_filename
import os

# Upload folder config (KEEP THIS ABOVE ROUTE)
UPLOAD_FOLDER = "static/uploads"
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

# Create folder if not exists
if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)


# -------- ADD STUDENT --------
@app.route('/add_student', methods=["GET", "POST"])
def add_student():
    if request.method == "POST":
        name = request.form.get("name")
        file = request.files["photo"]

        filename = None

        if file and file.filename != "":
            filename = secure_filename(file.filename)
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))

        # 🔥 FIND USER FIRST
        user = User.query.filter_by(username=name).first()

        student = Student(
            name=name,
            photo=filename,
            user_id=user.id if user else None   # 🔥 THIS IS THE KEY FIX
        )

        db.session.add(student)
        db.session.commit()

        return redirect("/dashboard")

    return render_template("add_student.html")
# -------- EDIT STUDENT --------
@app.route('/edit_student/<int:id>', methods=["GET", "POST"])
def edit_student(id):
    student = Student.query.get(id)

    if request.method == "POST":
        student.name = request.form.get("name")

        file = request.files.get("photo")

        if file and file.filename != "":
            filename = file.filename
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], filename))
            student.photo = filename

        db.session.commit()
        return redirect(url_for("dashboard"))

    # ✅ THIS WAS MISSING (GET request)
    return render_template("edit_student.html", student=student)


# -------- DELETE STUDENT --------
@app.route('/delete_student/<int:id>')
def delete_student(id):
    student = Student.query.get(id)

    if student:
        marks = Marks.query.filter_by(student_id=id).all()
        for m in marks:
            db.session.delete(m)

        db.session.delete(student)
        db.session.commit()

    return redirect(url_for("dashboard"))

from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet

#---------------PDF----------
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER

@app.route('/pdf/<int:id>')
def pdf(id):
    buffer = io.BytesIO()

    doc = SimpleDocTemplate(buffer)
    elements = []

    styles = getSampleStyleSheet()

    # ✅ Custom Center Style
    center_style = ParagraphStyle(
        name="Center",
        parent=styles['Title'],
        alignment=TA_CENTER
    )

    student = Student.query.get(id)
    marks = Marks.query.filter_by(student_id=id).all()

    # ✅ Title
    elements.append(Paragraph("🎓 Student Result Report", center_style))
    elements.append(Spacer(1, 15))

    # ✅ Student Name
    elements.append(Paragraph(f"<b>Name:</b> {student.name}", styles['Normal']))
    elements.append(Spacer(1, 10))

    # ✅ Table Data
    data = [["Subject", "Marks"]]

    total = 0
    for m in marks:
        data.append([m.subject, m.marks])
        total += m.marks

    avg = total / len(marks) if marks else 0

    # ✅ Grade
    if avg >= 75:
        grade = "A"
    elif avg >= 50:
        grade = "B"
    else:
        grade = "Fail"

    # ✅ Add Summary
    data.append(["Total", total])
    data.append(["Average", round(avg, 2)])
    data.append(["Grade", grade])

    # ✅ Create Table
    table = Table(data, colWidths=[200, 100])

    # ✅ Style Table
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.darkblue),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),

        ('GRID', (0, 0), (-1, -1), 1, colors.black),

        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),

        ('BACKGROUND', (0, -3), (-1, -1), colors.lightgrey),

        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 10)
    ]))

    elements.append(table)

    elements.append(Spacer(1, 20))

    # ✅ Footer
    elements.append(Paragraph("Generated by Student Management System", styles['Italic']))

    # ✅ Build PDF
    doc.build(elements)

    buffer.seek(0)

    return send_file(buffer, as_attachment=True, download_name="result.pdf")
    
#ADD MARKS    
@app.route('/add_marks', methods=["GET", "POST"])
@app.route('/add_marks/<int:id>', methods=["GET", "POST"])
def add_marks(id=None):
    if "user" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "admin":
        return redirect(url_for("student_dashboard"))

    students = Student.query.all()

    if request.method == "POST":
        student_id = request.form.get("student_id")
        subject = request.form.get("subject")
        marks = request.form.get("marks")

        new_mark = Marks(
            student_id=student_id,
            subject=subject,
            marks=int(marks)
        )

        db.session.add(new_mark)
        db.session.commit()

        return redirect(url_for("dashboard"))

    return render_template(
        "add_marks.html",
        students=students,
        selected_id=id   # 🔥 pass selected student
    ) 
    
    
# -------- EDIT MARKS --------
@app.route('/edit_marks/<int:id>', methods=["GET", "POST"])
def edit_marks(id):
    mark = Marks.query.get(id)

    if not mark:
        return "Mark not found"

    if request.method == "POST":
        mark.subject = request.form.get("subject")
        mark.marks = int(request.form.get("marks"))

        db.session.commit()
        return redirect(url_for("dashboard"))

    return render_template("edit_marks.html", mark=mark) 

#RESULT STUDENT    
@app.route('/result/<int:id>')
def result(id):
    student = Student.query.get(id)
    marks = Marks.query.filter_by(student_id=id).all()

    total = sum([m.marks for m in marks])
    avg = total / len(marks) if marks else 0

    return render_template(
        "result.html",
        student=student,
        marks=marks,
        total=total,
        avg=avg
    )           

# -------- STUDENT DASHBOARD --------
@app.route('/student_dashboard')
def student_dashboard():
    if "user" not in session:
        return redirect(url_for("login"))

    if session.get("role") != "student":
        return redirect(url_for("dashboard"))

    student = Student.query.filter_by(user_id=session["user_id"]).first()

    if not student:
        return "No student record found"

    marks = Marks.query.filter_by(student_id=student.id).all()

    total = sum([m.marks for m in marks])
    avg = total / len(marks) if marks else 0

    return render_template(
        'student_dashboard.html',
        student=student,
        marks=marks,
        total=total,
        avg=avg
    )
  
    

@app.route("/export")
def export():
    wb = Workbook()
    ws = wb.active

    ws.append(["Name", "Subject", "Marks"])

    students = Student.query.all()

    for s in students:
        marks = Marks.query.filter_by(student_id=s.id).all()
        for m in marks:
            ws.append([s.name, m.subject, m.marks])

    file = "report.xlsx"
    wb.save(file)

    return send_file(file, as_attachment=True)    


# -------- LOGOUT --------
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# -------- RUN --------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()

        if not User.query.first():
            admin = User(
                username="admin",
                password=generate_password_hash("123"),
                role="admin"
            )
            db.session.add(admin)
            db.session.commit()

    app.run(debug=True)