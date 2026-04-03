# 邮件服务配置
EMAIL_CONFIG = {
    # QQ邮箱SMTP配置
    'smtp_server': 'smtp.qq.com',
    'smtp_port': 465,  # 使用SSL端口避免hostname编码问题
    'use_tls': True,
    
    # 发送者邮箱配置（需要用户自行配置）
    # 示例：'sender_email': 'your_email@qq.com',
    'sender_email': '894451582@qq.com',  # 请填入发送者QQ邮箱
    # 示例：'sender_password': 'abcdefghijklmnop',  # 16位授权码
    'sender_password': 'whsujengtoifbajc',  # 请填入QQ邮箱授权码（不是QQ密码！）
    'sender_name': '智面通AI面试助手',
    
    # 邮件模板配置
    'subject_template': '【智面通AI面试助手】{job_title} - 行业资讯报告',
    'body_template': '''
    尊敬的用户，您好！
    
    这是您订阅的 {job_title} 岗位的最新行业资讯报告。
    
    报告内容已生成为PDF格式，请查看附件。
    
    如有任何问题，请随时联系我们。
    
    祝您工作顺利！
    
    智面通AI面试助手团队
    '''
}

# 数据库配置
DATABASE_CONFIG = {
    'email_subscriptions_db': 'email_subscriptions.db'
}