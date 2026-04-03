from flask import Blueprint, request, jsonify, current_app, Response
from flask_login import login_required, current_user
import sys
import os
import sqlite3
import json
import threading
import uuid
from datetime import datetime
import requests
import time
import tempfile
from reportlab.lib.pagesizes import A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
import os

# 添加项目根目录到Python路径
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from spark import get_from_web, get_study, get_message
from email_service import email_service

# 创建基础API蓝图
base_api_bp = Blueprint('base_api', __name__, url_prefix='/api')

# 任务状态管理
task_status = {}
task_lock = threading.Lock()

def async_generate_learning_path(task_id, job_id, user_id, analysis_content):
    """异步生成学习路径的函数"""
    try:
        with task_lock:
            task_status[task_id] = {
                'status': 'running',
                'progress': 0,
                'message': '正在生成个性化学习路径...',
                'result': None,
                'error': None
            }
        
        # 更新进度
        with task_lock:
            task_status[task_id]['progress'] = 30
            task_status[task_id]['message'] = '正在分析面试数据...'
        
        # 调用get_study函数获取学习路径
        study_result = get_study(analysis_content)
        
        with task_lock:
            task_status[task_id]['progress'] = 80
            task_status[task_id]['message'] = '正在保存学习路径...'
        
        if not study_result.get('success'):
            with task_lock:
                task_status[task_id] = {
                    'status': 'failed',
                    'progress': 100,
                    'message': '生成学习路径失败',
                    'result': None,
                    'error': study_result.get("error", "未知错误")
                }
            return
        
        # 保存学习路径到数据库
        learning_path = study_result.get('output', '')
        current_time = datetime.now().isoformat()
        
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('UPDATE jobs SET learning_path = ?, learning_path_updated_at = ? WHERE id = ? AND user_id = ?',
                 (learning_path, current_time, job_id, user_id))
        conn.commit()
        conn.close()
        
        # 任务完成
        with task_lock:
            task_status[task_id] = {
                'status': 'completed',
                'progress': 100,
                'message': '学习路径生成完成',
                'result': {
                    'learning_path': learning_path,
                    'updated_at': current_time
                },
                'error': None
            }
            
    except Exception as e:
        with task_lock:
            task_status[task_id] = {
                'status': 'failed',
                'progress': 100,
                'message': '生成学习路径时发生错误',
                'result': None,
                'error': str(e)
            }

def async_refresh_learning_path(task_id, job_id, user_id, analysis_content):
    """异步刷新学习路径的辅助函数"""
    try:
        # 初始化任务状态
        with task_lock:
            task_status[task_id] = {
                'status': 'running',
                'progress': 0,
                'message': '正在刷新学习路径...',
                'result': None,
                'error': None
            }
        
        # 更新进度：开始调用API
        with task_lock:
            task_status[task_id]['progress'] = 30
            task_status[task_id]['message'] = '正在调用AI服务刷新学习路径...'
        
        # 调用get_study函数获取学习路径
        study_result = get_study(analysis_content)
        
        # 检查API调用是否成功
        if not study_result.get('success', False):
            raise Exception(f"学习路径生成失败: {study_result.get('error', '未知错误')}")
        
        learning_path = study_result.get('output', '')
        if not learning_path:
            raise Exception("学习路径内容为空")
        
        # 更新进度：API调用完成
        with task_lock:
            task_status[task_id]['progress'] = 70
            task_status[task_id]['message'] = '正在保存刷新后的学习路径...'
        
        # 保存到数据库
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        c.execute('UPDATE jobs SET learning_path = ?, learning_path_updated_at = ? WHERE id = ? AND user_id = ?',
                 (learning_path, current_time, job_id, user_id))
        conn.commit()
        conn.close()
        
        # 任务完成
        with task_lock:
            task_status[task_id] = {
                'status': 'completed',
                'progress': 100,
                'message': '学习路径刷新完成',
                'result': {
                    'learning_path': learning_path,
                    'updated_at': current_time
                },
                'error': None
            }
            
    except Exception as e:
        with task_lock:
            task_status[task_id] = {
                'status': 'failed',
                'progress': 100,
                'message': '刷新学习路径时发生错误',
                'result': None,
                'error': str(e)
            }

@base_api_bp.route('/industry-news', methods=['POST'])
def get_industry_news():
    """获取行业咨询信息"""
    try:
        data = request.get_json()
        job_name = data.get('job_name', '')
        
        if not job_name:
            return jsonify({
                'success': False,
                'error': '岗位名称不能为空',
                'data': []
            }), 400
        
        # 调用spark.py中的get_from_web函数
        result = get_from_web(job_name)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取行业咨询失败: {str(e)}',
            'data': []
        }), 500


@base_api_bp.route('/learning-path/<int:job_id>', methods=['GET'])
@login_required
def get_learning_path(job_id):
    """获取个性化学习路径"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证岗位是否属于当前用户
        c.execute('SELECT id, title, description, learning_path, learning_path_updated_at FROM jobs WHERE id = ? AND user_id = ?', 
                 (job_id, current_user.id))
        job = c.fetchone()
        
        if not job:
            return jsonify({
                'success': False,
                'error': '岗位不存在或无权限访问'
            }), 404
        
        # 检查是否已完成面试
        c.execute('SELECT COUNT(*) FROM interviews WHERE job_id = ? AND user_id = ? AND status = "completed"', 
                 (job_id, current_user.id))
        interview_count = c.fetchone()[0]
        
        if interview_count == 0:
            return jsonify({
                'success': False,
                'error': 'need_interview',
                'message': '请先完成面试后再获取个性化学习路径'
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'job_title': job[1],
                'job_description': job[2],
                'learning_path': job[3],
                'updated_at': job[4],
                'has_learning_path': job[3] is not None and job[3].strip() != ''
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取学习路径失败: {str(e)}'
        }), 500


@base_api_bp.route('/learning-path/<int:job_id>/generate', methods=['POST'])
@login_required
def generate_learning_path(job_id):
    """异步生成个性化学习路径"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证岗位是否属于当前用户
        c.execute('SELECT id, title, description FROM jobs WHERE id = ? AND user_id = ?', 
                 (job_id, current_user.id))
        job = c.fetchone()
        
        if not job:
            return jsonify({
                'success': False,
                'error': '岗位不存在或无权限访问'
            }), 404
        
        # 检查是否已完成面试
        c.execute('''SELECT feat_evaluation FROM interviews 
                    WHERE job_id = ? AND user_id = ? AND status = "completed" 
                    ORDER BY end_time DESC LIMIT 1''', 
                 (job_id, current_user.id))
        interview_result = c.fetchone()
        
        if not interview_result:
            return jsonify({
                'success': False,
                'error': 'need_interview',
                'message': '请先完成面试后再获取个性化学习路径'
            })
        
        # 构建分析内容
        analysis_content = f"""
岗位信息：
- 岗位名称：{job[1]}
- 岗位描述：{job[2]}

面试分析报告：
{interview_result[0] if interview_result[0] else '暂无详细分析报告'}
"""
        
        conn.close()
        
        # 生成任务ID
        task_id = str(uuid.uuid4())
        
        # 启动异步任务
        thread = threading.Thread(
            target=async_generate_learning_path,
            args=(task_id, job_id, current_user.id, analysis_content)
        )
        thread.daemon = True
        thread.start()
        
        return jsonify({
            'success': True,
            'task_id': task_id,
            'message': '学习路径生成任务已启动'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'启动学习路径生成任务失败: {str(e)}'
        }), 500


@base_api_bp.route('/learning-path/task/<task_id>/status', methods=['GET'])
@login_required
def get_task_status(task_id):
    """获取任务状态"""
    try:
        with task_lock:
            if task_id not in task_status:
                return jsonify({
                    'success': False,
                    'error': '任务不存在'
                }), 404
            
            status_info = task_status[task_id].copy()
        
        return jsonify({
            'success': True,
            'data': status_info
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取任务状态失败: {str(e)}'
        }), 500


@base_api_bp.route('/learning-path/<int:job_id>/refresh', methods=['POST'])
@login_required
def refresh_learning_path(job_id):
    """异步刷新个性化学习路径"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 验证岗位是否属于当前用户
        c.execute('SELECT id, title, description FROM jobs WHERE id = ? AND user_id = ?', 
                 (job_id, current_user.id))
        job = c.fetchone()
        
        if not job:
            return jsonify({
                'success': False,
                'error': '岗位不存在或无权限访问'
            }), 404
        
        # 检查是否已完成面试
        c.execute('''SELECT evaluation_data FROM interviews 
                    WHERE job_id = ? AND user_id = ? AND status = "completed" 
                    ORDER BY end_time DESC LIMIT 1''', 
                 (job_id, current_user.id))
        interview_result = c.fetchone()
        
        if not interview_result:
            return jsonify({
                'success': False,
                'error': 'need_interview',
                'message': '请先完成面试后再获取个性化学习路径'
            })
        print(interview_result[0])
        # 构建分析内容
        analysis_content = f"""
岗位信息：
- 岗位名称：{job[1]}
面试分析报告：
{interview_result[0] if interview_result[0] else '暂无详细分析报告'}
"""
        print(analysis_content)
        
        conn.close()
        
        # 生成任务ID
        task_id = str(uuid.uuid4())
        
        # 启动异步刷新任务
        thread = threading.Thread(
            target=async_refresh_learning_path,
            args=(task_id, job_id, current_user.id, analysis_content)
        )
        thread.daemon = True
        thread.start()
        
        return jsonify({
            'success': True,
            'task_id': task_id,
            'message': '学习路径刷新任务已启动'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'启动学习路径刷新任务失败: {str(e)}'
        }), 500


@base_api_bp.route('/coze-chat', methods=['POST'])
def coze_chat_api():
    """Coze聊天API接口"""
    try:
        data = request.get_json()
        message = data.get('message', '')
        
        if not message:
            return jsonify({
                'success': False,
                'error': '消息内容不能为空'
            }), 400
        
        # 导入doubao模块并调用reply函数
        from doubao import reply
        
        # 调用Coze API获取回复
        response_text = reply(message)
        
        return jsonify({
            'success': True,
            'reply': response_text
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Coze API调用失败: {str(e)}'
        }), 500


@base_api_bp.route('/ai-assistant', methods=['POST'])
def ai_assistant_api():
    """AI助手API接口，支持流式输出"""
    try:
        data = request.get_json()
        message = data.get('message', '')
        stream = data.get('stream', True)
        
        if not message:
            return jsonify({
                'success': False,
                'error': '消息内容不能为空'
            }), 400
        
        # API配置
        API_KEY = "e4ee2f6cbf881a6ad8102631ffc457c6"
        API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
        
        url = "https://xingchen-api.xf-yun.com/workflow/v1/chat/completions"
        
        headers = {
            "Content-Type": "application/json",
            "Accept": "text/event-stream",
            "Authorization": f"Bearer {API_KEY}:{API_SECRET}",
        }

        request_data = {
            "flow_id": "7358544087606939650",
            "uid": "123",
            "parameters": {"AGENT_USER_INPUT": f"{message}"},
            "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
            "stream": stream,
        }
        
        if stream:
            # 流式输出
            def generate():
                try:
                    response = requests.post(url, headers=headers, json=request_data, stream=True, timeout=120)
                    response.encoding = "utf-8"
                    
                    for line in response.iter_lines(decode_unicode=True):
                        if line:
                            # 处理SSE格式
                            if line.startswith('data: '):
                                line = line[6:]  # 移除 'data: ' 前缀
                            
                            # 检查是否是结束标记
                            if line.strip() == '[DONE]':
                                yield f"data: [DONE]\n\n"
                                break
                            
                            # 尝试解析JSON
                            try:
                                # 验证是否为有效JSON
                                json.loads(line)
                                yield f"data: {line}\n\n"
                            except json.JSONDecodeError as e:
                                # 记录JSON解析错误的详细信息
                                print(f"流式响应JSON解析错误: {e}, 原始数据: {line}")
                                
                                # 如果不是有效JSON，尝试包装为错误消息
                                if line.strip():  # 只有非空行才处理
                                    error_response = {
                                        "error": "数据格式错误",
                                        "type": "parse_error",
                                        "raw_data": line[:100]  # 只记录前100个字符避免过长
                                    }
                                    yield f"data: {json.dumps(error_response)}\n\n"
                                continue
                                
                except Exception as e:
                    error_data = {
                        "error": str(e),
                        "type": "stream_error"
                    }
                    yield f"data: {json.dumps(error_data)}\n\n"
            
            return Response(generate(), mimetype='text/event-stream', headers={
                'Cache-Control': 'no-cache',
                'Connection': 'keep-alive',
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'POST'
            })
        else:
            # 非流式输出
            response = requests.post(url, headers=headers, json=request_data, timeout=120)
            response_data = response.json()
            
            return jsonify({
                'success': True,
                'data': response_data
            })
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'AI助手调用失败: {str(e)}'
        }), 500


def generate_news_pdf(news_data, job_title):
    """生成行业资讯PDF报告"""
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        
        # 创建PDF保存目录
        pdf_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'generated_pdfs')
        if not os.path.exists(pdf_dir):
            os.makedirs(pdf_dir)
        
        # 生成PDF文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_job_title = "".join(c for c in job_title if c.isalnum() or c in (' ', '-', '_')).rstrip()
        pdf_filename = f"industry_news_{safe_job_title}_{timestamp}.pdf"
        pdf_path = os.path.join(pdf_dir, pdf_filename)
        
        # 注册中文字体（使用系统默认字体）
        try:
            # 尝试注册中文字体
            pdfmetrics.registerFont(TTFont('SimSun', 'C:/Windows/Fonts/simsun.ttc'))
            chinese_font = 'SimSun'
        except:
            try:
                # 备选字体
                pdfmetrics.registerFont(TTFont('SimHei', 'C:/Windows/Fonts/simhei.ttf'))
                chinese_font = 'SimHei'
            except:
                # 如果都失败，使用默认字体
                chinese_font = 'Helvetica'
        
        # 创建PDF文档
        doc = SimpleDocTemplate(pdf_path, pagesize=A4)
        
        # 获取样式
        styles = getSampleStyleSheet()
        
        # 创建自定义样式
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            spaceAfter=30,
            alignment=1,  # 居中
            textColor='blue',
            fontName=chinese_font
        )
        
        subtitle_style = ParagraphStyle(
            'CustomSubtitle',
            parent=styles['Normal'],
            fontSize=12,
            spaceAfter=20,
            alignment=1,  # 居中
            textColor='gray',
            fontName=chinese_font
        )
        
        news_title_style = ParagraphStyle(
            'NewsTitle',
            parent=styles['Heading2'],
            fontSize=16,
            spaceAfter=10,
            textColor='black',
            fontName=chinese_font
        )
        
        news_content_style = ParagraphStyle(
            'NewsContent',
            parent=styles['Normal'],
            fontSize=12,
            spaceAfter=20,
            leftIndent=20,
            fontName=chinese_font
        )
        
        # 构建PDF内容
        story = []
        
        # 标题
        story.append(Paragraph(f"{job_title} - 行业资讯报告", title_style))
        story.append(Spacer(1, 12))
        
        # 副标题
        current_time = datetime.now().strftime('%Y年%m月%d日 %H:%M')
        story.append(Paragraph(f"生成时间: {current_time}", subtitle_style))
        story.append(Spacer(1, 24))
        
        # 新闻内容处理
        if isinstance(news_data, list):
            # 如果是列表，检查是否是API返回的格式
            news_items = []
            for i, item in enumerate(news_data):
                if isinstance(item, dict):
                    # API返回的格式：{'name': '', 'summary': '', 'url': ''}
                    if 'name' in item and 'summary' in item:
                        news_items.append({
                            'title': item.get('name', f'资讯 {i+1}'),
                            'content': item.get('summary', ''),
                            'url': item.get('url', '')
                        })
                    # 其他字典格式
                    elif 'title' in item and 'content' in item:
                        news_items.append(item)
                    else:
                        news_items.append({
                            'title': f'资讯 {i+1}',
                            'content': str(item)
                        })
                else:
                    news_items.append({
                        'title': f'资讯 {i+1}',
                        'content': str(item)
                    })
        elif isinstance(news_data, str):
            # 如果是字符串，尝试解析为段落
            paragraphs = news_data.split('\n\n')
            news_items = []
            for i, paragraph in enumerate(paragraphs):
                if paragraph.strip():
                    news_items.append({
                        'title': f'资讯要点 {i+1}',
                        'content': paragraph.strip()
                    })
            if not news_items:
                news_items = [{'title': '行业资讯', 'content': news_data}]
        else:
            news_items = [{'title': '行业资讯', 'content': str(news_data)}]
        
        for i, item in enumerate(news_items, 1):
            # 新闻标题
            title = item.get('title', '行业资讯')
            story.append(Paragraph(f"{i}. {title}", news_title_style))
            
            # 新闻内容
            content = item.get('content', '')
            # 清理内容中的HTML标签（简单处理）
            import re
            content = re.sub(r'<[^>]+>', '', content)
            
            # 确保内容不为空
            if not content.strip():
                content = "暂无详细内容"
            
            story.append(Paragraph(content, news_content_style))
            
            # 如果有URL，添加链接信息
            url = item.get('url', '')
            if url:
                url_style = ParagraphStyle(
                    'URLStyle',
                    parent=styles['Normal'],
                    fontSize=10,
                    spaceAfter=10,
                    leftIndent=20,
                    textColor='blue',
                    fontName=chinese_font
                )
                story.append(Paragraph(f"来源链接: {url}", url_style))
            
            story.append(Spacer(1, 12))
        
        # 页脚
        story.append(Spacer(1, 24))
        story.append(Paragraph("本报告由AI智能生成，仅供参考", subtitle_style))
        story.append(Paragraph("Generated by AI Assistant - For Reference Only", subtitle_style))
        
        # 生成PDF
        doc.build(story)
        
        print(f"PDF文件已生成: {pdf_path}")
        return pdf_path
        
    except Exception as e:
        print(f"PDF生成错误: {str(e)}")
        return None





def generate_markdown_pdf(markdown_content, job_title):
    """将Markdown格式的资讯内容转换为PDF"""
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from reportlab.lib.colors import HexColor
        import re
        
        # 创建PDF保存目录
        pdf_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'static', 'generated_pdfs')
        if not os.path.exists(pdf_dir):
            os.makedirs(pdf_dir)
        
        # 生成PDF文件名
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        safe_job_title = re.sub(r'[^\w\s-]', '', job_title).strip()
        pdf_filename = f"markdown_news_{safe_job_title}_{timestamp}.pdf"
        pdf_path = os.path.join(pdf_dir, pdf_filename)
        
        # 创建PDF文档
        doc = SimpleDocTemplate(pdf_path, pagesize=A4)
        story = []
        styles = getSampleStyleSheet()
        
        # 注册中文字体
        chinese_font = 'SimSun'
        try:
            # 尝试注册系统中的中文字体
            font_paths = [
                'C:/Windows/Fonts/simsun.ttc',
                'C:/Windows/Fonts/simhei.ttf',
                '/System/Library/Fonts/PingFang.ttc',
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
            ]
            
            for font_path in font_paths:
                if os.path.exists(font_path):
                    pdfmetrics.registerFont(TTFont(chinese_font, font_path))
                    break
            else:
                chinese_font = 'Helvetica'  # 回退到默认字体
        except:
            chinese_font = 'Helvetica'
        
        # 定义样式
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=18,
            spaceAfter=20,
            alignment=1,  # 居中
            fontName=chinese_font,
            textColor=HexColor('#2c3e50')
        )
        
        heading_style = ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=14,
            spaceAfter=12,
            spaceBefore=12,
            fontName=chinese_font,
            textColor=HexColor('#34495e')
        )
        
        content_style = ParagraphStyle(
            'CustomContent',
            parent=styles['Normal'],
            fontSize=10,
            spaceAfter=8,
            leftIndent=10,
            fontName=chinese_font,
            textColor=HexColor('#2c3e50')
        )
        
        # 解析Markdown内容
        lines = markdown_content.split('\n')
        current_section = ""
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # 处理标题
            if line.startswith('# '):
                title_text = re.sub(r'[#*`<>]', '', line).strip()
                story.append(Paragraph(title_text, title_style))
                story.append(Spacer(1, 12))
                
            elif line.startswith('## '):
                heading_text = re.sub(r'[#*`<>]', '', line).strip()
                story.append(Paragraph(heading_text, heading_style))
                
            elif line.startswith('### '):
                subheading_text = re.sub(r'[#*`<>]', '', line).strip()
                subheading_style = ParagraphStyle(
                    'SubHeading',
                    parent=content_style,
                    fontSize=12,
                    spaceAfter=8,
                    spaceBefore=8,
                    fontName=chinese_font,
                    textColor=HexColor('#2980b9')
                )
                story.append(Paragraph(subheading_text, subheading_style))
                
            # 处理链接
            elif 'http' in line and ('点击查看详情' in line or '原文链接' in line):
                link_text = re.sub(r'[*`<>-]', '', line).strip()
                link_style = ParagraphStyle(
                    'LinkStyle',
                    parent=content_style,
                    fontSize=9,
                    textColor=HexColor('#3498db'),
                    fontName=chinese_font
                )
                story.append(Paragraph(link_text, link_style))
                
            # 处理普通内容
            elif line and not line.startswith(('<', '>', '!', '|', '-')):
                # 清理特殊字符
                clean_text = re.sub(r'[*`<>]', '', line)
                clean_text = re.sub(r'\[.*?\]\(.*?\)', '', clean_text)  # 移除markdown链接
                clean_text = clean_text.strip()
                
                if clean_text and len(clean_text) > 3:
                    story.append(Paragraph(clean_text, content_style))
        
        # 添加页脚
        story.append(Spacer(1, 30))
        footer_style = ParagraphStyle(
            'Footer',
            parent=styles['Normal'],
            fontSize=8,
            alignment=1,
            fontName=chinese_font,
            textColor=HexColor('#7f8c8d')
        )
        story.append(Paragraph("本报告由AI智能生成，仅供参考", footer_style))
        story.append(Paragraph(f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", footer_style))
        
        # 生成PDF
        doc.build(story)
        
        print(f"Markdown PDF文件已生成: {pdf_path}")
        return pdf_path
        
    except Exception as e:
        print(f"Markdown PDF生成错误: {str(e)}")
        return None


@base_api_bp.route('/send-industry-news-email', methods=['POST'])
def send_industry_news_email():
    """发送行业资讯邮件API"""
    try:
        data = request.get_json()
        job_title = data.get('job_title', '')
        email = data.get('email', '')
        frequency = data.get('frequency', 'immediate')
        
        if not job_title:
            return jsonify({
                'success': False,
                'error': '岗位名称不能为空'
            }), 400
            
        if not email:
            return jsonify({
                'success': False,
                'error': '邮箱地址不能为空'
            }), 400
        
        # 验证邮箱格式
        import re
        email_pattern = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_pattern, email):
            return jsonify({
                'success': False,
                'error': '邮箱格式不正确'
            }), 400
        
        # 调用get_message函数获取行业资讯内容
        print(f"正在获取 {job_title} 的行业资讯...")
        message_result = get_message(job_title)
        
        if not message_result.get('success'):
            return jsonify({
                'success': False,
                'error': f'获取行业资讯失败: {message_result.get("error", "未知错误")}'
            }), 500
        
        markdown_content = message_result.get('content', '')
        if not markdown_content:
            return jsonify({
                'success': False,
                'error': '获取到的资讯内容为空'
            }), 500
        
        # 发送邮件
        print(f"正在发送邮件到: {email}")
        email_result = email_service.send_industry_news_email(
            recipient_email=email,
            job_title=job_title,
            markdown_content=markdown_content
        )
        
        if email_result.get('success'):
            # 如果是登录用户，可以记录邮件发送历史
            if hasattr(current_user, 'id') and current_user.is_authenticated:
                try:
                    conn = sqlite3.connect('instance/users.db')
                    c = conn.cursor()
                    
                    # 创建邮件发送记录表（如果不存在）
                    c.execute('''
                        CREATE TABLE IF NOT EXISTS email_subscriptions (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            user_id INTEGER,
                            email TEXT NOT NULL,
                            job_title TEXT NOT NULL,
                            frequency TEXT DEFAULT 'immediate',
                            sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                            status TEXT DEFAULT 'sent'
                        )
                    ''')
                    
                    # 插入发送记录
                    c.execute('''
                        INSERT INTO email_subscriptions (user_id, email, job_title, frequency, status)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (current_user.id, email, job_title, frequency, 'sent'))
                    
                    conn.commit()
                    conn.close()
                except Exception as db_error:
                    print(f"数据库记录错误: {str(db_error)}")
                    # 不影响邮件发送结果
            
            return jsonify({
                'success': True,
                'message': '邮件发送成功！请查收您的邮箱。'
            })
        else:
            return jsonify({
                'success': False,
                'error': email_result.get('message', '邮件发送失败')
            }), 500
            
    except Exception as e:
        print(f"发送邮件API错误: {str(e)}")
        return jsonify({
            'success': False,
            'error': f'服务器错误: {str(e)}'
        }), 500


@base_api_bp.route('/email-subscriptions', methods=['GET'])
@login_required
def get_email_subscriptions():
    """获取用户的邮件订阅历史"""
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        c.execute('''
            SELECT email, job_title, frequency, sent_at, status
            FROM email_subscriptions
            WHERE user_id = ?
            ORDER BY sent_at DESC
            LIMIT 50
        ''', (current_user.id,))
        
        subscriptions = []
        for row in c.fetchall():
            subscriptions.append({
                'email': row[0],
                'job_title': row[1],
                'frequency': row[2],
                'sent_at': row[3],
                'status': row[4]
            })
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': subscriptions
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取订阅历史失败: {str(e)}'
        }), 500


