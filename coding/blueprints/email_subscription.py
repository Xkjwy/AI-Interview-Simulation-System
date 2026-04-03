# -*- coding: utf-8 -*-
"""
邮件订阅功能蓝图
提供邮件订阅的完整API接口
"""

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
import re
import asyncio
import threading
from email_subscription_manager import email_subscription_manager

email_subscription_bp = Blueprint('email_subscription', __name__, url_prefix='/api/email-subscription')

@email_subscription_bp.route('/configs', methods=['GET'])
@login_required
def get_subscription_configs():
    """获取用户的邮件订阅配置"""
    try:
        result = email_subscription_manager.get_user_subscription_configs(current_user.id)
        return jsonify(result)
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取订阅配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/list', methods=['GET'])
@login_required
def list_subscription_configs():
    """获取用户的邮件订阅配置列表（前端兼容接口）"""
    try:
        result = email_subscription_manager.get_user_subscription_configs(current_user.id)
        return jsonify(result)
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取订阅配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/save', methods=['POST'])
@login_required
def save_subscription_config_api():
    """保存邮件订阅配置（前端兼容接口）"""
    return save_subscription_config()

@email_subscription_bp.route('/update', methods=['POST'])
@login_required
def update_subscription_config():
    """更新邮件订阅配置"""
    try:
        data = request.get_json()
        config_id = data.get('id')
        
        if not config_id:
            return jsonify({
                'success': False,
                'error': '配置ID不能为空'
            }), 400
        
        # 更新配置
        result = email_subscription_manager.update_subscription_config(
            user_id=current_user.id,
            config_id=config_id,
            job_title=data.get('job_title', '').strip(),
            email_address=data.get('email_address', '').strip(),
            frequency=data.get('frequency', 'weekly'),
            send_time=data.get('send_time', '09:00'),
            send_day=data.get('send_day', 1)
        )
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'message': '邮件订阅配置更新成功'
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '更新配置失败')
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'更新配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/get/<int:config_id>', methods=['GET'])
@login_required
def get_subscription_config(config_id):
    """获取单个邮件订阅配置"""
    try:
        result = email_subscription_manager.get_subscription_config(current_user.id, config_id)
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'config': result.get('config')
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '获取配置失败')
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/toggle', methods=['POST'])
@login_required
def toggle_subscription_config():
    """切换邮件订阅配置的启用状态"""
    try:
        data = request.get_json()
        config_id = data.get('id')
        is_active = data.get('is_active')
        
        if not config_id:
            return jsonify({
                'success': False,
                'error': '配置ID不能为空'
            }), 400
        
        result = email_subscription_manager.toggle_subscription_config(
            user_id=current_user.id,
            config_id=config_id,
            is_active=is_active
        )
        
        if result.get('success'):
            status_text = '启用' if is_active else '禁用'
            return jsonify({
                'success': True,
                'message': f'邮件订阅已{status_text}'
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '切换状态失败')
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'切换状态失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/delete/<int:config_id>', methods=['DELETE'])
@login_required
def delete_subscription_config_api(config_id):
    """删除邮件订阅配置（前端兼容接口）"""
    return delete_subscription_config(config_id)

@email_subscription_bp.route('/configs', methods=['POST'])
@login_required
def save_subscription_config():
    """保存或更新邮件订阅配置"""
    try:
        data = request.get_json()
        
        job_title = data.get('job_title', '').strip()
        email_address = data.get('email_address', '').strip()
        frequency = data.get('frequency', 'weekly')
        send_time = data.get('send_time', '09:00')
        send_day = data.get('send_day', 1)
        
        # 验证必填字段
        if not job_title:
            return jsonify({
                'success': False,
                'error': '岗位名称不能为空'
            }), 400
        
        if not email_address:
            return jsonify({
                'success': False,
                'error': '邮箱地址不能为空'
            }), 400
        
        # 验证邮箱格式
        email_pattern = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_pattern, email_address):
            return jsonify({
                'success': False,
                'error': '邮箱格式不正确'
            }), 400
        
        # 验证频率
        if frequency not in ['daily', 'weekly', 'monthly']:
            return jsonify({
                'success': False,
                'error': '发送频率无效'
            }), 400
        
        # 验证时间格式
        time_pattern = r'^([01]?[0-9]|2[0-3]):[0-5][0-9]$'
        if not re.match(time_pattern, send_time):
            return jsonify({
                'success': False,
                'error': '时间格式不正确，请使用HH:MM格式'
            }), 400
        
        # 验证发送日期
        if frequency == 'weekly' and (send_day < 1 or send_day > 7):
            return jsonify({
                'success': False,
                'error': '周几必须在1-7之间（1=周一，7=周日）'
            }), 400
        
        if frequency == 'monthly' and (send_day < 1 or send_day > 31):
            return jsonify({
                'success': False,
                'error': '月份日期必须在1-31之间'
            }), 400
        
        # 保存配置
        result = email_subscription_manager.save_subscription_config(
            user_id=current_user.id,
            job_title=job_title,
            email_address=email_address,
            frequency=frequency,
            send_time=send_time,
            send_day=send_day
        )
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'message': '邮件订阅配置保存成功',
                'config_id': result.get('config_id')
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '保存配置失败')
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'保存配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/configs/<int:config_id>', methods=['DELETE'])
@login_required
def delete_subscription_config(config_id):
    """删除邮件订阅配置"""
    try:
        result = email_subscription_manager.delete_subscription_config(current_user.id, config_id)
        
        if result.get('success'):
            return jsonify({
                'success': True,
                'message': '邮件订阅配置删除成功'
            })
        else:
            return jsonify({
                'success': False,
                'error': result.get('error', '删除配置失败')
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'删除配置失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/send-immediate', methods=['POST'])
@login_required
def send_immediate_email():
    """立即发送邮件（异步）"""
    try:
        data = request.get_json()
        
        job_title = data.get('job_title', '').strip()
        email_address = data.get('email_address', '').strip()
        
        # 验证必填字段
        if not job_title:
            return jsonify({
                'success': False,
                'error': '岗位名称不能为空'
            }), 400
        
        if not email_address:
            return jsonify({
                'success': False,
                'error': '邮箱地址不能为空'
            }), 400
        
        # 验证邮箱格式
        email_pattern = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_pattern, email_address):
            return jsonify({
                'success': False,
                'error': '邮箱格式不正确'
            }), 400
        
        # 在新线程中异步发送邮件
        def send_email_thread():
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    email_subscription_manager.send_email_async(email_address, job_title)
                )
                loop.close()
            except Exception as e:
                print(f"异步发送邮件失败: {str(e)}")
        
        threading.Thread(target=send_email_thread, daemon=True).start()
        
        return jsonify({
            'success': True,
            'message': '邮件正在后台发送，请稍后查收邮箱'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'发送邮件失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/test-config', methods=['POST'])
@login_required
def test_subscription_config():
    """测试邮件订阅配置（发送测试邮件）"""
    try:
        data = request.get_json()
        
        job_title = data.get('job_title', '').strip()
        email_address = data.get('email_address', '').strip()
        
        # 验证必填字段
        if not job_title:
            return jsonify({
                'success': False,
                'error': '岗位名称不能为空'
            }), 400
        
        if not email_address:
            return jsonify({
                'success': False,
                'error': '邮箱地址不能为空'
            }), 400
        
        # 验证邮箱格式
        email_pattern = r'^[^\s@]+@[^\s@]+\.[^\s@]+$'
        if not re.match(email_pattern, email_address):
            return jsonify({
                'success': False,
                'error': '邮箱格式不正确'
            }), 400
        
        # 在新线程中异步发送测试邮件
        def send_test_email_thread():
            try:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                result = loop.run_until_complete(
                    email_subscription_manager.send_email_async(email_address, job_title)
                )
                loop.close()
            except Exception as e:
                print(f"发送测试邮件失败: {str(e)}")
        
        threading.Thread(target=send_test_email_thread, daemon=True).start()
        
        return jsonify({
            'success': True,
            'message': '测试邮件正在发送，请查收邮箱以验证配置'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'发送测试邮件失败: {str(e)}'
        }), 500

@email_subscription_bp.route('/history', methods=['GET'])
@login_required
def get_email_history():
    """获取用户的邮件发送历史"""
    try:
        import sqlite3
        
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 获取分页参数
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 20, type=int)
        offset = (page - 1) * per_page
        
        # 查询邮件发送历史
        c.execute('''
            SELECT es.email, es.job_title, es.frequency, es.sent_at, es.status,
                   esc.send_time, esc.send_day
            FROM email_subscriptions es
            LEFT JOIN email_subscription_configs esc ON es.config_id = esc.id
            WHERE es.user_id = ? OR es.user_id IS NULL
            ORDER BY es.sent_at DESC
            LIMIT ? OFFSET ?
        ''', (current_user.id, per_page, offset))
        
        history = []
        for row in c.fetchall():
            history.append({
                'email': row[0],
                'job_title': row[1],
                'frequency': row[2],
                'sent_at': row[3],
                'status': row[4],
                'send_time': row[5],
                'send_day': row[6]
            })
        
        # 获取总数
        c.execute('''
            SELECT COUNT(*) FROM email_subscriptions
            WHERE user_id = ? OR user_id IS NULL
        ''', (current_user.id,))
        
        total = c.fetchone()[0]
        
        conn.close()
        
        return jsonify({
            'success': True,
            'data': {
                'history': history,
                'pagination': {
                    'page': page,
                    'per_page': per_page,
                    'total': total,
                    'pages': (total + per_page - 1) // per_page
                }
            }
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'获取邮件历史失败: {str(e)}'
        }), 500