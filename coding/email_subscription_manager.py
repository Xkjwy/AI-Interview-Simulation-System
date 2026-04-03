# -*- coding: utf-8 -*-
"""
邮件订阅管理模块
支持用户自定义发送时间、异步发送等功能
"""

import sqlite3
import asyncio
import threading
import schedule
import time
from datetime import datetime, timedelta
from email_service import EmailService
from blueprints.base_api import get_message
import logging

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EmailSubscriptionManager:
    def __init__(self):
        self.email_service = EmailService()
        self.scheduler_running = False
        self.scheduler_thread = None
        
    def get_user_subscription_configs(self, user_id):
        """获取用户的邮件订阅配置"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            c.execute('''
                SELECT id, job_title, email_address, frequency, send_time, send_day, is_active, created_at, updated_at
                FROM email_subscription_configs
                WHERE user_id = ?
                ORDER BY created_at DESC
            ''', (user_id,))
            
            configs = []
            for row in c.fetchall():
                configs.append({
                    'id': row[0],
                    'job_title': row[1],
                    'email': row[2],  # 前端期望的字段名
                    'email_address': row[2],  # 保持兼容性
                    'frequency': row[3],
                    'send_time': row[4],
                    'send_day': row[5],
                    'send_date': row[5],  # 前端期望的字段名
                    'is_active': bool(row[6]),
                    'created_at': row[7],
                    'updated_at': row[8]
                })
            
            conn.close()
            return {'success': True, 'configs': configs}  # 前端期望的字段名
            
        except Exception as e:
            logger.error(f"获取用户订阅配置失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def save_subscription_config(self, user_id, job_title, email_address, frequency='weekly', send_time='09:00', send_day=1):
        """保存或更新用户的邮件订阅配置"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            # 检查是否已存在相同的配置
            c.execute('''
                SELECT id FROM email_subscription_configs
                WHERE user_id = ? AND job_title = ? AND email_address = ? AND is_active = 1
            ''', (user_id, job_title, email_address))
            
            existing = c.fetchone()
            
            if existing:
                # 更新现有配置
                c.execute('''
                    UPDATE email_subscription_configs
                    SET frequency = ?, send_time = ?, send_day = ?, updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                ''', (frequency, send_time, send_day, existing[0]))
                config_id = existing[0]
            else:
                # 创建新配置
                c.execute('''
                    INSERT INTO email_subscription_configs 
                    (user_id, job_title, email_address, frequency, send_time, send_day, is_active)
                    VALUES (?, ?, ?, ?, ?, ?, 1)
                ''', (user_id, job_title, email_address, frequency, send_time, send_day))
                config_id = c.lastrowid
            
            conn.commit()
            conn.close()
            
            logger.info(f"保存邮件订阅配置成功: user_id={user_id}, job_title={job_title}")
            return {'success': True, 'config_id': config_id}
            
        except Exception as e:
            logger.error(f"保存邮件订阅配置失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def delete_subscription_config(self, user_id, config_id):
        """删除用户的邮件订阅配置"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            c.execute('''
                UPDATE email_subscription_configs
                SET is_active = 0, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            ''', (config_id, user_id))
            
            conn.commit()
            conn.close()
            
            logger.info(f"删除邮件订阅配置成功: config_id={config_id}")
            return {'success': True}
            
        except Exception as e:
            logger.error(f"删除邮件订阅配置失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def update_subscription_config(self, user_id, config_id, job_title, email_address, frequency='weekly', send_time='09:00', send_day=1):
        """更新用户的邮件订阅配置"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            # 验证配置是否属于该用户
            c.execute('SELECT id FROM email_subscription_configs WHERE id = ? AND user_id = ?', (config_id, user_id))
            if not c.fetchone():
                return {'success': False, 'error': '配置不存在或无权限'}
            
            # 更新配置
            c.execute('''
                UPDATE email_subscription_configs
                SET job_title = ?, email_address = ?, frequency = ?, send_time = ?, send_day = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            ''', (job_title, email_address, frequency, send_time, send_day, config_id, user_id))
            
            conn.commit()
            conn.close()
            
            logger.info(f"更新邮件订阅配置成功: config_id={config_id}")
            return {'success': True}
            
        except Exception as e:
            logger.error(f"更新邮件订阅配置失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def get_subscription_config(self, user_id, config_id):
        """获取单个邮件订阅配置"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            c.execute('''
                SELECT id, job_title, email_address, frequency, send_time, send_day, is_active, created_at, updated_at
                FROM email_subscription_configs
                WHERE id = ? AND user_id = ?
            ''', (config_id, user_id))
            
            row = c.fetchone()
            conn.close()
            
            if row:
                config = {
                    'id': row[0],
                    'job_title': row[1],
                    'email_address': row[2],
                    'frequency': row[3],
                    'send_time': row[4],
                    'send_day': row[5],
                    'is_active': row[6],
                    'created_at': row[7],
                    'updated_at': row[8]
                }
                return {'success': True, 'config': config}
            else:
                return {'success': False, 'error': '配置不存在'}
            
        except Exception as e:
            logger.error(f"获取邮件订阅配置失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def toggle_subscription_config(self, user_id, config_id, is_active):
        """切换邮件订阅配置的启用状态"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            # 验证配置是否属于该用户
            c.execute('SELECT id FROM email_subscription_configs WHERE id = ? AND user_id = ?', (config_id, user_id))
            if not c.fetchone():
                return {'success': False, 'error': '配置不存在或无权限'}
            
            # 更新状态
            c.execute('''
                UPDATE email_subscription_configs
                SET is_active = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND user_id = ?
            ''', (is_active, config_id, user_id))
            
            conn.commit()
            conn.close()
            
            status_text = '启用' if is_active else '禁用'
            logger.info(f"切换邮件订阅配置状态成功: config_id={config_id}, status={status_text}")
            return {'success': True}
            
        except Exception as e:
            logger.error(f"切换邮件订阅配置状态失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    async def send_email_async(self, recipient_email, job_title, config_id=None):
        """异步发送邮件"""
        try:
            # 获取行业资讯内容
            message_result = get_message(job_title)
            
            if not message_result.get('success'):
                logger.error(f"获取行业资讯失败: {message_result.get('error')}")
                return {'success': False, 'error': '获取行业资讯失败'}
            
            markdown_content = message_result.get('content', '')
            if not markdown_content:
                logger.error("获取到的资讯内容为空")
                return {'success': False, 'error': '获取到的资讯内容为空'}
            
            # 发送邮件
            email_result = self.email_service.send_industry_news_email(
                recipient_email=recipient_email,
                job_title=job_title,
                markdown_content=markdown_content
            )
            
            # 记录发送历史
            if email_result.get('success'):
                self._record_email_sent(recipient_email, job_title, 'scheduled', config_id)
                logger.info(f"异步邮件发送成功: {recipient_email}")
            else:
                logger.error(f"异步邮件发送失败: {email_result.get('message')}")
            
            return email_result
            
        except Exception as e:
            logger.error(f"异步发送邮件失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def send_email_sync(self, recipient_email, job_title, config_id=None):
        """同步发送邮件（用于定时任务）"""
        try:
            # 在新的事件循环中运行异步函数
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self.send_email_async(recipient_email, job_title, config_id))
            loop.close()
            return result
        except Exception as e:
            logger.error(f"同步发送邮件失败: {str(e)}")
            return {'success': False, 'error': str(e)}
    
    def _record_email_sent(self, email, job_title, frequency, config_id=None):
        """记录邮件发送历史"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            # 获取用户ID（如果有config_id的话）
            user_id = None
            if config_id:
                c.execute('SELECT user_id FROM email_subscription_configs WHERE id = ?', (config_id,))
                result = c.fetchone()
                if result:
                    user_id = result[0]
            
            c.execute('''
                INSERT INTO email_subscriptions (user_id, email, job_title, frequency, status, config_id)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (user_id, email, job_title, frequency, 'sent', config_id))
            
            conn.commit()
            conn.close()
            
        except Exception as e:
            logger.error(f"记录邮件发送历史失败: {str(e)}")
    
    def get_pending_emails(self):
        """获取需要发送的邮件列表"""
        try:
            conn = sqlite3.connect('instance/users.db')
            c = conn.cursor()
            
            current_time = datetime.now()
            current_hour_minute = current_time.strftime('%H:%M')
            current_weekday = current_time.weekday() + 1  # 1=周一, 7=周日
            
            # 查询需要发送的邮件
            c.execute('''
                SELECT id, user_id, job_title, email_address, frequency, send_time, send_day
                FROM email_subscription_configs
                WHERE is_active = 1
            ''')
            
            pending_emails = []
            for row in c.fetchall():
                config_id, user_id, job_title, email_address, frequency, send_time, send_day = row
                
                should_send = False
                
                if frequency == 'daily' and send_time == current_hour_minute:
                    should_send = True
                elif frequency == 'weekly' and send_day == current_weekday and send_time == current_hour_minute:
                    should_send = True
                elif frequency == 'monthly' and current_time.day == send_day and send_time == current_hour_minute:
                    should_send = True
                
                if should_send:
                    # 检查今天是否已经发送过
                    today_start = current_time.replace(hour=0, minute=0, second=0, microsecond=0)
                    c.execute('''
                        SELECT COUNT(*) FROM email_subscriptions
                        WHERE config_id = ? AND sent_at >= ? AND status = 'sent'
                    ''', (config_id, today_start.isoformat()))
                    
                    sent_today = c.fetchone()[0]
                    
                    if sent_today == 0:
                        pending_emails.append({
                            'config_id': config_id,
                            'user_id': user_id,
                            'job_title': job_title,
                            'email_address': email_address,
                            'frequency': frequency
                        })
            
            conn.close()
            return pending_emails
            
        except Exception as e:
            logger.error(f"获取待发送邮件列表失败: {str(e)}")
            return []
    
    def process_scheduled_emails(self):
        """处理定时邮件发送"""
        try:
            pending_emails = self.get_pending_emails()
            
            for email_info in pending_emails:
                logger.info(f"发送定时邮件: {email_info['email_address']} - {email_info['job_title']}")
                
                # 在新线程中发送邮件，避免阻塞
                threading.Thread(
                    target=self.send_email_sync,
                    args=(email_info['email_address'], email_info['job_title'], email_info['config_id'])
                ).start()
                
        except Exception as e:
            logger.error(f"处理定时邮件失败: {str(e)}")
    
    def start_scheduler(self):
        """启动邮件定时任务调度器"""
        if self.scheduler_running:
            return
        
        # 每分钟检查一次是否有需要发送的邮件
        schedule.every().minute.do(self.process_scheduled_emails)
        
        def run_scheduler():
            self.scheduler_running = True
            logger.info("邮件定时任务调度器已启动")
            
            while self.scheduler_running:
                schedule.run_pending()
                time.sleep(1)
        
        self.scheduler_thread = threading.Thread(target=run_scheduler, daemon=True)
        self.scheduler_thread.start()
    
    def stop_scheduler(self):
        """停止邮件定时任务调度器"""
        self.scheduler_running = False
        if self.scheduler_thread:
            self.scheduler_thread.join(timeout=5)
        logger.info("邮件定时任务调度器已停止")

# 全局邮件订阅管理器实例
email_subscription_manager = EmailSubscriptionManager()