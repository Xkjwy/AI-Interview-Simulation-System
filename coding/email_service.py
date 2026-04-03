# -*- coding: utf-8 -*-
"""
邮件服务模块
用于发送邮件和PDF生成
"""

import smtplib
import socket
import os
import tempfile
import subprocess
import json
from datetime import datetime

# 设置环境变量避免hostname编码问题
os.environ['PYTHONIOENCODING'] = 'utf-8'

# 临时修改socket.getfqdn函数避免中文hostname问题
original_getfqdn = socket.getfqdn
socket.getfqdn = lambda name='': 'localhost'
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email.mime.application import MIMEApplication
from email.header import Header
from email import encoders
from datetime import datetime
import logging
from config.email_config import EMAIL_CONFIG

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class EmailService:
    def __init__(self, smtp_server=None, smtp_port=None, sender_email=None, sender_password=None):
        """
        初始化邮件服务
        
        Args:
            smtp_server: SMTP服务器地址（可选，默认从配置文件读取）
            smtp_port: SMTP端口（可选，默认从配置文件读取）
            sender_email: 发送者邮箱（可选，默认从配置文件读取）
            sender_password: 发送者邮箱密码或授权码（可选，默认从配置文件读取）
        """
        self.smtp_server = smtp_server or EMAIL_CONFIG['smtp_server']
        self.smtp_port = smtp_port or EMAIL_CONFIG['smtp_port']
        self.sender_email = sender_email or EMAIL_CONFIG['sender_email']
        self.sender_password = sender_password or EMAIL_CONFIG['sender_password']
        self.use_tls = EMAIL_CONFIG['use_tls']
        self.sender_name = EMAIL_CONFIG['sender_name']
        
    def _find_browser_executable(self):
        """
        查找可用的浏览器可执行文件
        """
        browsers = [
            # Chrome
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            # Edge
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            # Firefox
            r"C:\Program Files\Mozilla Firefox\firefox.exe",
            r"C:\Program Files (x86)\Mozilla Firefox\firefox.exe",
        ]
        
        for browser in browsers:
            if os.path.exists(browser):
                return browser
        
        raise Exception("未找到可用的浏览器（Chrome、Edge或Firefox）")

    def _create_browser_markdown_html(self, markdown_content, job_title="行业资讯"):
        """
        创建包含JavaScript解析器的HTML页面
        """
        # 转义Markdown内容中的特殊字符
        escaped_markdown = json.dumps(markdown_content, ensure_ascii=False)
        
        html_template = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{job_title} - 行业资讯报告</title>
    
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Noto+Sans+SC:wght@300;400;500;700&display=swap');
        
        body {{
            font-family: 'Noto Sans SC', 'Microsoft YaHei', 'PingFang SC', sans-serif;
            line-height: 1.6;
            color: #333;
            max-width: 800px;
            margin: 0 auto;
            padding: 40px 20px;
            background: #fff;
        }}
        
        h1 {{
            color: #357a50;
            border-bottom: 3px solid #357a50;
            padding-bottom: 10px;
            margin-bottom: 30px;
            font-size: 28px;
            font-weight: 700;
        }}
        
        h2 {{
            color: #4a9d63;
            margin-top: 30px;
            margin-bottom: 15px;
            font-size: 22px;
            font-weight: 600;
        }}
        
        h3 {{
            color: #5cb85c;
            margin-top: 25px;
            margin-bottom: 12px;
            font-size: 18px;
            font-weight: 500;
        }}
        
        p {{
            margin-bottom: 15px;
            text-align: justify;
            font-size: 14px;
        }}
        
        ul, ol {{
            margin-bottom: 15px;
            padding-left: 25px;
        }}
        
        li {{
            margin-bottom: 8px;
            font-size: 14px;
        }}
        
        blockquote {{
            border-left: 4px solid #357a50;
            margin: 20px 0;
            padding: 15px 20px;
            background: #f8fffe;
            font-style: italic;
        }}
        
        code {{
            background: #f4f4f4;
            padding: 2px 6px;
            border-radius: 3px;
            font-family: 'Courier New', monospace;
            font-size: 13px;
            color: #d63384;
        }}
        
        pre {{
            background: #f8f8f8;
            border: 1px solid #ddd;
            border-radius: 5px;
            padding: 15px;
            overflow-x: auto;
            margin: 15px 0;
            font-family: 'Courier New', monospace;
            font-size: 13px;
            line-height: 1.4;
        }}
        
        /* 代码高亮样式 */
        .hljs {{
            background: #f8f8f8;
            border-radius: 5px;
            padding: 15px;
            margin: 15px 0;
        }}
        
        /* 表格样式 */
        table {{
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
            background: white;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            border-radius: 8px;
            overflow: hidden;
        }}
        
        th, td {{
            border: 1px solid #ddd;
            padding: 12px;
            text-align: left;
            font-size: 14px;
            vertical-align: top;
        }}
        
        th {{
            background: #357a50;
            color: white;
            font-weight: 600;
            text-align: center;
        }}
        
        tr:nth-child(even) {{
            background: #f8fffe;
        }}
        
        tr:hover {{
            background: #e6f4ea;
        }}
        
        /* 分隔线 */
        hr {{
            border: none;
            height: 2px;
            background: linear-gradient(to right, #357a50, #4a9d63, #357a50);
            margin: 30px 0;
            border-radius: 1px;
        }}
        
        /* 图片 */
        img {{
            max-width: 100%;
            height: auto;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin: 15px auto;
            display: block;
        }}
        
        /* 强调 */
        strong {{
            font-weight: 600;
            color: #2c3e50;
        }}
        
        em {{
            font-style: italic;
            color: #34495e;
        }}
        
        /* 删除线 */
        del {{
            text-decoration: line-through;
        }}
        
        /* 任务列表 */
        .task-list-item {{
            list-style-type: none;
        }}
        
        .task-list-item-checkbox {{
            margin: 0 0.2em 0.25em -1.6em;
            vertical-align: middle;
        }}
        
        /* 链接样式 */
        a {{
            color: #357a50;
            text-decoration: none;
            border-bottom: 1px solid transparent;
            transition: all 0.3s ease;
        }}
        
        a:hover {{
            color: #2c5f3f;
            border-bottom-color: #357a50;
        }}
        
        .header {{
            text-align: center;
            margin-bottom: 40px;
            padding: 20px;
            background: linear-gradient(135deg, #357a50, #4a9d63);
            color: white;
            border-radius: 10px;
        }}
        
        .header h1 {{
            color: white;
            border: none;
            margin: 0;
            font-size: 32px;
        }}
        
        .header .subtitle {{
            font-size: 16px;
            margin-top: 10px;
            opacity: 0.9;
        }}
        
        .footer {{
            text-align: center;
            margin-top: 40px;
            padding: 20px;
            border-top: 2px solid #e6f4ea;
            color: #666;
            font-size: 12px;
        }}
        
        /* 打印样式 */
        @media print {{
            body {{
                margin: 0;
                padding: 20px;
                font-size: 12px;
            }}
            
            h1, h2, h3, h4, h5, h6 {{
                page-break-after: avoid;
            }}
            
            pre, blockquote {{
                page-break-inside: avoid;
            }}
            
            table {{
                page-break-inside: avoid;
            }}
            
            img {{
                page-break-inside: avoid;
            }}
        }}
        
        /* 加载状态 */
        #loading {{
            text-align: center;
            padding: 50px;
            color: #666;
        }}
        
        #content {{
            display: none;
        }}
        
        @page {{
            margin: 2cm;
            @bottom-center {{
                content: "第 " counter(page) " 页";
                font-size: 12px;
                color: #666;
            }}
        }}
    </style>

    <!-- Marked.js - Markdown解析器 -->
    <script src="https://cdn.jsdelivr.net/npm/marked@9.1.6/marked.min.js"></script>
    
    <!-- Highlight.js - 代码高亮 -->
    <link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/styles/github.min.css">
    <script src="https://cdn.jsdelivr.net/gh/highlightjs/cdn-release@11.9.0/build/highlight.min.js"></script>
    
    <!-- DOMPurify - HTML安全处理 -->
    <script src="https://cdn.jsdelivr.net/npm/dompurify@3.0.5/dist/purify.min.js"></script>
</head>
<body>
    <div id="loading">正在解析Markdown内容...</div>
    <div id="content"></div>

    <script>
        // Markdown内容
        const markdownContent = {escaped_markdown};
        
        // 配置marked选项
        marked.setOptions({{
            highlight: function(code, lang) {{
                if (lang && hljs.getLanguage(lang)) {{
                    try {{
                        return hljs.highlight(code, {{ language: lang }}).value;
                    }} catch (err) {{
                        console.error('代码高亮错误:', err);
                    }}
                }}
                return hljs.highlightAuto(code).value;
            }},
            langPrefix: 'hljs language-',
            breaks: true,
            gfm: true,
            tables: true,
            sanitize: false
        }});

        // 自定义渲染器
        const renderer = new marked.Renderer();
        
        // 自定义链接渲染
        renderer.link = function(href, title, text) {{
            const titleAttr = title ? ` title="${{title}}"` : '';
            return `<a href="${{href}}"${{titleAttr}} target="_blank" rel="noopener noreferrer">${{text}}</a>`;
        }};
        
        // 自定义图片渲染
        renderer.image = function(href, title, text) {{
            const titleAttr = title ? ` title="${{title}}"` : '';
            const altAttr = text ? ` alt="${{text}}"` : '';
            
            // 处理相对路径图片
            let src = href;
            if (!href.startsWith('http') && !href.startsWith('data:')) {{
                console.log('检测到相对路径图片:', href);
            }}
            
            return `<img src="${{src}}"${{titleAttr}}${{altAttr}} loading="lazy" onerror="this.style.display='none'; console.error('图片加载失败:', this.src);">`;
        }};

        // 自定义表格渲染
        renderer.table = function(header, body) {{
            return `<table>
                <thead>${{header}}</thead>
                <tbody>${{body}}</tbody>
            </table>`;
        }};

        // 设置自定义渲染器
        marked.setOptions({{ renderer: renderer }});

        // 等待页面加载完成
        document.addEventListener('DOMContentLoaded', function() {{
            try {{
                console.log('开始解析Markdown内容...');
                
                // 解析Markdown
                const htmlContent = marked.parse(markdownContent);
                
                // 使用DOMPurify清理HTML（如果可用）
                const cleanHtml = typeof DOMPurify !== 'undefined' 
                    ? DOMPurify.sanitize(htmlContent, {{
                        ALLOWED_TAGS: ['h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'p', 'a', 'ul', 'ol', 'li', 'strong', 'em', 'code', 'pre', 'blockquote', 'table', 'thead', 'tbody', 'tr', 'th', 'td', 'img', 'br', 'hr', 'del', 'ins', 'sup', 'sub', 'div', 'span'],
                        ALLOWED_ATTR: ['href', 'title', 'alt', 'src', 'class', 'id', 'target', 'rel', 'loading']
                    }})
                    : htmlContent;
                
                // 创建完整内容
                const fullContent = `
                    <div class="header">
                        <h1>{job_title} - 行业资讯报告</h1>
                        <div class="subtitle">生成时间: {datetime.now().strftime('%Y年%m月%d日 %H:%M')}</div>
                    </div>
                    
                    ${{cleanHtml}}
                    
                    <div class="footer">
                        <p>本报告由智面通AI面试智能体自动生成</p>
                        <p>© 2024 智面通 - 让面试更智能</p>
                    </div>
                `;
                
                // 插入解析后的HTML
                document.getElementById('content').innerHTML = fullContent;
                
                // 隐藏加载提示，显示内容
                document.getElementById('loading').style.display = 'none';
                document.getElementById('content').style.display = 'block';
                
                console.log('Markdown解析完成');
                
            }} catch (error) {{
                console.error('Markdown解析失败:', error);
                document.getElementById('loading').innerHTML = '解析失败: ' + error.message;
            }}
        }});
    </script>
</body>
</html>"""
        
        return html_template

    def _html_to_pdf_with_browser(self, html_content, output_pdf_path):
        """
        使用浏览器将HTML转换为PDF
        """
        try:
            # 查找可用浏览器
            browser_exe = self._find_browser_executable()
            
            # 创建项目临时目录（避免使用C盘）
            project_temp_dir = os.path.join(os.path.dirname(__file__), 'temp')
            os.makedirs(project_temp_dir, exist_ok=True)
            
            # 创建临时HTML文件在项目目录下
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
            temp_html_filename = f"temp_html_{timestamp}.html"
            temp_html_path = os.path.join(project_temp_dir, temp_html_filename)
            
            with open(temp_html_path, 'w', encoding='utf-8') as temp_file:
                temp_file.write(html_content)
            
            # 构建浏览器命令
            if 'chrome.exe' in browser_exe.lower():
                cmd = [
                    browser_exe,
                    '--headless',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--print-to-pdf=' + output_pdf_path,
                    '--print-to-pdf-no-header',
                    '--run-all-compositor-stages-before-draw',
                    '--virtual-time-budget=10000',
                    f'file:///{temp_html_path.replace(os.sep, "/")}'
                ]
            elif 'msedge.exe' in browser_exe.lower():
                cmd = [
                    browser_exe,
                    '--headless',
                    '--disable-gpu',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                    '--print-to-pdf=' + output_pdf_path,
                    '--print-to-pdf-no-header',
                    '--run-all-compositor-stages-before-draw',
                    '--virtual-time-budget=10000',
                    f'file:///{temp_html_path.replace(os.sep, "/")}'
                ]
            elif 'firefox.exe' in browser_exe.lower():
                cmd = [
                    browser_exe,
                    '--headless',
                    '--print-file=' + output_pdf_path,
                    f'file:///{temp_html_path.replace(os.sep, "/")}'
                ]
            else:
                raise Exception(f"不支持的浏览器: {browser_exe}")
            
            logger.info(f"使用浏览器: {os.path.basename(browser_exe)}")
            logger.info(f"临时HTML文件: {temp_html_path}")
            logger.info(f"输出PDF: {output_pdf_path}")
            
            # 执行命令 - 修复GBK编码错误
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                timeout=60,
                encoding='utf-8',
                errors='ignore'  # 忽略编码错误
            )
            
            if result.returncode != 0:
                # 如果有错误输出，尝试用不同编码读取
                error_msg = result.stderr
                if not error_msg and result.stdout:
                    error_msg = result.stdout
                raise Exception(f"浏览器PDF生成失败: {error_msg}")
            
            # 检查PDF文件是否生成
            if not os.path.exists(output_pdf_path):
                raise Exception("PDF文件未生成")
            
            file_size = os.path.getsize(output_pdf_path)
            if file_size == 0:
                raise Exception("生成的PDF文件为空")
            
            logger.info(f"PDF生成成功，文件大小: {file_size} 字节")
            return True
            
        except subprocess.TimeoutExpired:
            raise Exception("浏览器PDF生成超时")
        except Exception as e:
            raise Exception(f"PDF生成失败: {str(e)}")
        finally:
            # 清理临时文件
            try:
                if 'temp_html_path' in locals() and os.path.exists(temp_html_path):
                    os.unlink(temp_html_path)
            except:
                pass

    def markdown_to_pdf(self, markdown_content, job_title="行业资讯"):
        """
        使用浏览器JavaScript解析将Markdown内容转换为PDF
        """
        try:
            logger.info(f"开始生成PDF: {job_title}")
            
            # 1. 创建包含JavaScript解析器的HTML
            html_content = self._create_browser_markdown_html(markdown_content, job_title)
            
            # 2. 生成临时PDF文件路径（使用项目目录而非C盘）
            project_temp_dir = os.path.join(os.path.dirname(__file__), 'temp')
            os.makedirs(project_temp_dir, exist_ok=True)
            
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            safe_job_title = "".join(c for c in job_title if c.isalnum() or c in (' ', '-', '_')).strip()
            temp_pdf_filename = f"{safe_job_title}_浏览器解析_{timestamp}.pdf"
            temp_pdf_path = os.path.join(project_temp_dir, temp_pdf_filename)
            
            # 3. 使用浏览器生成PDF
            self._html_to_pdf_with_browser(html_content, temp_pdf_path)
            
            # 4. 读取PDF文件内容
            with open(temp_pdf_path, 'rb') as pdf_file:
                pdf_bytes = pdf_file.read()
            
            # 5. 清理临时文件
            try:
                if os.path.exists(temp_pdf_path):
                    os.unlink(temp_pdf_path)
            except:
                pass
            
            logger.info(f"PDF生成成功，大小: {len(pdf_bytes)} 字节")
            return pdf_bytes
                
        except Exception as e:
            logger.error(f"PDF生成失败: {str(e)}")
            raise Exception(f"PDF生成失败: {str(e)}")
    
    def send_email_with_pdf_bytes(self, recipient_email, subject, body, pdf_bytes=None, pdf_filename=None):
        """
        发送带PDF附件的邮件（使用字节内容）
        """
        try:
            # 创建邮件对象
            msg = MIMEMultipart()
            # 修复From头部格式，确保符合RFC标准
            if self.sender_name:
                msg['From'] = f"{Header(self.sender_name, 'utf-8').encode()} <{self.sender_email}>"
            else:
                msg['From'] = self.sender_email
            msg['To'] = recipient_email
            msg['Subject'] = Header(subject, 'utf-8')
            
            # 添加邮件正文
            msg.attach(MIMEText(body, 'html', 'utf-8'))
            
            # 添加PDF附件
            if pdf_bytes:
                part = MIMEApplication(pdf_bytes, _subtype='pdf')
                part.add_header(
                    'Content-Disposition',
                    'attachment',
                    filename=('utf-8', '', pdf_filename or "report.pdf")
                )
                msg.attach(part)
            
            # 发送邮件 - 使用SMTP_SSL避免hostname编码问题
            if self.use_tls and self.smtp_port == 465:
                # 使用SSL连接（端口465）
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            else:
                # 使用普通SMTP连接
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
                server.ehlo()
                if self.use_tls:
                    server.starttls()
            
            server.login(self.sender_email, self.sender_password)
            
            # 使用正确的编码发送邮件
            text = msg.as_string()
            server.sendmail(self.sender_email, recipient_email, text.encode('utf-8'))
            server.quit()
            
            logger.info(f"邮件发送成功: {recipient_email}")
            return True
            
        except Exception as e:
            logger.error(f"邮件发送失败: {str(e)}")
            return False

    def send_email_with_pdf(self, recipient_email, subject, body, pdf_path=None, pdf_filename=None):
        """
        发送带PDF附件的邮件（使用文件路径）
        """
        try:
            # 创建邮件对象
            msg = MIMEMultipart()
            # 修复From头部格式，确保符合RFC标准
            if self.sender_name:
                msg['From'] = f"{Header(self.sender_name, 'utf-8').encode()} <{self.sender_email}>"
            else:
                msg['From'] = self.sender_email
            msg['To'] = recipient_email
            msg['Subject'] = Header(subject, 'utf-8')
            
            # 添加邮件正文
            msg.attach(MIMEText(body, 'html', 'utf-8'))
            
            # 添加PDF附件
            if pdf_path and os.path.exists(pdf_path):
                with open(pdf_path, "rb") as attachment:
                    part = MIMEApplication(attachment.read(), _subtype='pdf')
                    part.add_header(
                        'Content-Disposition',
                        'attachment',
                        filename=('utf-8', '', pdf_filename or "report.pdf")
                    )
                    msg.attach(part)
            
            # 发送邮件 - 使用SMTP_SSL避免hostname编码问题
            if self.use_tls and self.smtp_port == 465:
                # 使用SSL连接（端口465）
                server = smtplib.SMTP_SSL(self.smtp_server, self.smtp_port)
            else:
                # 使用普通SMTP连接
                server = smtplib.SMTP(self.smtp_server, self.smtp_port)
                server.ehlo()
                if self.use_tls:
                    server.starttls()
            
            server.login(self.sender_email, self.sender_password)
            
            # 使用正确的编码发送邮件
            text = msg.as_string()
            server.sendmail(self.sender_email, recipient_email, text.encode('utf-8'))
            server.quit()
            
            logger.info(f"邮件发送成功: {recipient_email}")
            return True
            
        except Exception as e:
            logger.error(f"邮件发送失败: {str(e)}")
            return False
        finally:
            # 清理临时PDF文件
            if pdf_path and os.path.exists(pdf_path):
                try:
                    os.unlink(pdf_path)
                except:
                    pass
    
    def send_industry_news_email(self, recipient_email, job_title, markdown_content):
        """
        发送行业资讯邮件
        """
        try:
            # 生成PDF字节内容
            pdf_bytes = self.markdown_to_pdf(markdown_content, job_title)
            
            # 邮件主题和正文
            subject = EMAIL_CONFIG['subject_template'].format(job_title=job_title)
            body = EMAIL_CONFIG['body_template'].format(job_title=job_title, datetime=datetime)
            
            # 生成PDF文件名
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            pdf_filename = f"{job_title}_行业资讯_{timestamp}.pdf"
            
            # 发送邮件
            success = self.send_email_with_pdf_bytes(
                recipient_email=recipient_email,
                subject=subject,
                body=body,
                pdf_bytes=pdf_bytes,
                pdf_filename=pdf_filename
            )
            
            return {
                'success': success,
                'message': '邮件发送成功' if success else '邮件发送失败'
            }
            
        except Exception as e:
            logger.error(f"发送行业资讯邮件失败: {str(e)}")
            return {
                'success': False,
                'message': f'发送失败: {str(e)}'
            }

# 创建全局邮件服务实例
email_service = EmailService()