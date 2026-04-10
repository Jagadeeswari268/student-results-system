from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin

db = SQLAlchemy()


class User(UserMixin, db.Model):   
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True)  # 🔥 unique user
    password = db.Column(db.String(100))
    role = db.Column(db.String(20), default='student')  # admin/student


class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    photo = db.Column(db.String(200))


class Marks(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey('student.id'))  # 🔥 FIXED
    subject = db.Column(db.String(100))
    marks = db.Column(db.Integer)