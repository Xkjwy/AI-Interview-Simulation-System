
from suntone_ise import data,process
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import sqlite3
from KnowledgeGraphAPI import KnowledgeGraphAPI
import os
import json
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime, time

from feat_score import feat_detect
from spark import process_pdf_to_markdown, process_text_to_markdown
import subprocess
import tempfile
import threading
import time

import shutil

from spark_audio import process_interview_audio_score
from spark_face import process_expression_and_body_language
from training_manager import (
    save_training_answer, process_training_audio_evaluation,
    process_training_text_evaluation, calculate_final_score,
    get_user_training_answers, get_training_answer_details
)

# 导入蓝图
from blueprints.resume_improve import resume_improve_bp
from blueprints.base_api import base_api_bp
from blueprints.email_subscription import email_subscription_bp



app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key'
app.config['UPLOAD_FOLDER'] = 'uploads/resumes'
app.config['INTERVIEW_FOLDER'] = 'uploads/interviews'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024



ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx', 'png', 'jpg', 'jpeg'}

app.jinja_env.globals.update(sqlite3=sqlite3)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

# 注册蓝图
app.register_blueprint(resume_improve_bp)
app.register_blueprint(base_api_bp)
app.register_blueprint(email_subscription_bp)

for folder in [app.config['UPLOAD_FOLDER'], app.config['INTERVIEW_FOLDER']]:
    if not os.path.exists(folder):
        os.makedirs(folder)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


# 数据库初始化 (init_db 函数保持不变)
def init_db():
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    # 用户表
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  username TEXT UNIQUE NOT NULL,
                  password TEXT NOT NULL,
                  email TEXT UNIQUE NOT NULL,
                  real_name TEXT,
                  age INTEGER,
                  university TEXT,
                  grade TEXT,
                  major TEXT,
                  target_position TEXT,
                  resume_path TEXT)''')

    # 岗位表
    c.execute('''CREATE TABLE IF NOT EXISTS jobs
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  title TEXT NOT NULL,
                  description TEXT,
                  company_name TEXT,
                  company_description TEXT,
                  create_time TIMESTAMP NOT NULL,
                  data_path TEXT,
                  learning_path TEXT,
                  learning_path_updated_at TIMESTAMP,
                  FOREIGN KEY (user_id) REFERENCES users (id))''')

    # 简历表
    c.execute('''CREATE TABLE IF NOT EXISTS resumes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  job_id INTEGER NOT NULL,
                  file_path TEXT,
                  markdown_content TEXT,
                  job_match_score TEXT,
                  improvement_suggestions TEXT,
                  create_time TIMESTAMP NOT NULL,
                  FOREIGN KEY (user_id) REFERENCES users (id),
                  FOREIGN KEY (job_id) REFERENCES jobs (id))''')

    # 面试记录表
    c.execute('''CREATE TABLE IF NOT EXISTS interviews
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  job_id INTEGER NOT NULL,
                  real_name TEXT,
                  email TEXT,
                  phone TEXT,
                  resume_id INTEGER NOT NULL,
                  scenario_id TEXT NOT NULL,
                  start_time TIMESTAMP NOT NULL,
                  end_time TIMESTAMP,
                  status TEXT NOT NULL,
                  evaluation_data TEXT,
                  face_spark_score DOUBLE,
                  audio_score DOUBLE,
                  audio_pronunciation_score DOUBLE,
                  audio_fluency_score DOUBLE,
                  audio_tone_score DOUBLE,
                  audio_rhythm_score DOUBLE,
                  audio_integrity_score DOUBLE,
                  feat_final_score DOUBLE,
                  feat_emotion_score DOUBLE,
                  feat_au_score DOUBLE,
                  feat_evaluation TEXT,
                  FOREIGN KEY (user_id) REFERENCES users (id),
                  FOREIGN KEY (job_id) REFERENCES jobs (id),
                  FOREIGN KEY (resume_id) REFERENCES resumes (id))''')

    # 面试问题回答表
    c.execute('''CREATE TABLE IF NOT EXISTS interview_answers
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  interview_id INTEGER NOT NULL,
                  question_id TEXT NOT NULL,
                  question_text TEXT,
                  answer_text TEXT,
                  answer_audio_path TEXT,
                  answer_video_path TEXT,
                  evaluation_data TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (interview_id) REFERENCES interviews (id))''')

    # 创建面试截图表
    c.execute('''CREATE TABLE IF NOT EXISTS interview_screenshots
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  interview_id INTEGER NOT NULL,
                  screenshot_path TEXT NOT NULL,
                  captured_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  emotion_score DOUBLE,
                  AU_score DOUBLE,
                  FOREIGN KEY (interview_id) REFERENCES interviews (id))''')

    # 训练问题回答表
    c.execute('''CREATE TABLE IF NOT EXISTS training_answers
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  job_id INTEGER NOT NULL,
                  question_text TEXT NOT NULL,
                  answer_text TEXT,
                  answer_audio_path TEXT,
                  text_score DOUBLE,
                  audio_score DOUBLE,
                  final_score DOUBLE,
                  text_evaluation TEXT,
                  audio_evaluation TEXT,
                  detailed_scores TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (user_id) REFERENCES users (id),
                  FOREIGN KEY (job_id) REFERENCES jobs (id))''')

    # 邮件订阅配置表
    c.execute('''CREATE TABLE IF NOT EXISTS email_subscription_configs
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  job_title TEXT NOT NULL,
                  email_address TEXT NOT NULL,
                  frequency TEXT NOT NULL DEFAULT 'weekly',
                  send_time TEXT NOT NULL DEFAULT '09:00',
                  send_day INTEGER DEFAULT 1,
                  is_active BOOLEAN NOT NULL DEFAULT 1,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (user_id) REFERENCES users (id))''')

    # 邮件发送历史表
    c.execute('''CREATE TABLE IF NOT EXISTS email_subscriptions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER,
                  email TEXT NOT NULL,
                  job_title TEXT NOT NULL,
                  frequency TEXT DEFAULT 'immediate',
                  sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  status TEXT DEFAULT 'sent',
                  config_id INTEGER,
                  FOREIGN KEY (config_id) REFERENCES email_subscription_configs (id))''')

    # 用户打卡记录表
    c.execute('''CREATE TABLE IF NOT EXISTS user_checkins
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  checkin_date DATE NOT NULL,
                  interview_duration INTEGER DEFAULT 0,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (user_id) REFERENCES users (id),
                  UNIQUE(user_id, checkin_date))''')

    # 论坛帖子表
    c.execute('''CREATE TABLE IF NOT EXISTS forum_posts
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  title TEXT NOT NULL,
                  content TEXT NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  likes_count INTEGER DEFAULT 0,
                  replies_count INTEGER DEFAULT 0,
                  FOREIGN KEY (user_id) REFERENCES users (id))''')

    # 论坛回复表
    c.execute('''CREATE TABLE IF NOT EXISTS forum_replies
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  post_id INTEGER NOT NULL,
                  user_id INTEGER NOT NULL,
                  content TEXT NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (post_id) REFERENCES forum_posts (id),
                  FOREIGN KEY (user_id) REFERENCES users (id))''')

    # 论坛点赞表
    c.execute('''CREATE TABLE IF NOT EXISTS forum_likes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  post_id INTEGER NOT NULL,
                  user_id INTEGER NOT NULL,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                  FOREIGN KEY (post_id) REFERENCES forum_posts (id),
                  FOREIGN KEY (user_id) REFERENCES users (id),
                  UNIQUE(post_id, user_id))''')

    conn.commit()
    conn.close()


class User(UserMixin):
    def __init__(self, id, username, email, real_name=None, age=None, university=None, grade=None, major=None,
                 target_position=None, resume_path=None):
        self.id = id
        self.username = username
        self.email = email
        self.real_name = real_name
        self.age = age
        self.university = university
        self.grade = grade
        self.major = major
        self.target_position = target_position
        self.resume_path = resume_path


@login_manager.user_loader
def load_user(user_id):
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    c.execute('SELECT * FROM users WHERE id = ?', (user_id,))
    user = c.fetchone()
    conn.close()
    if user:
        return User(user[0], user[1], user[3], user[4], user[5], user[6], user[7], user[8], user[9], user[10])
    return None


@app.route('/')
def index():
    return redirect(url_for('login'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            user_obj = User(user[0], user[1], user[3], user[4], user[5], user[6], user[7], user[8], user[9], user[10])
            login_user(user_obj)
            return redirect(url_for('dashboard'))
        flash('用户名或密码错误')
    return render_template('login.html')


@app.route('/admin_login', methods=['GET', 'POST'])
def admin_login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')

        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT * FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()

        if user and check_password_hash(user[2], password):
            # 验证是否为管理员
            if username == 'admin':
                user_obj = User(user[0], user[1], user[3], user[4], user[5], user[6], user[7], user[8], user[9], user[10])
                login_user(user_obj)
                return redirect(url_for('admin_dashboard'))
            else:
                flash('您没有管理员权限')
        else:
            flash('用户名或密码错误')
    return render_template('admin_login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        email = request.form.get('email')

        hashed_password = generate_password_hash(password)

        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        try:
            c.execute('INSERT INTO users (username, password, email) VALUES (?, ?, ?)',
                      (username, hashed_password, email))
            conn.commit()
            flash('注册成功！请登录。')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('用户名或邮箱已存在')
        finally:
            conn.close()
    return render_template('register.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('您已成功退出登录')
    return redirect(url_for('login'))


@app.route('/dashboard')
@login_required
def dashboard():
    # 获取用户的岗位信息
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT * FROM jobs WHERE user_id = ? ORDER BY create_time DESC', (current_user.id,))
        jobs = c.fetchall()

        # 获取用户的面试记录
        c.execute('''
            SELECT interviews.*, jobs.title as job_title 
            FROM interviews 
            JOIN jobs ON interviews.job_id = jobs.id 
            WHERE interviews.user_id = ? 
            ORDER BY interviews.start_time DESC
        ''', (current_user.id,))
        interviews = []
        for row in c.fetchall():
            # 将时间戳字符串转换为datetime对象，包含微秒
            start_time = datetime.strptime(row[8], '%Y-%m-%d %H:%M:%S.%f') if row[8] else None
            end_time = datetime.strptime(row[9], '%Y-%m-%d %H:%M:%S.%f') if row[9] else None
            interviews.append({
                'id': row[0],
                'user_id': row[1],
                'job_id': row[2],
                'real_name': row[3],
                'email': row[4],
                'phone': row[5],
                'resume_id': row[6],
                'scenario_id': row[7],
                'start_time': start_time,
                'end_time': end_time,
                'status': row[10],
                'evaluation_data': row[11],
                'job_title': row[12]
            })
    finally:
        conn.close()

    return render_template('dashboard.html',
                           jobs=jobs,
                           interviews=interviews,
                           current_user=current_user)


@app.route('/profile_center')
@login_required
def profile_center():
    """个人中心页面"""
    return render_template('profile_center.html', current_user=current_user)


@app.route('/api/checkin', methods=['POST'])
@login_required
def api_checkin():
    """每日打卡API"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        today = datetime.now().date()
        
        # 检查今天是否已经打卡
        c.execute('SELECT id FROM user_checkins WHERE user_id = ? AND DATE(checkin_date) = ?', 
                 (current_user.id, today))
        if c.fetchone():
            return jsonify({'error': '今天已经打卡过了'}), 400
        
        # 记录打卡
        c.execute('INSERT INTO user_checkins (user_id, checkin_date) VALUES (?, ?)', 
                 (current_user.id, datetime.now()))
        
        # 计算连续打卡天数
        c.execute('''
            SELECT COUNT(*) as consecutive_days
            FROM (
                SELECT checkin_date,
                       ROW_NUMBER() OVER (ORDER BY checkin_date DESC) as rn,
                       DATE(checkin_date, '+' || (ROW_NUMBER() OVER (ORDER BY checkin_date DESC) - 1) || ' days') as expected_date
                FROM user_checkins 
                WHERE user_id = ?
                ORDER BY checkin_date DESC
            ) 
            WHERE DATE(checkin_date) = expected_date
        ''', (current_user.id,))
        
        consecutive_days = c.fetchone()[0]
        
        # 获取总打卡数
        c.execute('SELECT COUNT(*) FROM user_checkins WHERE user_id = ?', (current_user.id,))
        total_checkins = c.fetchone()[0]
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'consecutive_days': consecutive_days,
            'total_checkins': total_checkins
        })
        
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/api/checkin/stats')
@login_required
def api_checkin_stats():
    """获取打卡统计数据"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        today = datetime.now().date()
        
        # 检查今天是否已打卡
        c.execute('SELECT id FROM user_checkins WHERE user_id = ? AND DATE(checkin_date) = ?', 
                 (current_user.id, today))
        today_checked = c.fetchone() is not None
        
        # 计算连续打卡天数
        c.execute('''
            SELECT COUNT(*) as consecutive_days
            FROM (
                SELECT checkin_date,
                       ROW_NUMBER() OVER (ORDER BY checkin_date DESC) as rn,
                       DATE(checkin_date, '+' || (ROW_NUMBER() OVER (ORDER BY checkin_date DESC) - 1) || ' days') as expected_date
                FROM user_checkins 
                WHERE user_id = ?
                ORDER BY checkin_date DESC
            ) 
            WHERE DATE(checkin_date) = expected_date
        ''', (current_user.id,))
        
        consecutive_days = c.fetchone()[0]
        
        # 获取总打卡数
        c.execute('SELECT COUNT(*) FROM user_checkins WHERE user_id = ?', (current_user.id,))
        total_checkins = c.fetchone()[0]
        
        # 计算总面试时长
        c.execute('''
            SELECT SUM(
                CASE 
                    WHEN start_time IS NOT NULL AND end_time IS NOT NULL 
                    THEN (julianday(end_time) - julianday(start_time)) * 24 * 60
                    ELSE 0
                END
            ) as total_minutes
            FROM interviews 
            WHERE user_id = ? AND status = 'completed'
        ''', (current_user.id,))
        
        result = c.fetchone()
        total_interview_time = int(result[0]) if result[0] else 0
        
        # 计算平均分数（使用evaluation_data中的interview_score）
        c.execute('''
            SELECT AVG(CAST(JSON_EXTRACT(evaluation_data, '$.interview_score') AS REAL)) as avg_score
            FROM interviews 
            WHERE user_id = ? AND status = 'completed'
                AND evaluation_data IS NOT NULL 
                AND JSON_EXTRACT(evaluation_data, '$.interview_score') IS NOT NULL
        ''', (current_user.id,))
        
        result = c.fetchone()
        average_score = round(result[0], 1) if result[0] else 0
        
        return jsonify({
            'today_checked': today_checked,
            'consecutive_days': consecutive_days,
            'total_checkins': total_checkins,
            'total_interview_time': total_interview_time,
            'average_score': average_score
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/api/score/trend')
@login_required
def api_score_trend():
    """获取分数趋势数据"""
    period = request.args.get('period', '7d')
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 根据时间段设置查询条件
        if period == '7d':
            days = 7
        elif period == '30d':
            days = 30
        elif period == '90d':
            days = 90
        else:
            days = 7
        
        c.execute('''
            SELECT 
                DATE(start_time) as interview_date,
                AVG(CAST(JSON_EXTRACT(evaluation_data, '$.interview_score') AS REAL)) as avg_score
            FROM interviews 
            WHERE user_id = ? 
                AND status = 'completed' 
                AND start_time >= datetime('now', '-{} days')
                AND evaluation_data IS NOT NULL 
                AND JSON_EXTRACT(evaluation_data, '$.interview_score') IS NOT NULL
            GROUP BY DATE(start_time)
            ORDER BY interview_date
        '''.format(days), (current_user.id,))
        
        results = c.fetchall()
        
        labels = []
        scores = []
        
        for row in results:
            date_obj = datetime.strptime(row[0], '%Y-%m-%d')
            labels.append(date_obj.strftime('%m/%d'))
            scores.append(round(row[1], 1))
        
        return jsonify({
            'labels': labels,
            'scores': scores
        })
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/api/forum/posts', methods=['GET', 'POST'])
@login_required
def api_forum_posts():
    """论坛帖子API"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        if request.method == 'POST':
            # 发布新帖子
            data = request.get_json()
            title = data.get('title', '').strip()
            content = data.get('content', '').strip()
            
            if not content:
                return jsonify({'error': '内容不能为空'}), 400
            
            # 如果没有标题，使用内容的前20个字符作为标题
            if not title:
                title = content[:20] + ('...' if len(content) > 20 else '')
            
            c.execute('''
                INSERT INTO forum_posts (user_id, title, content, created_at) 
                VALUES (?, ?, ?, ?)
            ''', (current_user.id, title, content, datetime.now()))
            
            conn.commit()
            return jsonify({'success': True})
            
        else:
            # 获取帖子列表
            c.execute('''
                SELECT fp.id, fp.title, fp.content, fp.created_at, fp.likes_count, fp.replies_count, u.username
                FROM forum_posts fp
                JOIN users u ON fp.user_id = u.id
                ORDER BY fp.created_at DESC 
                LIMIT 50
            ''')
            
            posts = []
            for row in c.fetchall():
                posts.append({
                    'id': row[0],
                    'title': row[1],
                    'content': row[2],
                    'created_at': row[3],
                    'likes_count': row[4],
                    'replies_count': row[5],
                    'author': row[6]
                })
            
            return jsonify({'posts': posts})
            
    except Exception as e:
        if request.method == 'POST':
            conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/api/forum/posts/<int:post_id>/like', methods=['POST'])
@login_required
def api_forum_like_post(post_id):
    """点赞帖子API"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 检查是否已经点赞
        c.execute('SELECT id FROM forum_likes WHERE post_id = ? AND user_id = ?', 
                 (post_id, current_user.id))
        
        if c.fetchone():
            # 取消点赞
            c.execute('DELETE FROM forum_likes WHERE post_id = ? AND user_id = ?', 
                     (post_id, current_user.id))
            c.execute('UPDATE forum_posts SET likes_count = likes_count - 1 WHERE id = ?', 
                     (post_id,))
            liked = False
        else:
            # 添加点赞
            c.execute('INSERT INTO forum_likes (post_id, user_id) VALUES (?, ?)', 
                     (post_id, current_user.id))
            c.execute('UPDATE forum_posts SET likes_count = likes_count + 1 WHERE id = ?', 
                     (post_id,))
            liked = True
        
        # 获取最新点赞数
        c.execute('SELECT likes_count FROM forum_posts WHERE id = ?', (post_id,))
        likes_count = c.fetchone()[0]
        
        conn.commit()
        
        return jsonify({
            'success': True,
            'liked': liked,
            'likes_count': likes_count
        })
        
    except Exception as e:
        conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/api/forum/posts/<int:post_id>/replies', methods=['GET', 'POST'])
@login_required
def api_forum_replies(post_id):
    """帖子回复API"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        if request.method == 'POST':
            # 添加回复
            data = request.get_json()
            content = data.get('content', '').strip()
            
            if not content:
                return jsonify({'error': '回复内容不能为空'}), 400
            
            c.execute('''
                INSERT INTO forum_replies (post_id, user_id, content, created_at) 
                VALUES (?, ?, ?, ?)
            ''', (post_id, current_user.id, content, datetime.now()))
            
            # 更新帖子回复数
            c.execute('UPDATE forum_posts SET replies_count = replies_count + 1 WHERE id = ?', 
                     (post_id,))
            
            conn.commit()
            return jsonify({'success': True})
            
        else:
            # 获取回复列表
            c.execute('''
                SELECT fr.id, fr.content, fr.created_at, u.username
                FROM forum_replies fr
                JOIN users u ON fr.user_id = u.id
                WHERE fr.post_id = ?
                ORDER BY fr.created_at ASC
            ''', (post_id,))
            
            replies = []
            for row in c.fetchall():
                replies.append({
                    'id': row[0],
                    'content': row[1],
                    'created_at': row[2],
                    'author': row[3]
                })
            
            return jsonify({'replies': replies})
            
    except Exception as e:
        if request.method == 'POST':
            conn.rollback()
        return jsonify({'error': str(e)}), 500
    finally:
        conn.close()


@app.route('/get_resume_for_job/<int:job_id>')
@login_required
def get_resume_for_job(job_id):
    conn = sqlite3.connect('instance/users.db')
    conn.row_factory = sqlite3.Row  # 允许按列名访问数据
    c = conn.cursor()
    try:
        # 验证岗位是否属于当前用户
        c.execute('SELECT id FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        if not job:
            return jsonify({"error": "Job not found or access denied", "resume": None}), 404

        # 获取该岗位的最新一份简历
        c.execute('SELECT user_id, job_id, file_path, markdown_content, job_match_score, improvement_suggestions, create_time FROM resumes WHERE job_id = ? AND user_id = ? ORDER BY create_time DESC LIMIT 1',
                  (job_id, current_user.id))
        resume_row = c.fetchone()

        if resume_row:
            resume_details = {
                'user_id': resume_row['user_id'],
                'job_id': resume_row['job_id'],
                'file_path': resume_row['file_path'],
                'markdown_content': resume_row['markdown_content'],
                'job_match_score': resume_row['job_match_score'],
                'improvement_suggestions': resume_row['improvement_suggestions'],
                'create_time': resume_row['create_time']
            }
            return jsonify({"resume": resume_details})
        else:
            # 即使没有简历，也返回200，让前端处理"无简历"的情况
            return jsonify({"error": "No resume found for this job", "resume": None}), 200
    finally:
        conn.close()


@app.route('/get_resume_id_for_job/<int:job_id>')
@login_required
def get_resume_id_for_job(job_id):
    """获取指定岗位的简历ID"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        # 验证岗位是否属于当前用户
        c.execute('SELECT id FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        if not job:
            return jsonify({"error": "Job not found or access denied", "resume_id": None}), 404

        # 获取该岗位的最新一份简历ID
        c.execute('SELECT id FROM resumes WHERE job_id = ? AND user_id = ? ORDER BY create_time DESC LIMIT 1',
                  (job_id, current_user.id))
        resume = c.fetchone()

        if resume:
            return jsonify({"resume_id": resume[0]})
        else:
            return jsonify({"error": "No resume found for this job", "resume_id": None}), 200
    finally:
        conn.close()


@app.route('/get_interviews_for_job/<int:job_id>')
@login_required
def get_interviews_for_job(job_id):
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        # 验证岗位是否属于当前用户
        c.execute('SELECT id, title FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        if not job:
            return jsonify({'error': '岗位不存在或无权限访问'}), 404
        
        # 获取该岗位的面试记录
        c.execute('''
            SELECT interviews.*, jobs.title as job_title 
            FROM interviews 
            JOIN jobs ON interviews.job_id = jobs.id 
            WHERE interviews.job_id = ? AND interviews.user_id = ? 
            ORDER BY interviews.start_time DESC
        ''', (job_id, current_user.id))
        
        interviews = []
        for row in c.fetchall():
            # 将时间戳字符串转换为datetime对象，包含微秒
            start_time = datetime.strptime(row[8], '%Y-%m-%d %H:%M:%S.%f') if row[8] else None
            end_time = datetime.strptime(row[9], '%Y-%m-%d %H:%M:%S.%f') if row[9] else None
            interviews.append({
                'id': row[0],
                'user_id': row[1],
                'job_id': row[2],
                'real_name': row[3],
                'email': row[4],
                'phone': row[5],
                'resume_id': row[6],
                'scenario_id': row[7],
                'start_time': start_time.strftime('%Y年%m月%d日 %H:%M') if start_time else None,
                'end_time': end_time.strftime('%Y年%m月%d日 %H:%M') if end_time else None,
                'status': row[10],
                'evaluation_data': row[11],
                'job_title': row[12]
            })
        
        return jsonify({'interviews': interviews})
    finally:
        conn.close()


@app.route('/job/create', methods=['GET', 'POST'])
@login_required
def job_create():
    if request.method == 'POST':
        # 获取表单数据
        title = request.form.get('title')
        description = request.form.get('description')
        company_name = request.form.get('company_name')
        company_description = request.form.get('company_description')

        # 创建用户数据目录
        user_dir = os.path.join('user_data', str(current_user.id))
        if not os.path.exists(user_dir):
            os.makedirs(user_dir)

        # 保存到数据库
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        try:
            now = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
            c.execute('''
                INSERT INTO jobs (user_id, title, description, company_name, company_description, create_time, data_path) 
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (current_user.id, title, description, company_name, company_description, now, user_dir))
            conn.commit()
            job_id = c.lastrowid

            # 保存岗位数据到文件
            job_data = {
                'title': title,
                'description': description,
                'company_name': company_name,
                'company_description': company_description,
                'create_time': now
            }
            job_dir = os.path.join(user_dir, f'job_{job_id}')
            if not os.path.exists(job_dir):
                os.makedirs(job_dir)

            with open(os.path.join(job_dir, 'job_data.json'), 'w', encoding='utf-8') as f:
                json.dump(job_data, f, ensure_ascii=False, indent=4)

            # 更新数据库中的文件路径
            c.execute('UPDATE jobs SET data_path = ? WHERE id = ?', (job_dir, job_id))
            conn.commit()

            # 重定向到简历选择页面，并传递job_id
            return redirect(url_for('resume_select', job_id=job_id))
        finally:
            conn.close()

    return render_template('job_create.html')


@app.route('/job/delete/<int:job_id>', methods=['POST'])
@login_required
def delete_job(job_id):
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    job_dir_to_delete = None
    try:
        # 1. 验证岗位所有权并获取岗位数据路径
        c.execute("SELECT data_path FROM jobs WHERE id = ? AND user_id = ?", (job_id, current_user.id))
        job_row = c.fetchone()
        if not job_row:
            conn.close()
            return jsonify({"success": False, "message": "岗位不存在或无权删除。"}), 404
        job_dir_to_delete = job_row[0]

        # 2. 获取该岗位下的所有面试ID
        c.execute("SELECT id FROM interviews WHERE job_id = ? AND user_id = ?", (job_id, current_user.id))
        interview_ids_tuples = c.fetchall()
        interview_ids = [item[0] for item in interview_ids_tuples]

        for interview_id in interview_ids:
            # 构建音频文件夹和截图文件夹的路径
            audio_folder = os.path.join('uploads', 'interviews', f'interview_{interview_id}')
            screenshot_folder = os.path.join('user_data', 'screenshots', f'interview_{interview_id}')

            # 如果音频文件夹存在，则递归删除
            if os.path.exists(audio_folder):
                try:
                    shutil.rmtree(audio_folder)
                except OSError as e:
                    print(f"Error deleting folder {audio_folder}: {e.strerror}")

            # 如果截图文件夹存在，则递归删除
            if os.path.exists(screenshot_folder):
                try:
                    shutil.rmtree(screenshot_folder)
                except OSError as e:
                    print(f"Error deleting folder {screenshot_folder}: {e.strerror}")

        #2.5 删除面试截图
        if interview_ids:
            placeholders = ','.join('?' for _ in interview_ids)
            c.execute(f"DELETE FROM interview_screenshots WHERE interview_id IN ({placeholders})", interview_ids)

        # 3. 从 interview_answers 删除相关回答
        if interview_ids:
            placeholders = ','.join('?' for _ in interview_ids)
            c.execute(f"DELETE FROM interview_answers WHERE interview_id IN ({placeholders})", interview_ids)

        # 4. 从 interviews 删除相关面试记录
        c.execute("DELETE FROM interviews WHERE job_id = ? AND user_id = ?", (job_id, current_user.id))

        # 5. 从 resumes 删除相关简历
        c.execute("DELETE FROM resumes WHERE job_id = ? AND user_id = ?", (job_id, current_user.id))

        # 6. 从 jobs 删除岗位
        c.execute("DELETE FROM jobs WHERE id = ? AND user_id = ?", (job_id, current_user.id))

        conn.commit()

        # 7. 从文件系统删除岗位目录
        if job_dir_to_delete and os.path.exists(job_dir_to_delete):
            try:
                shutil.rmtree(job_dir_to_delete)
            except Exception as e:
                # 记录错误，但如果数据库操作成功，则不应使整个操作失败
                print(f"删除岗位目录 {job_dir_to_delete} 时出错: {e}")
                # 可以选择性地向用户显示部分成功的消息
                # flash(f"岗位数据库记录已删除，但文件目录 {job_dir_to_delete} 删除失败: {e}", "warning")

        return jsonify({"success": True, "message": "岗位已成功删除。"})

    except sqlite3.Error as e_sql:
        conn.rollback()
        return jsonify({"success": False, "message": f"数据库错误: {e_sql}"}), 500
    except Exception as e:
        conn.rollback()
        return jsonify({"success": False, "message": f"删除岗位时发生错误: {str(e)}"}), 500
    finally:
        conn.close()


        
@app.route('/resume/select/<int:job_id>', methods=['GET', 'POST'])
@login_required
def resume_select(job_id):
    # 验证job是否存在（保持不变）
    conn_job_check = sqlite3.connect('instance/users.db')
    c_job_check = conn_job_check.cursor()
    try:
        c_job_check.execute('SELECT * FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c_job_check.fetchone()
        if not job:
            return redirect(url_for('dashboard'))
        job_dir = job[7]
    finally:
        conn_job_check.close()

    if request.method == 'POST':
        
        resume_type = request.form.get('type')
        resume_dir = os.path.join(job_dir, 'resume')
        if not os.path.exists(resume_dir):
            os.makedirs(resume_dir)

        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
        file_path_to_db = None
        markdown_content = None

        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        try:
            if resume_type == 'upload':
                if 'resume_file' not in request.files:
                    flash('请选择要上传的文件。', 'danger')
                    return redirect(request.url)
                file = request.files['resume_file']
                if file.filename == '':
                    flash('请选择要上传的文件。', 'danger')
                    return redirect(request.url)

                if file and allowed_file(file.filename):
                    # 保存文件逻辑（保持不变）
                    original_uploaded_filename = file.filename
                    filename_after_secure = secure_filename(original_uploaded_filename)
                    original_ext = original_uploaded_filename.rsplit('.', 1)[
                        -1].lower() if '.' in original_uploaded_filename else ""

                    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
                    final_filename_to_use = f"resume_{timestamp}.{original_ext}" if original_ext else f"resume_{timestamp}"
                    if filename_after_secure and filename_after_secure != original_ext:
                        final_filename_to_use = f"{secure_filename(original_uploaded_filename.rsplit('.', 1)[0])}_{timestamp}.{original_ext}"

                    saved_file_full_path = os.path.join(resume_dir, final_filename_to_use)
                    file.save(saved_file_full_path)
                    file_path_to_db = saved_file_full_path
                    print("saved_file_full_path", saved_file_full_path)

                    # 使用spark.py处理PDF并转换为markdown
                    try:
                        result = process_pdf_to_markdown(saved_file_full_path, job)
                        print("process_pdf_to_markdown result:", result)
                        
                        # 提取三个部分
                        markdown_content = result.get('resume', '')
                        job_match_score = result.get('match_score', '')
                        improvement_suggestions = result.get('suggestions', '')
                        
                        # 保存完整结果到JSON文件
                        markdown_file_name = f"resume_analysis_{timestamp}.json"
                        markdown_file_path = os.path.join(resume_dir, markdown_file_name)
                        with open(markdown_file_path, 'w', encoding='utf-8') as f:
                            json.dump({
                                'resume': markdown_content,
                                'match_score': job_match_score,
                                'suggestions': improvement_suggestions,
                                'create_time': now
                            }, f, ensure_ascii=False, indent=4)
                        
                        flash('PDF简历已成功处理并转换为Markdown格式。', 'success')
                    except Exception as e:
                        flash(f'处理PDF文件时出错: {str(e)}', 'danger')
                        markdown_content = "处理PDF时出错"
                        job_match_score = ""
                        improvement_suggestions = ""
                else:
                    flash('不支持的文件格式。', 'danger')
                    return redirect(request.url)

            elif resume_type == 'manual':
                # 收集手动填写的数据
                print("manual")
                real_name = request.form.get('real_name')
                email = request.form.get('email')
                phone = request.form.get('phone')
                education = request.form.get('education')
                work_experience = request.form.get('work_experience')
                projects = request.form.get('projects')
                skills = request.form.get('skills')
                self_evaluation = request.form.get('self_evaluation')
                
                resume_data_manual = {
                    'education': education, 'work_experience': work_experience, 'projects': projects,
                    'skills': skills, 'self_evaluation': self_evaluation, 'create_time': now,
                    'real_name': real_name, 'email': email, 'phone': phone
                }
                
                # 保存原始数据
                timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
                manual_file_name = f'manual_resume_{timestamp}.json'
                file_path_to_db = os.path.join(resume_dir, manual_file_name)
                with open(file_path_to_db, 'w', encoding='utf-8') as f:
                    json.dump(resume_data_manual, f, ensure_ascii=False, indent=4)
                
                # 使用spark.py处理文本并转换为markdown
                try:
                    text_content = json.dumps(resume_data_manual, ensure_ascii=False)
                    markdown_content = process_text_to_markdown(text_content)
                    
                    # 手动填写的简历暂时不提供岗位匹配度和改进建议
                    job_match_score = ""
                    improvement_suggestions = ""
                    
                    # 保存markdown到JSON文件
                    markdown_file_name = f"manual_markdown_{timestamp}.json"
                    markdown_file_path = os.path.join(resume_dir, markdown_file_name)
                    with open(markdown_file_path, 'w', encoding='utf-8') as f:
                        json.dump({
                            'markdown': markdown_content,
                            'match_score': job_match_score,
                            'suggestions': improvement_suggestions,
                            'create_time': now
                        }, f, ensure_ascii=False, indent=4)
                    
                    flash('手动填写的简历已保存并转换为Markdown格式。', 'success')
                except Exception as e:
                    flash(f'处理简历数据时出错: {str(e)}', 'danger')
                    markdown_content = "处理简历数据时出错"
                    job_match_score = ""
                    improvement_suggestions = ""
            else:
                flash('无效的简历类型。', 'danger')
                return redirect(request.url)

            # 保存到数据库（新的简化结构）
            if file_path_to_db and markdown_content:
                print('此处正常')
                # 确保变量存在，如果不存在则设为空字符串
                if 'job_match_score' not in locals():
                    job_match_score = ""
                if 'improvement_suggestions' not in locals():
                    improvement_suggestions = ""
                    
                c.execute('''
                    INSERT INTO resumes (user_id, job_id, file_path, markdown_content, job_match_score, improvement_suggestions, create_time)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                ''', (current_user.id, job_id, file_path_to_db, markdown_content, job_match_score, improvement_suggestions, now))
                conn.commit()
                resume_id = c.lastrowid
                return redirect(url_for('interview_prepare', job_id=job_id, resume_id=resume_id))
            else:
                print("file_path_to_db", file_path_to_db)
                flash('保存简历时出错，请重试。', 'danger')
                return redirect(request.url)

        except sqlite3.Error as e_sql:
            conn.rollback()
            flash(f'数据库错误: {str(e_sql)}', 'danger')
            return redirect(request.url)
        except Exception as e_main:
            flash(f'处理简历时出错: {str(e_main)}', 'danger')
            return redirect(request.url)
        finally:
            conn.close()

    return render_template('resume_select.html', job=job)







# 其他路由 (interview_prepare, interview_start, interview_session) 保持不变
@app.route('/interview/prepare/<int:job_id>/<int:resume_id>', methods=['GET'])
@login_required
def interview_prepare(job_id, resume_id):
    # 获取岗位和简历信息
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        c.execute('SELECT * FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        if not job:
            flash('岗位不存在')
            return redirect(url_for('dashboard'))

        c.execute('SELECT * FROM resumes WHERE id = ? AND user_id = ? AND job_id = ?',
                  (resume_id, current_user.id, job_id))
        resume = c.fetchone()
        if not resume:
            flash('简历不存在')
            return redirect(url_for('dashboard'))
    finally:
        conn.close()

    return render_template('interview_prepare.html', job=job, resume=resume)


@app.route('/interview/start/<int:job_id>/<int:resume_id>', methods=['GET'])
@login_required
def interview_start(job_id, resume_id):
    """开始面试页面"""
    # 验证岗位和简历是否属于当前用户
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        # 验证岗位
        c.execute('SELECT * FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        if not job:
            flash('岗位不存在或无权访问')
            return redirect(url_for('dashboard'))
        
        # 验证简历
        c.execute('SELECT * FROM resumes WHERE id = ? AND user_id = ? AND job_id = ?', (resume_id, current_user.id, job_id))
        resume = c.fetchone()
        if not resume:
            flash('简历不存在或无权访问')
            return redirect(url_for('dashboard'))
        
        # 创建面试记录
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f')
        c.execute('''
            INSERT INTO interviews (user_id, job_id, real_name, email, phone, resume_id, scenario_id, start_time, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (current_user.id, job_id, current_user.real_name or '', current_user.email, '', resume_id, 'default', now, 'starting'))
        interview_id = c.lastrowid
        conn.commit()
        
    finally:
        conn.close()
    
    return render_template('interview_session.html', 
                         interview_id=interview_id,
                         job=job, 
                         resume=resume,
                         current_user=current_user)

@app.route('/interview/session/<int:interview_id>', methods=['GET'])
@login_required
def interview_session(interview_id):
    # 获取面试信息
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    try:
        c.execute('''
            SELECT i.*, j.title as job_title, j.description as job_description, r.type as resume_type
            FROM interviews i
            JOIN jobs j ON i.job_id = j.id
            JOIN resumes r ON i.resume_id = r.id
            WHERE i.id = ? AND i.user_id = ?
        ''', (interview_id, current_user.id))
        interview = c.fetchone()
        if not interview:
            flash('面试不存在')
            return redirect(url_for('dashboard'))

        # 如果是上传的简历，获取文件名
        resume_file = None
        if interview[12] == 'upload':  # resume_type
            c.execute('SELECT file_path FROM resumes WHERE id = ?', (interview[3],))  # resume_id
            resume = c.fetchone()
            if resume and resume[0]:
                resume_file = os.path.basename(resume[0])
    finally:
        conn.close()

    return render_template('interview_session.html', 
                         interview_id=interview_id,
                         interview=interview,
                         resume_file=resume_file)



@app.route('/api/interview/start-ai', methods=['POST'])
@login_required
def api_interview_start_ai():
    """开始AI智能面试"""
    try:
        data = request.get_json()
        interview_id = data.get('interviewId')
        job_id = data.get('jobId')
        resume_id = data.get('resumeId')
        
        if not job_id or not resume_id:
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400
        
        # 获取岗位和简历信息
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT title, description FROM jobs WHERE id = ?', (job_id,))
        job_info = c.fetchone()
        c.execute('SELECT markdown_content FROM resumes WHERE id = ?', (resume_id,))
        resume_info = c.fetchone()
        conn.close()
        
        if not job_info or not resume_info:
            return jsonify({'success': False, 'error': '岗位或简历信息不存在'}), 400
        
        # 使用AI生成第一个问题
        from spark import generate_interview_question_ai
        try:
            audio_url, first_question = generate_interview_question_ai(
                job_title=job_info[0],
                resume=resume_info[0],
                response="开始面试"
            )
        except:
            first_question = '同学你好，请根据岗位描述和你的简历，简单介绍一下你自己。'
            audio_url = None
        
        # 更新面试状态并保存第一个问题
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute(
            'UPDATE interviews SET status = ? WHERE id = ?',
            ('in_progress', interview_id)
        )
        
        # 保存第一个问题到数据库
        c.execute(
            'INSERT INTO interview_answers (interview_id, question_id, question_text) VALUES (?, ?, ?)',
            (interview_id, '1', first_question)
        )
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'first_question': first_question,
            'audio_url': audio_url,
            'interview_id': interview_id,
            'ai_mode': True,
            'interview_duration': 15 * 60  # 15分钟
        })
    except Exception as e:
        return jsonify({'success': False, 'error': f'启动AI面试失败: {str(e)}'}), 500


@app.route('/api/interview/answer-ai', methods=['POST'])
@login_required
def api_interview_answer_ai():
    """处理AI面试回答"""
    try:
        data = request.get_json()
        interview_id = data.get('interview_id')
        question_id = data.get('question_id')
        answer = data.get('answer')
        print("test")
        print(interview_id, question_id, answer)
        
        if not (interview_id and question_id is not None and answer):
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400
        
        # 更新当前问题的回答
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute(
            'UPDATE interview_answers SET answer_text = ? WHERE interview_id = ? AND question_id = ?',
            (answer, interview_id, question_id)
        )
        conn.commit()

        # 获取面试相关信息
        c.execute('''
            SELECT i.job_id, i.resume_id, j.title, r.markdown_content 
            FROM interviews i 
            JOIN jobs j ON i.job_id = j.id 
            JOIN resumes r ON i.resume_id = r.id
            WHERE i.id = ?
        ''', (interview_id,))
        interview_info = c.fetchone()
        
        # 获取历史回答
        c.execute('''
            SELECT answer_text 
            FROM interview_answers 
            WHERE interview_id = ? 
            ORDER BY question_id
        ''', (interview_id,))
        history_answers = [row[0] for row in c.fetchall()]
        conn.close()
        print(history_answers)
        if not interview_info:
            print('面试信息不存在')
            return jsonify({'success': False, 'error': '面试信息不存在'}), 400
        
        # 检查面试时间是否超过15分钟
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT start_time FROM interviews WHERE id = ?', (interview_id,))
        start_time_str = c.fetchone()[0]
        conn.close()
        
        start_time = datetime.strptime(start_time_str, '%Y-%m-%d %H:%M:%S.%f')
        current_time = datetime.now()
        elapsed_minutes = (current_time - start_time).total_seconds() / 60
        
        
        # 使用AI生成下一个问题
        from spark import generate_interview_question_ai
        try:
            # 构建历史回答字符串
            history_text = "\n".join([f"回答{i+1}: {ans}" for i, ans in enumerate(history_answers)])
            
            audio_url, next_question = generate_interview_question_ai(
                job_title=interview_info[2],
                resume=interview_info[3],
                response=f"当前回答: {answer}\n\n历史回答:\n{history_text}"
            )
        except Exception as e:
            print(f"AI生成问题失败: {e}")
            next_question = "请继续介绍您的相关经验。"
            audio_url = None
        
        if next_question:
           
            # 保存下一个问题到数据库
            next_question_id = int(question_id) + 1
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            c.execute(
                'INSERT INTO interview_answers (interview_id, question_id, question_text) VALUES (?, ?, ?)',
                (interview_id, str(next_question_id), next_question)
            )
            conn.commit()
            conn.close()
            
            return jsonify({
                'success': True,
                'next_question': next_question,
                'audio_url': audio_url,
                'question_id': next_question_id,
                'interview_completed': False,
                'ai_mode': True,
                'remaining_time': max(0, 15 * 60 - elapsed_minutes * 60)  # 剩余时间（秒）
            })
    except Exception as e:
        return jsonify({'success': False, 'error': f'AI面试处理失败: {str(e)}'}), 500


@app.route('/api/interview/screenshot', methods=['POST'])
@login_required
def api_interview_screenshot():
    """保存面试截图并进行实时表情分析"""
    try:
        # 获取FormData中的数据
        interview_id = request.form.get('interview_id')
        screenshot_file = request.files.get('screenshot')

        if not interview_id or not screenshot_file:
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        # 创建特定于面试的截图保存目录
        screenshot_dir = os.path.join('user_data', 'screenshots', f'interview_{interview_id}')
        os.makedirs(screenshot_dir, exist_ok=True)

        # 生成截图文件名（只使用时间戳，增加微秒以确保唯一性）
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        screenshot_filename = f'{timestamp}.jpg'
        screenshot_path = os.path.join(screenshot_dir, screenshot_filename)

        # 保存截图文件
        screenshot_file.save(screenshot_path)

        # 初始化分析结果
        emotion_score = 0
        au_score = 0
        analysis_success = False
        
        try:
            # 导入表情分析模块
            from feat_score import feat_init, evaluate_emotion_score, evaluate_au_score, generate_emotion_feedback, generate_au_feedback
            
            # 初始化检测器并分析截图
            detector = feat_init()
            result = detector.detect_image(screenshot_path, data_type="image")
            
            if result is not None and not result.empty:
                # 计算情绪和AU得分
                emotion_score = evaluate_emotion_score(result.emotions)
                au_score = evaluate_au_score(result.aus)
                analysis_success = True
                # 使用 app.logger 替代 print
                app.logger.info(f"截图分析成功: 情绪得分={emotion_score:.1f}, AU得分={au_score:.1f}")
            else:
                app.logger.warning(f"截图 {screenshot_path} 中未检测到人脸")
                
        except Exception as analysis_error:
            app.logger.error(f"表情分析失败: {analysis_error}")
            # 分析失败时使用默认值
            emotion_score = 50.0
            au_score = 50.0

        try:
            # 记录到数据库
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            c.execute('''INSERT INTO interview_screenshots 
                        (interview_id, screenshot_path, captured_at, emotion_score, AU_score)
                        VALUES (?, ?, ?, ?, ?)''',
                      (interview_id, screenshot_path, datetime.now().isoformat(), emotion_score, au_score))
            conn.commit()
        except Exception as e:
            conn.rollback()
            raise e
        finally:
            conn.close()

        return jsonify({
            'success': True,
            'screenshot_path': screenshot_path,
            'analysis': {
                'emotion_score': round(emotion_score, 1),
                'au_score': round(au_score, 1),
                'analysis_success': analysis_success,
                'timestamp': timestamp
            }
        })
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        app.logger.error(f"截图接口错误详情: {error_details}")
        return jsonify({'success': False, 'error': str(e), 'details': error_details}), 500


@app.route('/api/interview/save-audio', methods=['POST'])
@login_required
def api_interview_save_audio():
    """保存面试回答音频"""
    try:
        # 获取表单数据
        interview_id = request.form.get('interview_id')
        question_id = request.form.get('question_id')
        audio_file = request.files.get('audio')

        if not all([interview_id, question_id, audio_file]):
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400

        # 验证面试是否属于当前用户
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT id FROM interviews WHERE id = ? AND user_id = ?', (interview_id, current_user.id))
        if not c.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': '面试不存在或无权限访问'}), 404

        # 创建音频保存目录
        audio_dir = os.path.join(app.config['INTERVIEW_FOLDER'], f'interview_{interview_id}')
        os.makedirs(audio_dir, exist_ok=True)

        # 生成音频文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        audio_filename = f'answer_{question_id}_{timestamp}.wav'
        audio_path = os.path.join(audio_dir, audio_filename)

        # 保存音频文件
        audio_file.save(audio_path)

        # 更新数据库中的音频路径
        c.execute('''
            UPDATE interview_answers 
            SET answer_audio_path = ? 
            WHERE interview_id = ? AND question_id = ?
        ''', (audio_path, interview_id, question_id))

        conn.commit()
        conn.close()

        return jsonify({
            'success': True,
            'audio_path': audio_path,
            'message': '音频保存成功'
        })

    except Exception as e:
        return jsonify({'success': False, 'error': f'保存音频失败: {str(e)}'}), 500
@app.route('/api/interview/end', methods=['POST'])
@login_required
def api_interview_end():
    """结束面试API"""
    try:
        data = request.get_json()
        interview_id = data.get('interview_id')
        
        # 获取面试信息进行分析
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证面试是否属于当前用户
        c.execute('SELECT * FROM interviews WHERE id = ? AND user_id = ?', (interview_id, current_user.id))
        interview = c.fetchone()
        
        if not interview:
            conn.close()
            return jsonify({'success': False, 'error': '面试不存在或无权限访问'}), 404

        # 先更新面试状态为分析中
        c.execute(
            'UPDATE interviews SET status = ?, end_time = ? WHERE id = ?',
            ('analyzing', datetime.now().strftime('%Y-%m-%d %H:%M:%S.%f'), interview_id)
        )
        conn.commit()
        conn.close()
        
        # 启动后台分析线程
        analysis_thread = threading.Thread(target=background_analysis, args=(interview_id,))
        analysis_thread.daemon = True
        analysis_thread.start()
        
        return jsonify({'success': True, 'message': '面试已结束，正在进行分析...'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


def background_analysis(interview_id):
    """后台分析函数"""
    try:
        print(f'开始分析面试 {interview_id}')
        
        # 创建三个分析线程
        threads = []
        
        # 表情分析线程
        expression_thread = threading.Thread(target=process_expression_and_body_language, args=(interview_id,))
        threads.append(expression_thread)
        
        # 语音分析线程
        audio_thread = threading.Thread(target=process_interview_audio_score, args=(interview_id,))
        threads.append(audio_thread)
        
        # 情绪分析线程
        emotion_thread = threading.Thread(target=feat_detect, args=(interview_id,))
        threads.append(emotion_thread)
        
        # 启动所有线程
        for thread in threads:
            thread.start()
        
        # 等待所有线程完成
        for thread in threads:
            thread.join()
        
        print(f'所有分析模块完成，开始AI评估面试 {interview_id}')
        
        # 所有分析完成后，进行AI评估
        evaluation_result = evaluate_interview_performance_ai(interview_id)
        
        # 将分析结果转换为JSON字符串存储
        evaluation_json = json.dumps(evaluation_result, ensure_ascii=False)
        
        # 更新面试状态和分析结果
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute(
            'UPDATE interviews SET status = ?, evaluation_data = ? WHERE id = ?',
            ('completed', evaluation_json, interview_id)
        )
        conn.commit()
        conn.close()
        
        print(f'面试 {interview_id} 分析完成')
        
    except Exception as e:
        print(f'分析面试 {interview_id} 时出错: {str(e)}')
        # 更新状态为错误
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            c.execute(
                'UPDATE interviews SET status = ? WHERE id = ?',
                ('error', interview_id)
            )
            conn.commit()
            conn.close()
        except:
            pass


def get_key_issues_for_interview_by_screenshots(interview_id):
    """
    基于截图得分获取面试重点问题

    Args:
        interview_id: 面试ID

    Returns:
        list: 重点问题列表，最多返回2个问题
    """
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        # 首先获取该面试的所有问题数量
        c.execute('''
            SELECT COUNT(*) FROM interview_answers 
            WHERE interview_id = ? AND question_text IS NOT NULL
        ''', (interview_id,))

        total_questions = c.fetchone()[0]
        if total_questions == 0:
            return []

        # 确定要返回的问题数量：min(2, 问题个数)
        max_issues = min(2, total_questions)

        # 获取截图得分最低的截图时间点，按得分升序排列
        c.execute('''
            SELECT captured_at, emotion_score, AU_score, 
                   COALESCE(emotion_score, 0) + COALESCE(AU_score, 0) as total_score
            FROM interview_screenshots 
            WHERE interview_id = ? 
            AND (emotion_score IS NOT NULL OR AU_score IS NOT NULL)
            ORDER BY total_score ASC, captured_at ASC
        ''', (interview_id,))

        low_score_screenshots = c.fetchall()

        if not low_score_screenshots:
            # 如果没有截图得分数据，直接返回前面的问题
            c.execute('''
                SELECT question_text, created_at, question_id
                FROM interview_answers 
                WHERE interview_id = ? AND question_text IS NOT NULL
                ORDER BY question_id ASC
                LIMIT ?
            ''', (interview_id, max_issues))

            results = c.fetchall()
            return [{'question_text': q[0], 'score': 0, 'question_id': q[2]} for q in results]

        key_issues = []
        processed_questions = set()  # 避免重复问题

        # 遍历得分最低的截图
        for screenshot_time, emotion_score, au_score, total_score in low_score_screenshots:
            if len(key_issues) >= max_issues:
                break

            # 找到这个截图时间之前的第一个问题
            c.execute('''
                SELECT question_text, question_id, created_at
                FROM interview_answers 
                WHERE interview_id = ? 
                AND question_text IS NOT NULL 
                AND created_at <= ?
                AND question_id NOT IN ({})
                ORDER BY created_at DESC
                LIMIT 1
            '''.format(','.join('?' * len(processed_questions))),
                      (interview_id, screenshot_time, *processed_questions))

            question_result = c.fetchone()

            if question_result:
                question_text, question_id, created_at = question_result
                processed_questions.add(question_id)

                key_issues.append({
                    'question_text': question_text,
                    'score': total_score,
                    'question_id': question_id,
                    'emotion_score': emotion_score,
                    'au_score': au_score,
                    'screenshot_time': screenshot_time
                })
        print("key_issues", key_issues)
        # 如果基于截图找到的问题不足，补充前面的问题
        if len(key_issues) < max_issues:
            remaining_count = max_issues - len(key_issues)

            placeholders = ','.join('?' * len(processed_questions)) if processed_questions else '""'
            c.execute(f'''
                SELECT question_text, question_id, created_at
                FROM interview_answers 
                WHERE interview_id = ? 
                AND question_text IS NOT NULL
                AND question_id NOT IN ({placeholders})
                ORDER BY question_id ASC
                LIMIT ?
            ''', (interview_id, *processed_questions, remaining_count))

            additional_questions = c.fetchall()

            for question_text, question_id, created_at in additional_questions:
                key_issues.append({
                    'question_text': question_text,
                    'score': 50,  # 默认分数
                    'question_id': question_id,
                    'emotion_score': None,
                    'au_score': None,
                    'screenshot_time': None
                })

        return key_issues

    except Exception as e:
        print(f"获取重点问题时出错: {e}")
        return []
    finally:
        conn.close()
@app.route('/api/interview/analysis/<int:job_id>', methods=['GET'])
@login_required
def get_interview_analysis(job_id):
    """获取岗位的最新面试分析数据"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证岗位是否属于当前用户
        c.execute('SELECT * FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        
        if not job:
            conn.close()
            return jsonify({'success': False, 'error': '岗位不存在或无权限访问'}), 404
        
        # 获取该岗位最新的已完成面试分析数据
        c.execute('''
            SELECT evaluation_data, face_spark_score, audio_score, 
                   audio_pronunciation_score, audio_fluency_score, audio_tone_score,
                   audio_rhythm_score, audio_integrity_score,
                   feat_final_score, feat_emotion_score, feat_au_score, feat_evaluation,id
            FROM interviews 
            WHERE job_id = ? AND user_id = ? AND status = 'completed' AND evaluation_data IS NOT NULL
            ORDER BY end_time DESC LIMIT 1
        ''', (job_id, current_user.id))
        
        result = c.fetchone()
        conn.close()
        
        if result and result[0]:
            try:
                # 解析JSON数据
                evaluation_data = json.loads(result[0])
                
                # 添加分析模块的分数数据
                if result[1] is not None:  # face_spark_score
                    evaluation_data['face_spark_score'] = result[1]
                if result[2] is not None:  # audio_score
                    evaluation_data['audio_overall_score'] = result[2]
                if result[3] is not None:  # audio_pronunciation_score
                    evaluation_data['audio_pronunciation_score'] = result[3]
                if result[4] is not None:  # audio_fluency_score
                    evaluation_data['audio_fluency_score'] = result[4]
                if result[5] is not None:  # audio_tone_score
                    evaluation_data['audio_tone_score'] = result[5]
                if result[6] is not None:  # audio_rhythm_score
                    evaluation_data['audio_rhythm_score'] = result[6]
                if result[7] is not None:  # audio_integrity_score
                    evaluation_data['audio_integrity_score'] = result[7]
                if result[8] is not None:  # feat_final_score
                    evaluation_data['feat_final_score'] = result[8]
                if result[9] is not None:  # feat_emotion_score
                    evaluation_data['feat_emotion_score'] = result[9]
                if result[10] is not None:  # feat_au_score
                    evaluation_data['feat_au_score'] = result[10]
                if result[11] is not None:  # feat_evaluation
                    evaluation_data['feat_evaluation'] = result[11]

                interview_id = result[12]  # 获取面试ID
                key_issues = get_key_issues_for_interview_by_screenshots(interview_id)
                print("key_issues", key_issues)
                evaluation_data['key_issues'] = key_issues
                return jsonify({
                    'success': True, 
                    'analysis': evaluation_data
                })
            except json.JSONDecodeError:
                return jsonify({'success': False, 'error': '面试分析数据格式错误'})
        else:
            return jsonify({'success': False, 'error': '暂无面试分析数据'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500


@app.route('/api/interview/status/<int:interview_id>', methods=['GET'])
@login_required
def get_interview_status(interview_id):
    """获取面试状态"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证面试是否属于当前用户
        c.execute('SELECT * FROM interviews WHERE id = ? AND user_id = ?', (interview_id, current_user.id))
        interview = c.fetchone()
        
        if not interview:
            conn.close()
            return jsonify({'success': False, 'error': '面试不存在或无权限访问'}), 404
        
        # 获取面试信息
        interview_data = {
            'id': interview[0],
            'user_id': interview[1],
            'job_id': interview[2],
            'real_name': interview[3],
            'email': interview[4],
            'phone': interview[5],
            'resume_id': interview[6],
            'scenario_id': interview[7],
            'start_time': interview[8],
            'end_time': interview[9],
            'status': interview[10],
            'evaluation_data': interview[11]
        }
        
        conn.close()
        return jsonify({'success': True, 'interview': interview_data})
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'获取面试状态失败: {str(e)}'}), 500


@app.route('/api/interview/latest-status/<int:job_id>', methods=['GET'])
@login_required
def get_latest_interview_status(job_id):
    """获取指定岗位的最新面试状态"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证岗位是否属于当前用户
        c.execute('SELECT * FROM jobs WHERE id = ? AND user_id = ?', (job_id, current_user.id))
        job = c.fetchone()
        
        if not job:
            conn.close()
            return jsonify({'success': False, 'error': '岗位不存在或无权限访问'}), 404
        
        # 获取该岗位最新的面试状态
        c.execute('''
            SELECT id, user_id, job_id, real_name, email, phone, resume_id, scenario_id, 
                   start_time, end_time, status, evaluation_data
            FROM interviews 
            WHERE job_id = ? AND user_id = ?
            ORDER BY start_time DESC LIMIT 1
        ''', (job_id, current_user.id))
        
        interview = c.fetchone()
        conn.close()
        
        if interview:
            interview_data = {
                'id': interview[0],
                'user_id': interview[1],
                'job_id': interview[2],
                'real_name': interview[3],
                'email': interview[4],
                'phone': interview[5],
                'resume_id': interview[6],
                'scenario_id': interview[7],
                'start_time': interview[8],
                'end_time': interview[9],
                'status': interview[10],
                'evaluation_data': interview[11]
            }
            return jsonify({'success': True, 'interview': interview_data})
        else:
            return jsonify({'success': False, 'error': '该岗位暂无面试记录'})
            
    except Exception as e:
        return jsonify({'success': False, 'error': f'获取面试状态失败: {str(e)}'}), 500


# 训练相关路由
@app.route('/training')
@login_required
def training_session():
    """训练页面"""
    # 获取URL参数中的job和job_id参数
    job_position = request.args.get('job', 'AI算法工程师')
    job_id = request.args.get('job_id', None)
    return render_template('training_session.html', job_position=job_position, job_id=job_id)

@app.route('/api/training/question', methods=['POST'])
@login_required
def generate_training_question():
    """生成训练问题"""
    try:
        data = request.get_json()
        position = data.get('position', 'AI算法工程师')
        
        # 调用spark.py中的question函数生成问题
        import spark
        result = spark.question(position)
        
        if result and result.get('content'):
            return jsonify({
                'success': True,
                'question': result['content'],
                'interview_id': result['event_id']  # 从spark.py获取event_id并作为interview_id返回
            })
        else:
            return jsonify({
                'success': False,
                'message': '生成问题失败'
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'生成问题失败: {str(e)}'
        }), 500

# 训练相关API

@app.route('/api/training/evaluate', methods=['POST'])
@login_required
def evaluate_training_answer():
    """评测训练回答"""
    try:
        # 获取基本参数
        job_id = request.form.get('job_id')
        question_text = request.form.get('question_text')
        answer_text = request.form.get('answer_text')
        event_id = request.form.get('event_id')  # 获取event_id参数
        
        print(f"训练评测参数: user_id={current_user.id}, job_id={job_id}")
        
        # 验证job_id是否为有效值
        if not job_id or job_id == 'None' or job_id == '':
            return jsonify({
                'success': False,
                'message': '缺少有效的岗位ID参数，请从岗位页面进入训练模式'
            }), 400
        
        if not all([job_id, question_text, answer_text]):
            return jsonify({
                'success': False,
                'message': '缺少必要参数'
            }), 400
        
        # 保存训练问题和答案
        save_result = save_training_answer(
            current_user.id, job_id, question_text, answer_text
        )
        
        if not save_result.get('success'):
            return jsonify({
                'success': False,
                'message': f'保存训练答案失败: {save_result.get("error")}'
            }), 500
        
        # 获取新创建的answer_id
        answer_id = save_result.get('answer_id')
        
        # 在主线程中提取请求数据
        audio_file = None
        if 'audio' in request.files:
            audio_file = request.files['audio']
        
        # 获取用户ID（在线程外获取，避免线程中访问current_user）
        user_id = current_user.id
        
        # 创建多线程处理
        threads = []
        results = {}
        
        def audio_thread_wrapper():
            if audio_file and audio_file.filename != '':
                results['audio_result'] = process_training_audio_evaluation(
                    user_id, job_id, audio_file, answer_text, answer_id
                )
            else:
                results['audio_result'] = {'success': True, 'audio_score': 0}
        
        def text_thread_wrapper():
            results['text_result'] = process_training_text_evaluation(
                user_id, job_id, answer_text, event_id, answer_id
            )
        
        # 启动线程
        audio_thread = threading.Thread(target=audio_thread_wrapper)
        text_thread = threading.Thread(target=text_thread_wrapper)
        
        threads = [audio_thread, text_thread]
        
        for thread in threads:
            thread.start()
        
        for thread in threads:
            thread.join()
        
        # 获取评测结果
        audio_result = results.get('audio_result', {})
        text_result = results.get('text_result', {})
        
        # 计算最终得分
        final_score_result = calculate_final_score(user_id, job_id, answer_id)
        
        if not final_score_result.get('success'):
            return jsonify({
                'success': False,
                'message': f'计算最终得分失败: {final_score_result.get("error")}'
            }), 500
        
        # 构建返回结果
        text_evaluation = text_result.get('text_evaluation', '')
        
        # 确保text_evaluation是完整的评测结果
        if isinstance(text_evaluation, dict):
            # 如果是字典格式，直接使用
            formatted_text_evaluation = text_evaluation
        elif isinstance(text_evaluation, str) and text_evaluation:
            # 如果是字符串格式，尝试解析为JSON
            try:
                import json
                formatted_text_evaluation = json.loads(text_evaluation)
            except (json.JSONDecodeError, ValueError):
                # 如果解析失败，保持原字符串格式
                formatted_text_evaluation = text_evaluation
        else:
            # 如果为空，设置默认值
            formatted_text_evaluation = ''
        
        response_data = {
            'success': True,
            'final_score': final_score_result.get('final_score', 0),
            'text_score': final_score_result.get('text_score', 0),
            'audio_score': final_score_result.get('audio_score', 0),
            'text_evaluation': formatted_text_evaluation,
            'audio_evaluation': audio_result.get('detailed_scores', {})
        }
        print(response_data)
        
        return jsonify(response_data)
        
    except Exception as e:
        print(f"训练评测异常: {e}")
        return jsonify({
            'success': False,
            'message': f'评测失败: {str(e)}'
        }), 500


@app.route('/api/training/statistics', methods=['GET'])
@login_required
def get_training_statistics():
    """获取训练统计信息"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        job_id = request.args.get('job_id', None, type=int)
        
        # 获取用户的训练统计
        if job_id is not None:
            c.execute('''
                SELECT 
                    COUNT(*) as total_count,
                    AVG(final_score) as avg_score,
                    MAX(final_score) as max_score,
                    MIN(final_score) as min_score
                FROM training_answers 
                WHERE user_id = ? AND job_id = ? AND final_score IS NOT NULL
            ''', (current_user.id, job_id))
        else:
            c.execute('''
                SELECT 
                    COUNT(*) as total_count,
                    AVG(final_score) as avg_score,
                    MAX(final_score) as max_score,
                    MIN(final_score) as min_score
                FROM training_answers 
                WHERE user_id = ? AND final_score IS NOT NULL
            ''', (current_user.id,))
        
        stats = c.fetchone()
        conn.close()
        
        if stats:
            total_count, avg_score, max_score, min_score = stats
            return jsonify({
                'success': True,
                'total_count': total_count or 0,
                'avg_score': round(avg_score, 1) if avg_score else 0,
                'max_score': round(max_score, 1) if max_score else 0,
                'min_score': round(min_score, 1) if min_score else 0
            })
        else:
            return jsonify({
                'success': True,
                'total_count': 0,
                'avg_score': 0,
                'max_score': 0,
                'min_score': 0
            })
            
    except Exception as e:
        print(f"获取训练统计失败: {e}")
        return jsonify({
            'success': False,
            'message': f'获取统计信息失败: {str(e)}'
        }), 500


@app.route('/api/training/records', methods=['GET'])
@login_required
def get_training_records():
    """获取训练记录列表"""
    try:
        limit = request.args.get('limit', 10, type=int)
        job_id = request.args.get('job_id', None, type=int)
        result = get_user_training_answers(current_user.id, limit, job_id)
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify({
                'success': False,
                'message': '获取训练记录失败'
            }), 500
            
    except Exception as e:
        print(f"获取训练记录失败: {e}")
        return jsonify({
            'success': False,
            'message': f'获取训练记录失败: {str(e)}'
        }), 500


@app.route('/api/training/record/<int:answer_id>', methods=['GET'])
@login_required
def get_training_record_detail(answer_id):
    """获取训练记录详情"""
    try:
        result = get_training_answer_details(answer_id, current_user.id)
        
        if result.get('success'):
            return jsonify(result)
        else:
            return jsonify({
                'success': False,
                'message': '获取训练记录详情失败'
            }), 404
            
    except Exception as e:
        print(f"获取训练记录详情失败: {e}")
        return jsonify({
            'success': False,
            'message': f'获取训练记录详情失败: {str(e)}'
        }), 500


def evaluate_interview_performance_ai(interview_id):
    """使用AI评估面试表现"""
    try:
        # 获取面试完整信息
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('''
            SELECT i.job_id, i.resume_id, j.title, j.description 
            FROM interviews i 
            JOIN jobs j ON i.job_id = j.id 
            WHERE i.id = ?
        ''', (interview_id,))
        interview_info = c.fetchone()
        
        # 获取简历内容
        resume_content = ""
        if interview_info and interview_info[1]:  # resume_id存在
            c.execute('''
                SELECT markdown_content 
                FROM resumes 
                WHERE id = ?
            ''', (interview_info[1],))
            resume_result = c.fetchone()
            if resume_result and resume_result[0]:
                resume_content = resume_result[0]
        
        # 获取所有问答记录，包含问题文本和答案文本
        c.execute('''
            SELECT question_id, question_text, answer_text 
            FROM interview_answers 
            WHERE interview_id = ? 
            ORDER BY question_id
        ''', (interview_id,))
        qa_records = c.fetchall()
        
        
        if interview_info and qa_records:
            # 拼接面试对话记录
            interview_dialogue = []
            for question_id, question_text, answer_text in qa_records:
                if question_text and answer_text:
                    interview_dialogue.append(f"面试官：{question_text}")
                    interview_dialogue.append(f"应聘者：{answer_text}")
            
            # 将对话记录拼接成完整字符串
            dialogue_text = "\n\n".join(interview_dialogue)
            
            # 获取各项分析结果
            c.execute('''
                SELECT face_spark_score, audio_score, audio_pronunciation_score, 
                       audio_fluency_score, audio_tone_score, audio_rhythm_score, 
                       audio_integrity_score, feat_final_score, feat_emotion_score, 
                       feat_au_score, feat_evaluation
                FROM interviews 
                WHERE id = ?
            ''', (interview_id,))
            analysis_result = c.fetchone()
            conn.close()
            
            # 构建分析结果字符串
            analysis_summary = ""
            if analysis_result:
                face_score, audio_score, audio_pron, audio_flu, audio_tone, audio_rhythm, audio_int, feat_final, feat_emotion, feat_au, feat_eval = analysis_result
                
                analysis_summary += "\n\n=== 多维度分析结果 ===\n"
                
                if face_score is not None:
                    analysis_summary += f"面部表情评分：{face_score}/100\n"
                
                if audio_score is not None:
                    analysis_summary += f"语音综合评分：{audio_score}/100\n"
                    if audio_pron: analysis_summary += f"  - 发音评分：{audio_pron}/100\n"
                    if audio_flu: analysis_summary += f"  - 流利度评分：{audio_flu}/100\n"
                    if audio_tone: analysis_summary += f"  - 语调评分：{audio_tone}/100\n"
                    if audio_rhythm: analysis_summary += f"  - 节奏评分：{audio_rhythm}/100\n"
                    if audio_int: analysis_summary += f"  - 完整度评分：{audio_int}/100\n"
                
                if feat_final is not None:
                    analysis_summary += f"情绪表现综合评分：{feat_final:.1f}/100\n"
                    if feat_emotion: analysis_summary += f"  - 情绪得分：{feat_emotion:.1f}/100\n"
                    if feat_au: analysis_summary += f"  - 面部动作得分：{feat_au:.1f}/100\n"
                    if feat_eval: analysis_summary += f"  - 详细评价：{feat_eval}\n"
            # print(interview_info[2],interview_info[3],resume_content,dialogue_text,analysis_summary)
            # 调用spark.py中的AI评估函数
            from spark import evaluate_interview_ai
            evaluation_result = evaluate_interview_ai(
                job_title=interview_info[2],
                job_description=interview_info[3],
                resume_content=resume_content,
                dialogue_text=dialogue_text,
                analysis_summary=analysis_summary
            )
            
            # 处理结构化的评估结果
            if isinstance(evaluation_result, dict):
                return {
                    'success': True,
                    'interview_score': evaluation_result.get('interview_score', 0),
                    'interview_analysis': evaluation_result.get('interview_analysis', ''),
                    'dimension_scores': evaluation_result.get('dimension_scores', {})
                }
            else:
                # 兼容旧格式或错误情况
                return {
                    'success': False,
                    'error_message': str(evaluation_result)
                }
        else:
            return "面试数据不完整，无法进行评估。"
    except Exception as e:
        print(f"AI评估面试失败: {e}")
        return "评估过程中出现错误，请稍后重试。"


# 管理员路由
@app.route('/admin')
@login_required
def admin_dashboard():
    # 简单的管理员验证（实际应用中应该有更严格的权限控制）
    if current_user.username != 'admin':
        flash('您没有管理员权限')
        return redirect(url_for('dashboard'))
    return render_template('admin.html')

# 管理员API - 仪表板统计
@app.route('/admin/api/dashboard-stats')
@login_required
def admin_dashboard_stats():
    if current_user.username != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 获取总用户数
        c.execute('SELECT COUNT(*) FROM users')
        total_users = c.fetchone()[0]
        
        # 获取活跃用户数（有面试记录的用户）
        c.execute('SELECT COUNT(DISTINCT user_id) FROM interviews')
        active_users = c.fetchone()[0]
        
        # 获取总岗位数
        c.execute('SELECT COUNT(*) FROM jobs')
        total_jobs = c.fetchone()[0]
        
        # 获取总面试次数
        c.execute('SELECT COUNT(*) FROM interviews')
        total_interviews = c.fetchone()[0]
        
        # 获取用户增长数据（按月统计）
        c.execute('''
            SELECT strftime('%Y-%m', datetime(id, 'unixepoch')) as month, COUNT(*) 
            FROM users 
            GROUP BY month 
            ORDER BY month DESC 
            LIMIT 6
        ''')
        user_growth_raw = c.fetchall()
        user_growth_data = {
            'labels': [row[0] for row in reversed(user_growth_raw)],
            'values': [row[1] for row in reversed(user_growth_raw)]
        }
        
        # 获取面试状态统计
        c.execute('''
            SELECT status, COUNT(*) 
            FROM interviews 
            GROUP BY status
        ''')
        interview_stats_raw = c.fetchall()
        interview_stats_data = {
            'labels': [row[0] for row in interview_stats_raw],
            'values': [row[1] for row in interview_stats_raw]
        }
        
        conn.close()
        
        return jsonify({
            'totalUsers': total_users,
            'activeUsers': active_users,
            'totalJobs': total_jobs,
            'totalInterviews': total_interviews,
            'userGrowthData': user_growth_data,
            'interviewStatsData': interview_stats_data
        })
        
    except Exception as e:
        conn.close()
        return jsonify({'error': str(e)}), 500

# 管理员API - 用户列表
@app.route('/admin/api/users')
@login_required
def admin_users_list():
    if current_user.username != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 获取用户列表（脱敏处理）
        c.execute('''
            SELECT u.id, u.username, u.email,
                   COUNT(DISTINCT j.id) as job_count,
                   COUNT(DISTINCT i.id) as interview_count
            FROM users u
            LEFT JOIN jobs j ON u.id = j.user_id
            LEFT JOIN interviews i ON u.id = i.user_id
            GROUP BY u.id, u.username, u.email
            ORDER BY u.id DESC
        ''')
        users_raw = c.fetchall()
        
        users = []
        for user in users_raw:
            users.append({
                'id': user[0],
                'username': user[1],
                'email': user[2],
                'job_count': user[3],
                'interview_count': user[4],
                'created_at': None  # 可以添加创建时间字段
            })
        
        conn.close()
        return jsonify({'users': users})
        
    except Exception as e:
        conn.close()
        return jsonify({'error': str(e)}), 500

# 管理员API - 删除用户
@app.route('/admin/api/users/<int:user_id>', methods=['DELETE'])
@login_required
def admin_delete_user(user_id):
    if current_user.username != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    # 防止删除管理员账户
    if user_id == 1:  # 假设管理员ID为1
        return jsonify({'error': '不能删除管理员账户'}), 400
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 检查用户是否存在
        c.execute('SELECT username FROM users WHERE id = ?', (user_id,))
        user = c.fetchone()
        if not user:
            conn.close()
            return jsonify({'error': '用户不存在'}), 404
        
        # 防止删除管理员用户
        if user[0] == 'admin':
            conn.close()
            return jsonify({'error': '不能删除管理员账户'}), 400
        
        # 删除用户相关的所有数据
        # 1. 删除面试记录
        c.execute('DELETE FROM interviews WHERE user_id = ?', (user_id,))
        
        # 2. 删除岗位
        c.execute('DELETE FROM jobs WHERE user_id = ?', (user_id,))
        
        # 3. 删除训练记录（如果有相关表）
        c.execute('DELETE FROM training_answers WHERE user_id = ?', (user_id,))
        
        # 4. 最后删除用户
        c.execute('DELETE FROM users WHERE id = ?', (user_id,))
        
        # 删除用户相关的文件
        try:
            # 删除用户数据目录
            user_data_dir = f'user_data/{user_id}'
            if os.path.exists(user_data_dir):
                shutil.rmtree(user_data_dir)
            
            # 删除面试录音文件
            interview_dir = f'uploads/interviews'
            if os.path.exists(interview_dir):
                for item in os.listdir(interview_dir):
                    if item.startswith(f'interview_{user_id}_'):
                        item_path = os.path.join(interview_dir, item)
                        if os.path.isdir(item_path):
                            shutil.rmtree(item_path)
                        else:
                            os.remove(item_path)
            
            # 删除简历文件
            resume_dir = 'uploads/resumes'
            if os.path.exists(resume_dir):
                for item in os.listdir(resume_dir):
                    if item.startswith(f'user_{user_id}_'):
                        os.remove(os.path.join(resume_dir, item))
                        
        except Exception as file_error:
            print(f'删除文件时出错: {file_error}')
            # 文件删除失败不影响数据库删除
        
        conn.commit()
        conn.close()
        
        return jsonify({'success': True, 'message': '用户删除成功'})
        
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({'error': str(e)}), 500

# 管理员API - 岗位列表
@app.route('/admin/api/jobs')
@login_required
def admin_jobs_list():
    if current_user.username != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 获取岗位列表
        c.execute('''
            SELECT j.id, j.title, j.user_id, j.create_time,
                   COUNT(i.id) as interview_count,
                   AVG(CASE WHEN i.evaluation_data IS NOT NULL THEN CAST(JSON_EXTRACT(i.evaluation_data, '$.interview_score') AS REAL) ELSE NULL END) as avg_score
            FROM jobs j
            LEFT JOIN interviews i ON j.id = i.job_id
            GROUP BY j.id, j.title, j.user_id, j.create_time
            ORDER BY j.create_time DESC
        ''')
        jobs_raw = c.fetchall()
        
        jobs = []
        for job in jobs_raw:
            jobs.append({
                'id': job[0],
                'title': job[1],
                'user_id': job[2],
                'create_time': job[3],
                'interview_count': job[4],
                'avg_score': job[5]
            })
        
        conn.close()
        return jsonify({'jobs': jobs})
        
    except Exception as e:
        conn.close()
        return jsonify({'error': str(e)}), 500

# 管理员API - 面试记录列表
@app.route('/admin/api/interviews')
@login_required
def admin_interviews_list():
    if current_user.username != 'admin':
        return jsonify({'error': '权限不足'}), 403
    
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    
    try:
        # 获取面试记录列表
        c.execute('''
            SELECT i.id, i.user_id, i.job_id, i.start_time, i.end_time, i.status,
                   CASE WHEN i.evaluation_data IS NOT NULL THEN CAST(JSON_EXTRACT(i.evaluation_data, '$.interview_score') AS REAL) ELSE NULL END as interview_score
            FROM interviews i
            ORDER BY i.start_time DESC
            LIMIT 100
        ''')
        interviews_raw = c.fetchall()
        
        interviews = []
        for interview in interviews_raw:
            interviews.append({
                'id': interview[0],
                'user_id': interview[1],
                'job_id': interview[2],
                'start_time': interview[3],
                'end_time': interview[4],
                'status': interview[5],
                'interview_score': interview[6]
            })
        
        conn.close()
        return jsonify({'interviews': interviews})
        
    except Exception as e:
        conn.close()
        return jsonify({'error': str(e)}), 500

# OJ相关路由
# OJ相关路由
@app.route('/oj')
@login_required
def oj_index():
    """OJ首页 - 题目列表"""
    page = request.args.get('page', 1, type=int)
    difficulty = request.args.get('difficulty', '')
    category = request.args.get('category', '')
    search = request.args.get('search', '')

    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    # 构建查询条件
    where_conditions = []
    params = []

    if difficulty:
        # 按难度区间匹配
        difficulty_int = int(difficulty)
        if difficulty_int == 400:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 0 AND CAST(difficulty AS INTEGER) < 600")
        elif difficulty_int == 600:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 600 AND CAST(difficulty AS INTEGER) < 800")
        elif difficulty_int == 800:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 800 AND CAST(difficulty AS INTEGER) < 1000")
        elif difficulty_int == 1000:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 1000 AND CAST(difficulty AS INTEGER) < 1200")
        elif difficulty_int == 1200:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 1200 AND CAST(difficulty AS INTEGER) < 1400")
        elif difficulty_int == 1400:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 1400 AND CAST(difficulty AS INTEGER) < 1600")
        elif difficulty_int == 1600:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 1600 AND CAST(difficulty AS INTEGER) < 1800")
        elif difficulty_int == 1800:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 1800 AND CAST(difficulty AS INTEGER) < 2000")
        elif difficulty_int == 2000:
            where_conditions.append("CAST(difficulty AS INTEGER) >= 2000")

    if category:
        where_conditions.append("category = ?")
        params.append(category)

    if search:
        where_conditions.append("(title LIKE ? OR description LIKE ?)")
        params.extend([f'%{search}%', f'%{search}%'])

    where_clause = " WHERE " + " AND ".join(where_conditions) if where_conditions else ""

    try:
        # 获取题目总数
        c.execute(f"SELECT COUNT(*) FROM oj_problem{where_clause}", params)
        total_problems = c.fetchone()[0]

        # 分页参数
        per_page = 20
        offset = (page - 1) * per_page

        # 获取题目列表
        c.execute(f"""
            SELECT id, title, difficulty, category, created_at,
                   (SELECT COUNT(*) FROM oj_submission WHERE problem_id = oj_problem.id) as total_submissions,
                   (SELECT COUNT(*) FROM oj_submission WHERE problem_id = oj_problem.id AND status = 'Accepted') as accepted_count
            FROM oj_problem
            {where_clause}
            ORDER BY id ASC
            LIMIT ? OFFSET ?
        """, params + [per_page, offset])

        problems = []
        for row in c.fetchall():
            total_subs = row[5] or 0
            accepted = row[6] or 0
            acceptance_rate = round((accepted / total_subs * 100), 1) if total_subs > 0 else 0

            problems.append({
                'id': row[0],
                'title': row[1],
                'difficulty': row[2],
                'category': row[3],
                'created_at': row[4],
                'total_submissions': total_subs,
                'accepted_count': accepted,
                'acceptance_rate': acceptance_rate
            })

        # 固定的难度选项
        difficulties = ['400', '600', '800', '1000', '1200', '1400', '1600', '1800', '2000']

        c.execute("SELECT DISTINCT category FROM oj_problem ORDER BY category")
        categories = [row[0] for row in c.fetchall()]

        conn.close()

        # 计算分页信息
        total_pages = (total_problems + per_page - 1) // per_page

        return render_template('oj_index.html',
                               problems=problems,
                               difficulties=difficulties,
                               categories=categories,
                               current_page=page,
                               total_pages=total_pages,
                               total_problems=total_problems,
                               current_difficulty=difficulty,
                               current_category=category,
                               current_search=search)

    except Exception as e:
        conn.close()
        flash(f'获取题目列表失败: {str(e)}')
        return redirect(url_for('dashboard'))


@app.route('/oj/problem/<int:problem_id>')
@login_required
def oj_problem(problem_id):
    """OJ题目详情页"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        # 获取题目信息
        c.execute("""
            SELECT id, title, description, input_format, output_format, 
                   sample_input, sample_output, difficulty, category, time_limit, memory_limit
            FROM oj_problem WHERE id = ?
        """, (problem_id,))

        problem_row = c.fetchone()
        if not problem_row:
            flash('题目不存在')
            return redirect(url_for('oj_index'))

        problem = {
            'id': problem_row[0],
            'title': problem_row[1],
            'description': problem_row[2],
            'input_format': problem_row[3],
            'output_format': problem_row[4],
            'sample_input': problem_row[5],
            'sample_output': problem_row[6],
            'difficulty': problem_row[7],
            'category': problem_row[8],
            'time_limit': problem_row[9],
            'memory_limit': problem_row[10]
        }

        # 获取用户提交历史
        c.execute("""
            SELECT id, status, language, submitted_at, execution_time, memory_used
            FROM oj_submission 
            WHERE user_id = ? AND problem_id = ? 
            ORDER BY submitted_at DESC 
            LIMIT 10
        """, (current_user.id, problem_id))

        submissions = []
        for row in c.fetchall():
            submissions.append({
                'id': row[0],
                'status': row[1],
                'language': row[2],
                'submitted_at': row[3],
                'execution_time': row[4],
                'memory_used': row[5]
            })

        conn.close()

        return render_template('oj_problem.html', problem=problem, submissions=submissions)

    except Exception as e:
        conn.close()
        flash(f'获取题目信息失败: {str(e)}')
        return redirect(url_for('oj_index'))


@app.route('/oj/submit', methods=['POST'])
@login_required
def oj_submit():
    """提交代码"""
    try:
        problem_id = request.form.get('problem_id', type=int)
        code = request.form.get('code', '')
        language = request.form.get('language', 'python')

        if not problem_id or not code.strip():
            return jsonify({'success': False, 'message': '请填写完整信息'})

        # 验证题目是否存在
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute("SELECT id FROM oj_problem WHERE id = ?", (problem_id,))
        if not c.fetchone():
            conn.close()
            return jsonify({'success': False, 'message': '题目不存在'})

        # 保存提交记录
        now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        c.execute("""
            INSERT INTO oj_submission (user_id, problem_id, code, language, status, submitted_at)
            VALUES (?, ?, ?, ?, 'Pending', ?)
        """, (current_user.id, problem_id, code, language, now))

        submission_id = c.lastrowid
        conn.commit()
        conn.close()

        # 在后台线程中执行代码判题
        judge_thread = threading.Thread(target=judge_submission, args=(submission_id,))
        judge_thread.daemon = True
        judge_thread.start()

        return jsonify({
            'success': True,
            'message': '代码提交成功，正在评测中...',
            'submission_id': submission_id
        })

    except Exception as e:
        return jsonify({'success': False, 'message': f'提交失败: {str(e)}'})


@app.route('/oj/submission/<int:submission_id>/status')
@login_required
def oj_submission_status(submission_id):
    """获取提交状态"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        c.execute("""
            SELECT status, output, execution_time, memory_used
            FROM oj_submission 
            WHERE id = ? AND user_id = ?
        """, (submission_id, current_user.id))

        result = c.fetchone()
        conn.close()

        if result:
            return jsonify({
                'success': True,
                'status': result[0],
                'output': result[1],
                'execution_time': result[2],
                'memory_used': result[3]
            })
        else:
            return jsonify({'success': False, 'message': '提交记录不存在'})

    except Exception as e:
        conn.close()
        return jsonify({'success': False, 'message': str(e)})


def judge_submission(submission_id):
    """代码评测函数"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        # 获取提交信息
        c.execute("""
            SELECT s.code, s.language, s.problem_id, p.time_limit, p.memory_limit
            FROM oj_submission s
            JOIN oj_problem p ON s.problem_id = p.id
            WHERE s.id = ?
        """, (submission_id,))

        submission = c.fetchone()
        if not submission:
            return

        code, language, problem_id, time_limit, memory_limit = submission

        # 获取测试用例
        c.execute("""
            SELECT input_data, expected_output
            FROM oj_test_case
            WHERE problem_id = ?
            ORDER BY is_sample DESC, id ASC
        """, (problem_id,))

        test_cases = c.fetchall()

        if not test_cases:
            c.execute("""
                UPDATE oj_submission 
                SET status = 'System Error', output = '没有测试用例'
                WHERE id = ?
            """, (submission_id,))
            conn.commit()
            return

        # 执行代码测试
        status = 'Accepted'
        output_messages = []
        max_time = 0
        max_memory = 0

        for i, (input_data, expected_output) in enumerate(test_cases):
            result = execute_code(code, language, input_data, time_limit, memory_limit)

            if result['status'] == 'Runtime Error' or result['status'] == 'Time Limit Exceeded':
                status = result['status']
                output_messages.append(f"测试用例 {i + 1}: {result['status']}")
                if result.get('error'):
                    output_messages.append(f"错误信息: {result['error']}")
                break
            elif result['output'].strip() != expected_output.strip():
                status = 'Wrong Answer'
                output_messages.append(f"测试用例 {i + 1}: Wrong Answer")
                output_messages.append(f"期望输出: {expected_output}")
                output_messages.append(f"实际输出: {result['output']}")
                break
            else:
                max_time = max(max_time, result.get('execution_time', 0))
                max_memory = max(max_memory, result.get('memory_used', 0))

        if status == 'Accepted':
            output_messages.append(f"所有测试用例通过 ({len(test_cases)} 个)")

        # 更新提交结果
        c.execute("""
            UPDATE oj_submission 
            SET status = ?, output = ?, execution_time = ?, memory_used = ?
            WHERE id = ?
        """, (status, '\n'.join(output_messages), max_time, max_memory, submission_id))

        conn.commit()

    except Exception as e:
        c.execute("""
            UPDATE oj_submission 
            SET status = 'System Error', output = ?
            WHERE id = ?
        """, (f'系统错误: {str(e)}', submission_id))
        conn.commit()
    finally:
        conn.close()


def execute_code(code, language, input_data, time_limit, memory_limit):
    """执行代码并返回结果"""
    try:
        # 将数据库中的\n字符串转换为实际换行符
        if input_data:
            input_data = input_data.replace('\\n', '\n')

        if language == 'python':
            # 创建临时文件
            with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False, encoding='utf-8') as temp_file:
                temp_file.write(code)
                temp_file_path = temp_file.name

            try:
                # 执行Python代码
                start_time = time.time()
                result = subprocess.run(
                    ['python', temp_file_path],
                    input=input_data,
                    capture_output=True,
                    text=True,
                    timeout=time_limit / 1000,
                    encoding='utf-8'
                )
                execution_time = int((time.time() - start_time) * 1000)

                if result.returncode == 0:
                    return {
                        'status': 'Success',
                        'output': result.stdout.strip(),
                        'error': result.stderr,
                        'execution_time': execution_time,
                        'memory_used': 0
                    }
                else:
                    return {
                        'status': 'Runtime Error',
                        'output': result.stdout,
                        'error': result.stderr,
                        'execution_time': execution_time,
                        'memory_used': 0
                    }

            finally:
                # 清理临时文件
                if os.path.exists(temp_file_path):
                    os.unlink(temp_file_path)

        elif language == 'cpp':
            # C++代码执行逻辑
            with tempfile.NamedTemporaryFile(mode='w', suffix='.cpp', delete=False, encoding='utf-8') as temp_file:
                temp_file.write(code)
                cpp_file_path = temp_file.name

            exe_file_path = cpp_file_path.replace('.cpp', '.exe')

            try:
                # 编译C++代码
                compile_result = subprocess.run(
                    ['g++', '-o', exe_file_path, cpp_file_path],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    encoding='utf-8'
                )

                if compile_result.returncode != 0:
                    return {
                        'status': 'Compile Error',
                        'output': '',
                        'error': compile_result.stderr,
                        'execution_time': 0,
                        'memory_used': 0
                    }

                # 执行编译后的程序
                start_time = time.time()
                result = subprocess.run(
                    [exe_file_path],
                    input=input_data,
                    capture_output=True,
                    text=True,
                    timeout=time_limit / 1000,
                    encoding='utf-8'
                )
                execution_time = int((time.time() - start_time) * 1000)

                if result.returncode == 0:
                    return {
                        'status': 'Success',
                        'output': result.stdout.strip(),
                        'error': result.stderr,
                        'execution_time': execution_time,
                        'memory_used': 0
                    }
                else:
                    return {
                        'status': 'Runtime Error',
                        'output': result.stdout,
                        'error': result.stderr,
                        'execution_time': execution_time,
                        'memory_used': 0
                    }

            finally:
                # 清理临时文件
                for file_path in [cpp_file_path, exe_file_path]:
                    if os.path.exists(file_path):
                        os.unlink(file_path)

        else:
            return {
                'status': 'Unsupported Language',
                'output': '',
                'error': f'不支持的编程语言: {language}',
                'execution_time': 0,
                'memory_used': 0
            }

    except subprocess.TimeoutExpired:
        return {
            'status': 'Time Limit Exceeded',
            'output': '',
            'error': '代码执行超时',
            'execution_time': time_limit,
            'memory_used': 0
        }
    except Exception as e:
        return {
            'status': 'System Error',
            'output': '',
            'error': f'执行错误: {str(e)}',
            'execution_time': 0,
            'memory_used': 0
        }


@app.route('/oj/problem/<int:problem_id>/answer')
@login_required
def oj_problem_answer(problem_id):
    """获取题目答案"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        # 获取题目答案
        c.execute("""
            SELECT python_answer, cpp_answer 
            FROM oj_problem 
            WHERE id = ?
        """, (problem_id,))

        result = c.fetchone()
        conn.close()

        if result:
            return jsonify({
                'success': True,
                'python_answer': result[0],
                'cpp_answer': result[1]
            })
        else:
            return jsonify({
                'success': False,
                'message': '题目不存在'
            })

    except Exception as e:
        conn.close()
        return jsonify({
            'success': False,
            'message': f'获取答案失败: {str(e)}'
        })


@app.route('/oj/submission/<int:submission_id>')
@login_required
def oj_submission_detail(submission_id):
    """OJ提交记录详情页"""
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    try:
        # 获取提交记录详情
        c.execute("""
            SELECT s.id, s.user_id, s.problem_id, s.code, s.language, s.status, 
                   s.output, s.execution_time, s.memory_used, s.submitted_at,
                   p.title, p.difficulty, u.username
            FROM oj_submission s
            JOIN oj_problem p ON s.problem_id = p.id
            JOIN users u ON s.user_id = u.id
            WHERE s.id = ? AND s.user_id = ?
        """, (submission_id, current_user.id))

        submission_row = c.fetchone()
        if not submission_row:
            flash('提交记录不存在或无权限访问')
            return redirect(url_for('oj_index'))

        submission = {
            'id': submission_row[0],
            'user_id': submission_row[1],
            'problem_id': submission_row[2],
            'code': submission_row[3],
            'language': submission_row[4],
            'status': submission_row[5],
            'output': submission_row[6],
            'execution_time': submission_row[7],
            'memory_used': submission_row[8],
            'submitted_at': submission_row[9],
            'problem_title': submission_row[10],
            'problem_difficulty': submission_row[11],
            'username': submission_row[12]
        }

        # 获取该题目的其他提交记录
        c.execute("""
            SELECT id, status, execution_time, submitted_at
            FROM oj_submission 
            WHERE user_id = ? AND problem_id = ? AND id != ?
            ORDER BY submitted_at DESC 
            LIMIT 5
        """, (current_user.id, submission['problem_id'], submission_id))

        other_submissions = []
        for row in c.fetchall():
            other_submissions.append({
                'id': row[0],
                'status': row[1],
                'execution_time': row[2],
                'submitted_at': row[3]
            })

        conn.close()
        return render_template('oj_submission.html',
                               submission=submission,
                               other_submissions=other_submissions)

    except Exception as e:
        conn.close()
        flash(f'获取提交记录失败: {str(e)}')
        return redirect(url_for('oj_index'))

@app.route('/api/oj/statistics', methods=['GET'])
@login_required
def get_oj_statistics():
    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()
    # 总题目数
    c.execute('SELECT COUNT(*) FROM oj_problem')
    total_problems = c.fetchone()[0]
    # 我的提交数
    c.execute('SELECT COUNT(*) FROM oj_submission WHERE user_id = ?', (current_user.id,))
    my_submissions = c.fetchone()[0]
    # 我的通过数
    c.execute('SELECT COUNT(*) FROM oj_submission WHERE user_id = ? AND status = "Accepted"', (current_user.id,))
    accepted_count = c.fetchone()[0]
    conn.close()
    pass_rate = round((accepted_count / my_submissions * 100), 1) if my_submissions > 0 else 0
    return jsonify({
        'success': True,
        'total_problems': total_problems,
        'my_submissions': my_submissions,
        'accepted_count': accepted_count,
        'pass_rate': pass_rate
    })



if __name__ == '__main__':
    
    if not os.path.exists('instance'):
        os.makedirs('instance')
    db_path = 'instance/users.db'
    # # 为方便开发，可以选择在启动时删除旧数据库
    # delete_db ()
    if not os.path.exists(db_path):  # 仅当数据库文件不存在时初始化
        init_db()
    else:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        # 检查核心表是否存在，例如 users
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users';")
        if not cursor.fetchone():
            conn.close()  # 关闭当前连接
            init_db()  # 重新初始化
        else:
            conn.close()

@app.route('/api/interview/save-conversation', methods=['POST'])
@login_required
def api_interview_save_conversation():
    """保存面试对话记录到数据库"""
    try:
        data = request.get_json()
        interview_id = data.get('interview_id')
        message_type = data.get('message_type')  # 'user' 或 'avatar'
        message_text = data.get('message_text')
        question_id = data.get('question_id', 'auto')  # 自动生成或指定问题ID
        
        if not (interview_id and message_type and message_text):
            return jsonify({'success': False, 'error': '缺少必要参数'}), 400
        
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证面试是否存在且属于当前用户
        c.execute('SELECT id FROM interviews WHERE id = ? AND user_id = ?', 
                 (interview_id, current_user.id))
        if not c.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': '面试不存在或无权限'}), 403
        
        if message_type == 'user':
            # 用户消息：创建新的问答记录
            if question_id == 'auto':
                # 自动生成question_id
                c.execute('SELECT MAX(CAST(question_id AS INTEGER)) FROM interview_answers WHERE interview_id = ?', 
                         (interview_id,))
                max_id = c.fetchone()[0]
                question_id = str((max_id or 0) + 1)
            
            # 插入用户问题（作为question_text）
            c.execute('''
                INSERT INTO interview_answers 
                (interview_id, question_id, question_text, answer_text) 
                VALUES (?, ?, ?, ?)
            ''', (interview_id, question_id, message_text, ''))
            
        elif message_type == 'avatar':
            # AI回复：更新最新记录的answer_text
            c.execute('''
                SELECT id FROM interview_answers 
                WHERE interview_id = ? AND (answer_text IS NULL OR answer_text = '')
                ORDER BY id DESC LIMIT 1
            ''', (interview_id,))
            
            latest_record = c.fetchone()
            if latest_record:
                # 更新现有记录的回答
                c.execute('''
                    UPDATE interview_answers 
                    SET answer_text = ? 
                    WHERE id = ?
                ''', (message_text, latest_record[0]))
            else:
                # 如果没有待回答的问题，创建新记录
                c.execute('SELECT MAX(CAST(question_id AS INTEGER)) FROM interview_answers WHERE interview_id = ?', 
                         (interview_id,))
                max_id = c.fetchone()[0]
                new_question_id = str((max_id or 0) + 1)
                
                c.execute('''
                    INSERT INTO interview_answers 
                    (interview_id, question_id, question_text, answer_text) 
                    VALUES (?, ?, ?, ?)
                ''', (interview_id, new_question_id, 'AI主动回复', message_text))
        
        conn.commit()
        conn.close()
        
        return jsonify({
            'success': True,
            'message': '对话记录保存成功',
            'question_id': question_id
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'保存对话记录失败: {str(e)}'}), 500


@app.route('/api/interview/get-conversation', methods=['GET'])
@login_required
def api_interview_get_conversation():
    """获取面试对话记录"""
    try:
        interview_id = request.args.get('interview_id')
        
        if not interview_id:
            return jsonify({'success': False, 'error': '缺少面试ID'}), 400
        
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证面试是否存在且属于当前用户
        c.execute('SELECT id FROM interviews WHERE id = ? AND user_id = ?', 
                 (interview_id, current_user.id))
        if not c.fetchone():
            conn.close()
            return jsonify({'success': False, 'error': '面试不存在或无权限'}), 403
        
        # 获取对话记录
        c.execute('''
            SELECT question_id, question_text, answer_text, created_at
            FROM interview_answers 
            WHERE interview_id = ? 
            ORDER BY CAST(question_id AS INTEGER)
        ''', (interview_id,))
        
        records = c.fetchall()
        conn.close()
        
        conversation = []
        for record in records:
            question_id, question_text, answer_text, created_at = record
            
            # 添加用户消息
            if question_text and question_text.strip():
                conversation.append({
                    'type': 'user',
                    'content': question_text,
                    'question_id': question_id,
                    'timestamp': created_at
                })
            
            # 添加AI回复
            if answer_text and answer_text.strip():
                conversation.append({
                    'type': 'avatar',
                    'content': answer_text,
                    'question_id': question_id,
                    'timestamp': created_at
                })
        
        return jsonify({
            'success': True,
            'conversation': conversation,
            'total_records': len(records)
        })
        
    except Exception as e:
        return jsonify({'success': False, 'error': f'获取对话记录失败: {str(e)}'}), 500






kg_api = KnowledgeGraphAPI("bolt://localhost:7687", "neo4j", "pxz084296", "test")

@app.route('/api/knowledge-graph')
def get_knowledge_graph():
    try:
        data = kg_api.get_graph_data()
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route('/api/training/questions/<node_name>')
def get_training_questions(node_name):
    try:
        questions = kg_api.get_node_training_questions(node_name)
        return jsonify({"questions": questions})
    except Exception as e:
        return jsonify({"error": str(e)}), 500        


if __name__ == '__main__':
    # 检查数据库是否存在，如果不存在则初始化
    db_path = 'instance/users.db'
    if not os.path.exists(db_path):
        init_db()
    else:
        # 检查数据库完整性
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        # 检查核心表是否存在，例如 users
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='users';")
        if not cursor.fetchone():
            conn.close()  # 关闭当前连接
            init_db()  # 重新初始化
        else:
            conn.close()

    # 启动邮件订阅调度器
    try:
        from email_subscription_manager import email_subscription_manager
        email_subscription_manager.start_scheduler()
        print("邮件订阅调度器已启动")
    except Exception as e:
        print(f"启动邮件订阅调度器失败: {str(e)}")

    app.run(debug=True)