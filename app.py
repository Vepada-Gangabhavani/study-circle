import os
from datetime import datetime
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
import json
from functools import wraps

app = Flask(__name__)
app.config['SECRET_KEY'] = 'study-circle-secret-key-2023'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///study_circle.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['ALLOWED_EXTENSIONS'] = {'pdf', 'png', 'jpg', 'jpeg', 'doc', 'docx', 'txt', 'ppt', 'pptx'}

# Initialize database
db = SQLAlchemy(app)

# Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    bio = db.Column(db.Text)
    skills = db.Column(db.String(200))
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class StudyGroup(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text)
    subject = db.Column(db.String(100))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    created_by = db.Column(db.Integer, db.ForeignKey('user.id'))
    
    # Relationships
    members = db.relationship('User', secondary='group_member', back_populates='groups')
    resources = db.relationship('Resource', backref='group', lazy=True)
    creator = db.relationship('User', backref='created_groups')

class GroupMember(db.Model):
    __tablename__ = 'group_member'
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('study_group.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    joined_at = db.Column(db.DateTime, default=datetime.utcnow)
    role = db.Column(db.String(20), default='member')

User.groups = db.relationship('StudyGroup', secondary='group_member', back_populates='members')

class Resource(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    file_path = db.Column(db.String(300))
    url = db.Column(db.String(300))
    resource_type = db.Column(db.String(50))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    group_id = db.Column(db.Integer, db.ForeignKey('study_group.id'))
    likes = db.Column(db.Integer, default=0)

class Progress(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    group_id = db.Column(db.Integer, db.ForeignKey('study_group.id'))
    topic = db.Column(db.String(100))
    completed = db.Column(db.Boolean, default=False)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Discussion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    group_id = db.Column(db.Integer, db.ForeignKey('study_group.id'))
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'))
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Create tables
with app.app_context():
    db.create_all()

# Custom login_required decorator
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Please log in to access this page.', 'warning')
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function

def get_current_user():
    if 'user_id' in session:
        return User.query.get(session['user_id'])
    return None

# Helper functions
def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in app.config['ALLOWED_EXTENSIONS']

# Favicon route to prevent 404 errors
@app.route('/favicon.ico')
def favicon():
    return '', 404  # Return empty response for favicon

# Routes
@app.route('/')
def index():
    user = get_current_user()
    
    # Get some statistics for the homepage
    total_groups = StudyGroup.query.count()
    total_users = User.query.count()
    total_resources = Resource.query.count()
    
    # Get featured groups
    featured_groups = StudyGroup.query.order_by(StudyGroup.created_at.desc()).limit(3).all()
    
    return render_template('index.html', 
                          user=user,
                          total_groups=total_groups,
                          total_users=total_users,
                          total_resources=total_resources,
                          featured_groups=featured_groups)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        
        # Check if user exists
        if User.query.filter_by(username=username).first():
            flash('Username already exists', 'danger')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered', 'danger')
            return redirect(url_for('register'))
        
        # Create new user
        user = User(username=username, email=email)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please login.', 'success')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        user = User.query.filter_by(username=username).first()
        
        if user and user.check_password(password):
            session['user_id'] = user.id
            session.permanent = True  # Remember login
            
            next_page = request.args.get('next')
            flash('Login successful!', 'success')
            return redirect(next_page) if next_page else redirect(url_for('dashboard'))
        else:
            flash('Invalid username or password', 'danger')
    
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    session.pop('user_id', None)
    flash('You have been logged out', 'info')
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    user = get_current_user()
    
    # Get user's groups
    user_groups = user.groups[:5]
    
    # Get user's recent resources
    recent_resources = Resource.query.filter_by(user_id=user.id).order_by(Resource.uploaded_at.desc()).limit(5).all()
    
    # Get user's progress
    progress_items = Progress.query.filter_by(user_id=user.id).order_by(Progress.updated_at.desc()).limit(5).all()
    
    # Get total counts
    groups_count = len(user.groups)
    resources_count = Resource.query.filter_by(user_id=user.id).count()
    completed_progress = Progress.query.filter_by(user_id=user.id, completed=True).count()
    
    return render_template('dashboard.html', 
                          user=user,
                          user_groups=user_groups, 
                          recent_resources=recent_resources,
                          progress_items=progress_items,
                          groups_count=groups_count,
                          resources_count=resources_count,
                          completed_progress=completed_progress)

@app.route('/study_groups')
@login_required
def study_groups():
    user = get_current_user()
    search_query = request.args.get('search', '')
    subject_filter = request.args.get('subject', '')
    
    query = StudyGroup.query
    
    if search_query:
        query = query.filter(StudyGroup.name.ilike(f'%{search_query}%'))
    
    if subject_filter:
        query = query.filter_by(subject=subject_filter)
    
    groups = query.order_by(StudyGroup.created_at.desc()).all()
    
    # Get unique subjects for filter
    subjects = db.session.query(StudyGroup.subject).distinct().all()
    subjects = [s[0] for s in subjects if s[0]]
    
    return render_template('study_groups.html', user=user, groups=groups, subjects=subjects)

@app.route('/create_group', methods=['GET', 'POST'])
@login_required
def create_group():
    user = get_current_user()
    
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        subject = request.form.get('subject')
        
        if not name or not description or not subject:
            flash('Please fill all required fields', 'danger')
            return redirect(url_for('create_group'))
        
        group = StudyGroup(
            name=name,
            description=description,
            subject=subject,
            created_by=user.id
        )
        
        db.session.add(group)
        db.session.commit()  # Commit to get group ID
        
        # Add creator as admin
        membership = GroupMember(group_id=group.id, user_id=user.id, role='admin')
        db.session.add(membership)
        db.session.commit()
        
        flash(f'Study group "{name}" created successfully!', 'success')
        return redirect(url_for('group_detail', group_id=group.id))
    
    return render_template('create_group.html', user=user)

@app.route('/group/<int:group_id>')
@login_required
def group_detail(group_id):
    user = get_current_user()
    group = StudyGroup.query.get_or_404(group_id)
    
    # Check if user is member
    is_member = GroupMember.query.filter_by(group_id=group_id, user_id=user.id).first() is not None
    
    # Get group resources
    resources = Resource.query.filter_by(group_id=group_id).order_by(Resource.uploaded_at.desc()).all()
    
    # Get discussions
    discussions = Discussion.query.filter_by(group_id=group_id).order_by(Discussion.created_at.desc()).limit(20).all()
    
    # Get member progress
    progress_data = []
    for member in group.members:
        progress_count = Progress.query.filter_by(user_id=member.id, group_id=group_id, completed=True).count()
        progress_data.append({
            'user': member.username,
            'progress': progress_count
        })
    
    return render_template('group_detail.html', 
                          user=user,
                          group=group, 
                          is_member=is_member,
                          resources=resources,
                          discussions=discussions,
                          progress_data=progress_data)

@app.route('/join_group/<int:group_id>')
@login_required
def join_group(group_id):
    user = get_current_user()
    group = StudyGroup.query.get_or_404(group_id)
    
    # Check if already member
    membership = GroupMember.query.filter_by(group_id=group_id, user_id=user.id).first()
    
    if membership:
        flash('You are already a member of this group', 'info')
    else:
        membership = GroupMember(group_id=group_id, user_id=user.id)
        db.session.add(membership)
        db.session.commit()
        flash(f'You have joined "{group.name}"', 'success')
    
    return redirect(url_for('group_detail', group_id=group_id))

@app.route('/leave_group/<int:group_id>')
@login_required
def leave_group(group_id):
    user = get_current_user()
    group = StudyGroup.query.get_or_404(group_id)
    
    # Check if member
    membership = GroupMember.query.filter_by(group_id=group_id, user_id=user.id).first()
    
    if membership:
        # Don't allow leaving if you're the creator
        if group.created_by == user.id:
            flash('As group creator, you cannot leave the group. Delete the group instead.', 'warning')
        else:
            db.session.delete(membership)
            db.session.commit()
            flash(f'You have left "{group.name}"', 'info')
    
    return redirect(url_for('study_groups'))

@app.route('/resources')
@login_required
def resources():
    user = get_current_user()
    search_query = request.args.get('search', '')
    resource_type = request.args.get('type', '')
    
    query = Resource.query
    
    if search_query:
        query = query.filter(Resource.title.ilike(f'%{search_query}%'))
    
    if resource_type:
        query = query.filter_by(resource_type=resource_type)
    
    # Only show resources from user's groups or user's own resources
    user_group_ids = [group.id for group in user.groups]
    query = query.filter((Resource.group_id.in_(user_group_ids)) | (Resource.user_id == user.id))
    
    resources = query.order_by(Resource.uploaded_at.desc()).all()
    
    return render_template('resources.html', user=user, resources=resources)

@app.route('/add_resource', methods=['GET', 'POST'])
@login_required
def add_resource():
    user = get_current_user()
    
    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        resource_type = request.form.get('resource_type')
        group_id = request.form.get('group_id')
        url = request.form.get('url')
        
        if not title or not description or not resource_type:
            flash('Please fill all required fields', 'danger')
            return redirect(url_for('add_resource'))
        
        resource = Resource(
            title=title,
            description=description,
            resource_type=resource_type,
            user_id=user.id,
            group_id=group_id if group_id and group_id != 'none' else None,
            url=url
        )
        
        # Handle file upload
        if 'file' in request.files:
            file = request.files['file']
            if file and file.filename != '' and allowed_file(file.filename):
                filename = secure_filename(file.filename)
                # Create upload directory if it doesn't exist
                os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
                file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                file.save(file_path)
                resource.file_path = file_path
        
        db.session.add(resource)
        db.session.commit()
        
        flash('Resource added successfully!', 'success')
        return redirect(url_for('resources'))
    
    # Get user's groups for dropdown
    user_groups = user.groups
    
    return render_template('add_resource.html', user=user, user_groups=user_groups)

@app.route('/like_resource/<int:resource_id>')
@login_required
def like_resource(resource_id):
    user = get_current_user()
    resource = Resource.query.get_or_404(resource_id)
    resource.likes += 1
    db.session.commit()
    
    return jsonify({'likes': resource.likes})

@app.route('/progress')
@login_required
def progress():
    user = get_current_user()
    
    # Get user's progress across all groups
    progress_items = Progress.query.filter_by(user_id=user.id).order_by(Progress.updated_at.desc()).all()
    
    # Calculate statistics
    total_items = len(progress_items)
    completed_items = sum(1 for item in progress_items if item.completed)
    completion_rate = (completed_items / total_items * 100) if total_items > 0 else 0
    
    # Group progress by group
    group_progress = {}
    for item in progress_items:
        if item.group_id:
            if item.group_id not in group_progress:
                group = StudyGroup.query.get(item.group_id)
                group_progress[item.group_id] = {
                    'group_name': group.name if group else 'Unknown',
                    'total': 0,
                    'completed': 0
                }
            
            group_progress[item.group_id]['total'] += 1
            if item.completed:
                group_progress[item.group_id]['completed'] += 1
    
    return render_template('/', 
                          user=user,
                          progress_items=progress_items,
                          total_items=total_items,
                          completed_items=completed_items,
                          completion_rate=completion_rate,
                          group_progress=group_progress)

@app.route('/add_progress', methods=['POST'])
@login_required
def add_progress():
    user = get_current_user()
    group_id = request.form.get('group_id')
    topic = request.form.get('topic')
    notes = request.form.get('notes')
    
    if not topic:
        flash('Please enter a topic/goal', 'danger')
        return redirect(url_for('progress'))
    
    progress = Progress(
        user_id=user.id,
        group_id=group_id if group_id and group_id != 'none' else None,
        topic=topic,
        notes=notes,
        completed=False
    )
    
    db.session.add(progress)
    db.session.commit()
    
    flash('Progress item added!', 'success')
    return redirect(url_for('progress'))

@app.route('/toggle_progress/<int:progress_id>')
@login_required
def toggle_progress(progress_id):
    user = get_current_user()
    progress_item = Progress.query.get_or_404(progress_id)
    
    # Check ownership
    if progress_item.user_id != user.id:
        flash('Unauthorized action', 'danger')
        return redirect(url_for('progress'))
    
    progress_item.completed = not progress_item.completed
    db.session.commit()
    
    return redirect(url_for('progress'))

@app.route('/add_discussion/<int:group_id>', methods=['POST'])
@login_required
def add_discussion(group_id):
    user = get_current_user()
    message = request.form.get('message')
    
    if not message:
        flash('Message cannot be empty', 'danger')
        return redirect(url_for('group_detail', group_id=group_id))
    
    # Check if user is a member of the group
    membership = GroupMember.query.filter_by(group_id=group_id, user_id=user.id).first()
    if not membership:
        flash('You must be a member of the group to post discussions', 'danger')
        return redirect(url_for('group_detail', group_id=group_id))
    
    discussion = Discussion(
        group_id=group_id,
        user_id=user.id,
        message=message
    )
    
    db.session.add(discussion)
    db.session.commit()
    
    return redirect(url_for('group_detail', group_id=group_id))

@app.route('/profile')
@login_required
def profile():
    user = get_current_user()
    
    # Get user statistics
    groups_count = len(user.groups)
    resources_count = Resource.query.filter_by(user_id=user.id).count()
    completed_progress = Progress.query.filter_by(user_id=user.id, completed=True).count()
    
    return render_template('profile.html', 
                          user=user,
                          groups_count=groups_count,
                          resources_count=resources_count,
                          completed_progress=completed_progress)

@app.route('/update_profile', methods=['POST'])
@login_required
def update_profile():
    user = get_current_user()
    user.bio = request.form.get('bio', '')
    user.skills = request.form.get('skills', '')
    
    db.session.commit()
    flash('Profile updated successfully!', 'success')
    return redirect(url_for('profile'))

# API endpoints (optional)
@app.route('/api/groups')
def api_groups():
    groups = StudyGroup.query.order_by(StudyGroup.created_at.desc()).limit(10).all()
    groups_data = [{
        'id': g.id,
        'name': g.name,
        'description': g.description,
        'subject': g.subject,
        'member_count': len(g.members)
    } for g in groups]
    
    return jsonify(groups_data)

# Simple search
@app.route('/search')
@login_required
def search():
    user = get_current_user()
    query = request.args.get('q', '')
    
    if not query:
        return redirect(url_for('dashboard'))
    
    # Search groups
    groups = StudyGroup.query.filter(
        (StudyGroup.name.ilike(f'%{query}%')) | 
        (StudyGroup.description.ilike(f'%{query}%'))
    ).limit(10).all()
    
    # Search resources
    resources = Resource.query.filter(
        (Resource.title.ilike(f'%{query}%')) | 
        (Resource.description.ilike(f'%{query}%'))
    ).limit(10).all()
    
    return render_template('search_results.html', 
                          user=user, 
                          query=query, 
                          groups=groups, 
                          resources=resources)

# Create sample data for testing
@app.route('/create_sample_data')
def create_sample_data():
    # Clear existing data
    User.query.delete()
    StudyGroup.query.delete()
    Resource.query.delete()
    Progress.query.delete()
    Discussion.query.delete()
    GroupMember.query.delete()
    
    # Create sample user
    sample_user = User(username='student', email='student@example.com')
    sample_user.set_password('password123')
    
    # Create admin user
    admin_user = User(username='admin', email='admin@example.com')
    admin_user.set_password('admin123')
    admin_user.bio = 'I love teaching and learning!'
    admin_user.skills = 'Python, Mathematics, Teaching'
    
    db.session.add(sample_user)
    db.session.add(admin_user)
    db.session.commit()
    
    # Create sample groups
    group1 = StudyGroup(
        name='Python Programming for Beginners',
        description='Learn Python programming from basics to advanced concepts. Perfect for beginners!',
        subject='Programming',
        created_by=admin_user.id
    )
    
    group2 = StudyGroup(
        name='Web Development Fundamentals',
        description='Learn HTML, CSS, JavaScript and modern web development frameworks',
        subject='Web Development',
        created_by=sample_user.id
    )
    
    group3 = StudyGroup(
        name='Mathematics Study Group',
        description='Study algebra, calculus, and other mathematics topics together',
        subject='Mathematics',
        created_by=admin_user.id
    )
    
    db.session.add(group1)
    db.session.add(group2)
    db.session.add(group3)
    db.session.commit()
    
    # Add members to groups
    membership1 = GroupMember(group_id=group1.id, user_id=admin_user.id, role='admin')
    membership2 = GroupMember(group_id=group1.id, user_id=sample_user.id, role='member')
    membership3 = GroupMember(group_id=group2.id, user_id=sample_user.id, role='admin')
    membership4 = GroupMember(group_id=group3.id, user_id=admin_user.id, role='admin')
    
    db.session.add_all([membership1, membership2, membership3, membership4])
    
    # Create sample resources
    resource1 = Resource(
        title='Python Basics Tutorial',
        description='A comprehensive guide to Python programming basics',
        resource_type='pdf',
        user_id=admin_user.id,
        group_id=group1.id,
        url='https://example.com/python-tutorial'
    )
    
    resource2 = Resource(
        title='Web Development Roadmap',
        description='Step-by-step guide to becoming a web developer',
        resource_type='link',
        user_id=sample_user.id,
        group_id=group2.id,
        url='https://example.com/web-dev-roadmap'
    )
    
    db.session.add(resource1)
    db.session.add(resource2)
    
    # Create sample progress items
    progress1 = Progress(
        user_id=sample_user.id,
        group_id=group1.id,
        topic='Complete Chapter 1: Python Basics',
        completed=True,
        notes='Finished all exercises'
    )
    
    progress2 = Progress(
        user_id=sample_user.id,
        group_id=group1.id,
        topic='Complete Chapter 2: Functions',
        completed=False,
        notes='Working on exercises'
    )
    
    db.session.add(progress1)
    db.session.add(progress2)
    
    # Create sample discussions
    discussion1 = Discussion(
        group_id=group1.id,
        user_id=admin_user.id,
        message='Welcome everyone to the Python Programming group! Let\'s start learning together.',
        created_at=datetime.utcnow()
    )
    
    discussion2 = Discussion(
        group_id=group1.id,
        user_id=sample_user.id,
        message='Thanks for creating this group! I have a question about functions in Python.',
        created_at=datetime.utcnow()
    )
    
    db.session.add(discussion1)
    db.session.add(discussion2)
    
    db.session.commit()
    
    flash('Sample data created successfully! You can now login with: Username: student, Password: password123', 'success')
    return redirect(url_for('index'))

if __name__ == '__main__':
    # Create necessary directories
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    
    print("=" * 60)
    print("STUDY CIRCLE - Learn Together & Achieve Together")
    print("=" * 60)
    print(f"Database: {app.config['SQLALCHEMY_DATABASE_URI']}")
    print("Access at: http://localhost:5000")
    print("\nQuick Start:")
    print("1. Go to http://localhost:5000/create_sample_data")
    print("2. Login with: Username: student, Password: password123")
    print("3. Start exploring!")
    print("=" * 60)
    
    app.run(debug=True, port=5000)