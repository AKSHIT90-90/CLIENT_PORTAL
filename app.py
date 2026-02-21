from flask import Flask, render_template, request, redirect, url_for, send_from_directory, flash
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'supersecretkey'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///database.db'
app.config['UPLOAD_FOLDER'] = 'uploads'

db = SQLAlchemy(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"

# ================= MODELS =================

class User(db.Model, UserMixin):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(100), unique=True)
    password = db.Column(db.String(200))
    role = db.Column(db.String(20))  # admin / client

class Document(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(200))
    status = db.Column(db.String(50), default="Submitted")
    version = db.Column(db.Integer, default=1)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    uploaded_by = db.Column(db.String(100))

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    document_id = db.Column(db.Integer)
    user_email = db.Column(db.String(100))
    text = db.Column(db.Text)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

class AuditLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    action = db.Column(db.String(200))
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# ================= ROUTES =================

@app.route('/')
def home():
    return redirect(url_for('login'))

@app.route('/register', methods=['GET','POST'])
def register():
    if request.method == "POST":
        email = request.form.get('email')
        password = request.form.get('password')
        role = request.form.get('role')

        if User.query.filter_by(email=email).first():
            flash("Email already exists")
            return redirect(url_for('register'))

        hashed = generate_password_hash(password)
        user = User(email=email, password=hashed, role=role)
        db.session.add(user)
        db.session.commit()

        flash("Account created!")
        return redirect(url_for('login'))

    return render_template('register.html')

@app.route('/login', methods=['GET','POST'])
def login():
    if request.method == "POST":
        email = request.form.get('email')
        password = request.form.get('password')

        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password, password):
            login_user(user)
            return redirect(url_for('dashboard'))
        flash("Invalid credentials")

    return render_template('login.html')

@app.route('/dashboard', methods=['GET','POST'])
@login_required
def dashboard():

    if request.method == "POST" and current_user.role == "admin":
        file = request.files['file']
        if file:
            existing = Document.query.filter_by(filename=file.filename).order_by(Document.version.desc()).first()
            version = 1
            if existing:
                version = existing.version + 1

            filepath = os.path.join(app.config['UPLOAD_FOLDER'], file.filename)
            file.save(filepath)

            doc = Document(filename=file.filename,
                           version=version,
                           uploaded_by=current_user.email)

            db.session.add(doc)
            db.session.commit()

            log = AuditLog(action=f"{current_user.email} uploaded {file.filename} v{version}")
            db.session.add(log)
            db.session.commit()

            flash("File uploaded successfully!")

    documents = Document.query.all()

    total = Document.query.count()
    approved = Document.query.filter_by(status="Approved").count()
    pending = Document.query.filter_by(status="Submitted").count()

    return render_template('dashboard.html',
                           documents=documents,
                           total=total,
                           approved=approved,
                           pending=pending)

@app.route('/document/<int:id>', methods=['GET','POST'])
@login_required
def document_view(id):
    doc = Document.query.get(id)

    if request.method == "POST":
        text = request.form.get('comment')
        comment = Comment(document_id=id,
                          user_email=current_user.email,
                          text=text)
        db.session.add(comment)
        db.session.commit()

    comments = Comment.query.filter_by(document_id=id).all()
    return render_template('document.html', doc=doc, comments=comments)

@app.route('/approve/<int:id>')
@login_required
def approve(id):
    if current_user.role != "client":
        return "Unauthorized"

    doc = Document.query.get(id)
    doc.status = "Approved"
    db.session.commit()

    log = AuditLog(action=f"{current_user.email} approved {doc.filename}")
    db.session.add(log)
    db.session.commit()

    return redirect(url_for('dashboard'))

@app.route('/reject/<int:id>')
@login_required
def reject(id):
    if current_user.role != "client":
        return "Unauthorized"

    doc = Document.query.get(id)
    doc.status = "Changes Requested"
    db.session.commit()

    log = AuditLog(action=f"{current_user.email} requested changes on {doc.filename}")
    db.session.add(log)
    db.session.commit()

    return redirect(url_for('dashboard'))

@app.route('/logs')
@login_required
def logs():
    logs = AuditLog.query.all()
    return render_template('logs.html', logs=logs)

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

@app.route('/logout')
def logout():
    logout_user()
    return redirect(url_for('login'))

if __name__ == "__main__":
    os.makedirs("uploads", exist_ok=True)
    with app.app_context():
        db.create_all()
    if __name__ == "__main__":
        app.run()