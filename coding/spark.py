# -*- coding: utf-8 -*-
"""
讯飞 AI处理模块
用于处理PDF和文本内容，转换为Markdown格式
"""


import http.client
import json
import ssl

import requests

def process_pdf_to_markdown(pdf_path, job=None):
    """
    处理PDF文件并转换为Markdown格式
    
    Args:
        pdf_path (str): PDF文件路径
        job (tuple): 从数据库jobs表查询的job记录，包含title和description等信息
        
    Returns:
        str: 转换后的Markdown格式文本
    """
    
    content=''
    api_key = "e4ee2f6cbf881a6ad8102631ffc457c6"
    api_secret = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"

    # 指定要上传的文件路径
    file_path = pdf_path

    # 构建请求头
    headers = {
        "Authorization": f"Bearer {api_key}:{api_secret}"
    }

    # 构建文件上传请求
    files = {"file": open(file_path, "rb")}
    url = "https://xingchen-api.xf-yun.com/workflow/v1/upload_file"
    response = requests.post(url, headers=headers, files=files)
    print(response.text)
    response_data = json.loads(response.text)

    file_url = response_data['data']['url']
    print(file_url)

    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {api_key}:{api_secret}",
    }

    # 构建用户输入，包含岗位信息
    user_input = "你好"
    if job:
        job_title = job[2] if len(job) > 2 else ""  # jobs表中title字段
        job_description = job[3] if len(job) > 3 else ""  # jobs表中description字段
        if job_title or job_description:
            user_input = f"请根据以下岗位要求分析简历：\n岗位名称：{job_title}\n岗位描述：{job_description}"
    
    data = {
        "flow_id": "7338938959117758466",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": user_input,
                       "jianli": f'{file_url}'},

        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
        "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = res.readline()
    response_json = json.loads(data.decode("utf-8"))

    print("响应JSON结构:", response_json.keys())
    # print("响应JSON:", response_json)

    # 提取content内容
    if 'choices' in response_json and len(response_json['choices']) > 0:
        content = response_json['choices'][0]['delta'].get('content', '')
        
        # 尝试解析JSON格式的返回内容
        try:
             # 如果返回的是JSON格式
            parsed_content = json.loads(content)
            if isinstance(parsed_content, dict):
                resume = parsed_content.get('resume', '')
                match_score = parsed_content.get('output1', '')
                suggestions = parsed_content.get('ouput2', '')
                
                # 对简历内容进行字符串处理
                resume = process_content_string(resume)
                # 对改进建议进行字符串处理
                suggestions = process_content_string(suggestions)
                
                print("提取的简历内容:", resume[:200] + "..." if len(resume) > 200 else resume)
                print("岗位匹配度:", match_score)
                print("改进建议:", suggestions[:200] + "..." if len(suggestions) > 200 else suggestions)
                
                return {
                    'resume': resume,
                    'match_score': match_score,
                    'suggestions': suggestions
                }
        except (json.JSONDecodeError, AttributeError):
            # 如果不是JSON格式，按原来的方式处理
            pass
        
        # 原有的字符串处理逻辑（作为fallback）
        content = process_content_string(content)
        
        print("提取的Markdown内容:")
        print(content)
        
        # 如果无法解析为三部分，返回原内容
        return {
            'resume': content,
            'match_score': '',
            'suggestions': ''
        }
    else:
        print("未找到content内容")
        return {
            'resume': '',
            'match_score': '',
            'suggestions': ''
        }

def process_content_string(content):
    """处理内容字符串，去除markdown标记等"""
    if not content:
        return content
        
    # 去除markdown标记，如果内容以{```markdown\n开头
    if content.startswith('{```markdown\n'):
        # 去除开头的{```markdown\n
        content = content[len('{```markdown\n'):]
    elif '```markdown' in content:
        # 如果有其他形式的markdown标记
        content = content.split('```markdown', 1)[1].lstrip('\n')
    
    # 处理开头的{##字符
    if content.startswith('{##'):
        # 去除开头的{，保留##
        content = content[1:]
    elif content.startswith('{'):
        # 如果只是以{开头，也去除
        content = content[1:]
    
    if content.endswith('```'):
        # 去除结尾的```
        content = content[:-3]
    
    # 处理结尾的{字符
    if content.endswith('{'):
        content = content[:-1]
    
    # 去除首尾空白字符
    content = content.strip()
    
    return content



def text_to_speech(text, output_path=None):
    """
    文字转语音功能
    
    Args:
        text (str): 要转换的文本
        output_path (str): 输出音频文件路径，如果为None则返回音频数据
        
    Returns:
        str: 音频文件路径或音频数据
    """
    try:
        import base64
        import hashlib
        import hmac
        import time
        from urllib.parse import urlencode
        import websocket
        import threading
        
        # 讯飞语音合成API配置
        APPID = "a984ea4f"
        API_KEY = "17aa4abf111f07c66442408156ded084"
        API_SECRET = "YjI2ZGY2NzJkMzE4NGY4ZGJkNzJkNzAx"
        
        class TTSWebSocket:
            def __init__(self, text, output_path):
                self.text = text
                self.output_path = output_path
                self.audio_data = b''
                self.ws = None
                self.finished = False
                
            def create_url(self):
                # 生成RFC1123格式的时间戳
                now = time.time()
                date = time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(now))
                
                # 拼接字符串
                signature_origin = "host: ws-api.xfyun.cn\n"
                signature_origin += "date: " + date + "\n"
                signature_origin += "GET /v2/tts HTTP/1.1"
                
                # 进行hmac-sha256进行加密
                signature_sha = hmac.new(API_SECRET.encode('utf-8'), signature_origin.encode('utf-8'),
                                       digestmod=hashlib.sha256).digest()
                signature_sha = base64.b64encode(signature_sha).decode(encoding='utf-8')
                
                authorization_origin = "api_key=\"%s\", algorithm=\"%s\", headers=\"%s\", signature=\"%s\"" % (
                    API_KEY, "hmac-sha256", "host date request-line", signature_sha)
                authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode(encoding='utf-8')
                
                # 将请求的鉴权参数组合为字典
                v = {
                    "authorization": authorization,
                    "date": date,
                    "host": "ws-api.xfyun.cn"
                }
                # 拼接鉴权参数，生成url
                url = "ws://ws-api.xfyun.cn/v2/tts?" + urlencode(v)
                return url
                
            def on_message(self, ws, message):
                try:
                    message = json.loads(message)
                    code = message["code"]
                    sid = message["sid"]
                    audio = message.get("data", {}).get("audio")
                    status = message.get("data", {}).get("status")
                    
                    if code != 0:
                        print(f"语音合成错误: {code}, {message}")
                        ws.close()
                        return
                        
                    if audio:
                        audio_data = base64.b64decode(audio)
                        self.audio_data += audio_data
                        
                    if status == 2:  # 合成完成
                        ws.close()
                        self.finished = True
                        
                except Exception as e:
                    print(f"处理消息错误: {e}")
                    
            def on_error(self, ws, error):
                print(f"WebSocket错误: {error}")
                
            def on_close(self, ws, close_status_code, close_msg):
                print("语音合成连接关闭")
                
            def on_open(self, ws):
                def run():
                    # 发送合成参数
                    data = {
                        "common": {
                            "app_id": APPID
                        },
                        "business": {
                            "aue": "raw",
                            "auf": "audio/L16;rate=16000",
                            "vcn": "xiaoyan",
                            "tte": "utf8"
                        },
                        "data": {
                            "status": 2,
                            "text": base64.b64encode(self.text.encode('utf-8')).decode('utf-8')
                        }
                    }
                    ws.send(json.dumps(data))
                    
                thread = threading.Thread(target=run)
                thread.start()
                
            def synthesize(self):
                websocket.enableTrace(False)
                url = self.create_url()
                self.ws = websocket.WebSocketApp(url,
                                               on_message=self.on_message,
                                               on_error=self.on_error,
                                               on_close=self.on_close,
                                               on_open=self.on_open)
                self.ws.run_forever()
                
                # 等待合成完成
                while not self.finished:
                    time.sleep(0.1)
                    
                return self.audio_data
        
        # 如果没有指定输出路径，生成默认路径
        if output_path is None:
            import os
            from datetime import datetime
            audio_dir = os.path.join('user_data', 'audio')
            os.makedirs(audio_dir, exist_ok=True)
            output_path = os.path.join(audio_dir, f'tts_{datetime.now().strftime("%Y%m%d_%H%M%S")}.wav')
        
        # 创建TTS实例并合成语音
        tts = TTSWebSocket(text, output_path)
        audio_data = tts.synthesize()
        
        # 保存音频文件
        if audio_data:
            with open(output_path, 'wb') as f:
                f.write(audio_data)
            print(f"语音合成完成，保存到: {output_path}")
            return output_path
        else:
            print("语音合成失败")
            return None
            
    except Exception as e:
        print(f"文字转语音错误: {e}")
        return None

def generate_interview_question_audio(question_text, interview_id, question_id):
    """
    为面试问题生成语音文件
    
    Args:
        question_text (str): 问题文本
        interview_id (int): 面试ID
        question_id (int): 问题ID
        
    Returns:
        str: 音频文件路径
    """
    try:
        import os
        
        # 创建音频保存目录
        audio_dir = os.path.join('user_data', 'interview_audio', str(interview_id))
        os.makedirs(audio_dir, exist_ok=True)
        
        # 生成音频文件路径
        audio_filename = f'question_{question_id}.wav'
        audio_path = os.path.join(audio_dir, audio_filename)
        
        # 调用文字转语音
        result_path = text_to_speech(question_text, audio_path)
        
        return result_path
        
    except Exception as e:
        print(f"生成面试问题语音失败: {e}")
        return None

def process_text_to_markdown(text_content):
    """
    处理文本内容并转换为Markdown格式
    
    Args:
        text_content (str): 原始文本内容
        
    Returns:
        str: 转换后的Markdown格式文本
    """
    global content
    print(text_content)
    
    # 替换为你的 API 密钥和密钥
    api_key = "e4ee2f6cbf881a6ad8102631ffc457c6"
    api_secret = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"


    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {api_key}:{api_secret}",
    }

    data = {
        "flow_id": "7335685246010290178",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{text_content}",
                       "jianli": ''},

        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
        "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = res.readline()
    response_json = json.loads(data.decode("utf-8"))

    print("响应JSON结构:", response_json.keys())

    # 提取content内容
    if 'choices' in response_json and len(response_json['choices']) > 0:
        content = response_json['choices'][0]['delta'].get('content', '')

        # 去除markdown标记，如果内容以{```markdown\n开头
        if content.startswith('{```markdown\n'):
            # 去除开头的{```markdown\n
            content = content[len('{```markdown\n'):]
        elif '```markdown' in content:
            # 如果有其他形式的markdown标记
            content = content.split('```markdown', 1)[1].lstrip('\n')

        # 处理开头的{##字符
        if content.startswith('{##'):
            # 去除开头的{，保留##
            content = content[1:]
        elif content.startswith('{'):
            # 如果只是以{开头，也去除
            content = content[1:]

        # 处理结尾的```和{字符
        index = content.find('```')
        if index != -1:
            # 去除结尾的```
            content = content[:index]
        
        # 处理结尾的{字符
        if content.endswith('{'):
            content = content[:-1]
        
        # 去除首尾空白字符
        content = content.strip()

        print("提取的Markdown内容:")
        print(content)
    else:
        print("未找到content内容")

    return content

def generate_interview_question_ai(job_title,  resume,response):
    """
    使用AI生成面试问题
    
    Args:
        job_title (str): 岗位标题
        job_description (str): 岗位描述
        resume_path (str): 简历文件路径
        question_type (str): 问题类型，"first"表示第一个问题，"next"表示后续问题
        
    Returns:
        str: 生成的面试问题
    """
    print(response)
    job=job_title
    resume=resume
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }
    content=resume+'&&&'+response+'&&&'+job

    data = {
        "flow_id": "7340037099202764800",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{content}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = json.loads(res.readline().decode("utf-8"))
    if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
        content = data['choices'][0]['delta']['content']
        # 提取实际的文本内容，去除URL部分

        url,content_main = content.split('***') # 获取***后面的内容
        return url,content_main
    else:
        return "生成面试问题失败"


# def eval_ai(job_title,  resume,response):
#     """
#     使用AI生成面试问题
    
#     Args:
#         job_title (str): 岗位标题
#         job_description (str): 岗位描述
#         resume_path (str): 简历文件路径
#         question_type (str): 问题类型，"first"表示第一个问题，"next"表示后续问题
        
#     Returns:
#         str: 生成的面试问题
#     """
#     job=job_title
#     resume=resume
#     API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
#     API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
#     headers = {
#     "Content-Type": "application/json",
#     "Accept": "text/event-stream",
#     "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
#     }
#     content=resume+'&&&'+response+'&&&'+job

#     data = {
#         "flow_id": "7340037099202764800",
#         "uid": "123",
#         "parameters": {"AGENT_USER_INPUT": f"{content}"},
#         "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
#         "stream": False,
#     }
#     payload = json.dumps(data)

#     conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
#     conn.request(
#     "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
#     )
#     res = conn.getresponse()

#     data = json.loads(res.readline().decode("utf-8"))
#     if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
#         content = data['choices'][0]['delta']['content']
#         # 提取实际的文本内容，去除URL部分

#         url,content_main = content.split('***') # 获取***后面的内容
#         return url,content_main
#     else:
#         return "生成面试问题失败"


def evaluate_interview_ai(job_title, job_description, resume_content, dialogue_text, analysis_summary=""):
    """
    使用AI评估面试表现
    
    Args:
        job_title (str): 职位名称
        job_description (str): 职位描述
        resume_content (str): 简历内容
        dialogue_text (str): 面试对话记录
        
    Returns:
        str: AI评估结果
    """
    API_KEY = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
        "Authorization": f"Bearer {API_KEY}:{API_SECRET}",
    }
    
    # 构建评估提示
    evaluation_prompt = f"""
    职位信息：
    - 职位名称：{job_title}
    - 职位描述：{job_description}
    ==========
    应聘者简历：
    {resume_content}
    ==========
    面试对话记录：
    {dialogue_text}
    ==========
    语音分析，表情分析、情绪分析汇总:
    {analysis_summary}
    """
    
    data = {
        "flow_id": "7343617378948550658",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": evaluation_prompt},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    
    payload = json.dumps(data)
    
    try:
        conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
        conn.request(
            "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
        )
        res = conn.getresponse()
        
        data = json.loads(res.readline().decode("utf-8"))
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            content = data['choices'][0]['delta']['content']
            
            # 解析AI返回的JSON格式结果
            try:
                # 假设AI返回的是JSON格式的评估结果
                ai_result = json.loads(content)
                
                # 提取三个部分，确保返回值不为None
                interview_score = ai_result.get('1_output', 0) or 0  # 问答分数
                interview_analysis = ai_result.get('2_output', '') or ''  # 面试分析

               
                if interview_analysis.startswith('{```markdown\n'):
                    # 去除开头的{```markdown\n
                    interview_analysis = interview_analysis[len('{```markdown\n'):]
                elif '```markdown' in interview_analysis:
            # 如果有其他形式的markdown标记
                    interview_analysis = interview_analysis.split('```markdown', 1)[1].lstrip('\n')
        
        # 处理开头的{##字符
                if interview_analysis.startswith('{##'):
            # 去除开头的{，保留##
                    interview_analysis = interview_analysis[1:]
                elif interview_analysis.startswith('{'):
            # 如果只是以{开头，也去除
                 interview_analysis = interview_analysis[1:]
        
                if interview_analysis.endswith('```'):
            # 去除结尾的```
                    interview_analysis = interview_analysis[:-3]
        
        
        # 处理结尾的{字符
                if interview_analysis.endswith('{'):
                    interview_analysis = interview_analysis[:-1]
        
        #去除首尾空白字符
                interview_analysis = interview_analysis.strip()
                
                # 提取六个维度的评分，确保返回值不为None
                dimension_scores = {
                    'professional_skills': ai_result.get('3_output1', 0) or 0,
                    'communication': ai_result.get('3_output2', 0) or 0,
                    'logical_thinking': ai_result.get('3_output3', 0) or 0,
                    'work_experience': ai_result.get('3_output4', 0) or 0,
                    'innovation': ai_result.get('3_output5', 0) or 0,
                    'adaptability': ai_result.get('3_output6', 0) or 0
                }
                
                # 返回结构化的评估结果
                return {
                    'interview_score': interview_score,
                    'interview_analysis': interview_analysis,
                    'dimension_scores': dimension_scores,
                }
                
            except json.JSONDecodeError:
                # 如果不是JSON格式，返回原始内容
                return {
                    'interview_score': 0,
                    'interview_analysis': content,
                    'dimension_scores': {},
                }
        else:
            return "AI评估失败：" + str(data)
    except Exception as e:
        return f"AI评估出错：{str(e)}"




def reply(id,answer):
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    data = {
        "event_id": id,
        "event_type": "resume",
        "content": answer
    }
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }
    payload = json.dumps(data)
    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/resume", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()
    
    response_data = res.readline()
    print(response_data.decode("utf-8"))
    
    try:
        # 解析响应JSON
        response_json = json.loads(response_data.decode("utf-8"))
        
        # 提取choices中的content并解析
        if (response_json.get('code') == 0 and 
            'choices' in response_json and 
            len(response_json['choices']) > 0):
            
            content_str = response_json['choices'][0]['delta']['content']
            content_json = json.loads(content_str)
            
            result = {
                'name': content_json.get('name', []),
                'score': content_json.get('score', []),
                'contents': content_json.get('contents', '')
            }
            print(result)
            
            return result
        else:
            return {"name": [], "score": [], "contents": "解析失败"}
            
    except json.JSONDecodeError as e:
        return {"name": [], "score": [], "contents": f"JSON解析错误: {e}"}
    except Exception as e:
        return {"name": [], "score": [], "contents": f"处理错误: {e}"}
    


def question(job):
    print(job)
    
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7344740981436334082""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{job}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = json.loads(res.readline().decode("utf-8"))
    print(data)
    
    # 提取event_id和content
    if data.get('code') == 0 and 'event_data' in data:
        event_id = data['event_data'].get('event_id', '')
        content = ''
        
        # 从event_data.value.content中提取content
        if 'value' in data['event_data'] and 'content' in data['event_data']['value']:
            content = data['event_data']['value']['content']
        
        result = {
            'event_id': event_id,
            'content': content
        }
        
        print(f"提取结果: {result}")
        return result
    else:
        return {"event_id": "", "content": "提取数据失败"}



def resume_imporve(resume,job):
    
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7356655374165172224""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{resume}",
        "job":f"{job}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = json.loads(res.readline().decode("utf-8"))
    print(data)
    
    # 提取output和fenshu内容
    try:
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            # 获取content字符串
            content_str = data['choices'][0]['delta']['content']
            
            # 解析content中的JSON
            content_json = json.loads(content_str)
            
            # 提取output和fenshu
            output = content_json.get('output', '')
            fenshu = content_json.get('fenshu', '')
            
            result = {
                'output': output,
                'fenshu': fenshu
            }
            
            print(f"提取结果: {result}")
            return result
        else:
            return {"output": "", "fenshu": "数据提取失败"}
            
    except json.JSONDecodeError as e:
        return {"output": "", "fenshu": f"JSON解析错误: {e}"}
    except Exception as e:
        return {"output": "", "fenshu": f"处理错误: {e}"}



def resume_ai(resume,suggestion):
    
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7357082834809745410""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{suggestion}",
        "jianli":f"{resume}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = json.loads(res.readline().decode("utf-8"))
    print(data)
    
    # 提取output内容
    try:
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            # 获取content字符串
            content_str = data['choices'][0]['delta']['content']
            
            # 解析content中的JSON
            content_json = json.loads(content_str)
            
            # 提取output
            output = content_json.get('output', '')
            if output.startswith('```markdown\n'):
                # 去除开头的{```markdown\n
                output = output[len('```markdown\n'):]
            elif output.endswith('```\n'):
                # 去除结尾的```}
                output = output[:-len('```\n')]

            
            result = {
                'output': output
            }
            
            print(f"提取结果: {result}")
            return result
        else:
            return {"output": "数据提取失败"}
            
    except json.JSONDecodeError as e:
        return {"output": f"JSON解析错误: {e}"}
    except Exception as e:
        return {"output": f"处理错误: {e}"}



def get_from_web(job):
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7357742450340204545""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{job}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    try:
        conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
        conn.request(
        "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
        )
        res = conn.getresponse()

        # 读取响应数据
        response_data = res.read().decode("utf-8")
        print(f"行业资讯API响应原始数据: {response_data}")
        
        # 解析API响应
        data = json.loads(response_data)
        print(f"解析后的行业资讯API响应: {data}")
        
        # 解析并提取output中的内容
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            # 获取content字符串
            content_str = data['choices'][0]['delta']['content']
            print(f"获取到的行业资讯content字符串: {content_str}")
            
            # 检查content_str是否为空
            if not content_str or content_str.strip() == "":
                return {
                    "success": False, 
                    "error": "API返回的内容为空", 
                    "data": []
                }
            
            # 尝试解析content中的JSON
            try:
                content_json = json.loads(content_str)
                # 提取output数组
                output_list = content_json.get('output', [])
                
                # 如果output不是列表，尝试其他可能的结构
                if not isinstance(output_list, list):
                    # 可能是直接的字符串内容
                    if isinstance(output_list, str):
                        # 创建一个默认的新闻项
                        extracted_data = [{
                            'name': f'{job}相关资讯',
                            'summary': output_list,
                            'url': ''
                        }]
                    else:
                        extracted_data = []
                else:
                    # 提取每个条目的name、summary、url
                    extracted_data = []
                    for item in output_list:
                        if isinstance(item, dict):
                            extracted_item = {
                                'name': item.get('name', ''),
                                'summary': item.get('summary', ''),
                                'url': item.get('url', '')
                            }
                            extracted_data.append(extracted_item)
                        elif isinstance(item, str):
                            # 如果是字符串，创建一个简单的新闻项
                            extracted_data.append({
                                'name': f'{job}资讯',
                                'summary': item,
                                'url': ''
                            })
                
            except json.JSONDecodeError:
                # 如果content_str不是JSON格式，创建一个默认的新闻项
                print(f"行业资讯content_str不是JSON格式，直接使用: {content_str}")
                extracted_data = [{
                    'name': f'{job}行业资讯',
                    'summary': content_str,
                    'url': ''
                }]
            
            result = {
                'success': True,
                'data': extracted_data,
                'count': len(extracted_data)
            }
            
            print(f"提取结果: {result}")
            return result
        else:
            error_msg = data.get('message', '未知错误')
            return {
                "success": False, 
                "error": f"API响应失败: {error_msg}", 
                "data": []
            }
            
    except json.JSONDecodeError as e:
        print(f"行业资讯JSON解析错误: {e}")
        return {
            "success": False, 
            "error": f"JSON解析错误: {e}", 
            "data": []
        }
    except http.client.HTTPException as e:
        print(f"行业资讯HTTP连接错误: {e}")
        return {
            "success": False, 
            "error": f"网络连接错误: {e}", 
            "data": []
        }
    except Exception as e:
        print(f"行业资讯处理错误: {e}")
        return {
            "success": False, 
            "error": f"处理错误: {e}", 
            "data": []
        }



def get_study(analysis):
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7359127773433966593""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{analysis}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    try:
        conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
        conn.request(
        "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
        )
        res = conn.getresponse()

        # 读取响应数据
        response_data = res.read().decode("utf-8")
        print(f"API响应原始数据: {response_data}")
        
        # 解析API响应
        data = json.loads(response_data)
        print(f"解析后的API响应: {data}")
        
        # 提取output内容
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            # 获取content字符串
            content_str = data['choices'][0]['delta']['content']
            print(f"获取到的content字符串: {content_str}")
            
            # 检查content_str是否为空
            if not content_str or content_str.strip() == "":
                return {
                    'success': False, 
                    'error': "API返回的内容为空", 
                    'output': "暂时无法生成学习路径，请稍后重试"
                }
            
            # 尝试解析content中的JSON
            try:
                content_json = json.loads(content_str)
                # 提取output
                output = content_json.get('output', '')
                
                if not output:
                    # 如果output为空，尝试直接使用content_str
                    output = content_str
                
            except json.JSONDecodeError:
                # 如果content_str不是JSON格式，直接使用它作为输出
                print(f"content_str不是JSON格式，直接使用: {content_str}")
                output = content_str
            
            # 确保output不为空
            if not output or output.strip() == "":
                output = "根据您的面试表现，建议您继续加强相关技能的学习和实践。"
            
            result = {
                'success': True,
                'output': output
            }
            
            print(f"提取的学习资源: {result}")
            return result
        else:
            error_msg = data.get('message', '未知错误')
            return {
                "success": False, 
                "error": f"API响应失败: {error_msg}", 
                "output": "暂时无法生成学习路径，请稍后重试"
            }
            
    except json.JSONDecodeError as e:
        print(f"JSON解析错误: {e}")
        return {
            "success": False, 
            "error": f"JSON解析错误: {e}", 
            "output": "数据解析失败，请稍后重试"
        }
    except http.client.HTTPException as e:
        print(f"HTTP连接错误: {e}")
        return {
            "success": False, 
            "error": f"网络连接错误: {e}", 
            "output": "网络连接失败，请检查网络后重试"
        }
    except Exception as e:
        print(f"处理错误: {e}")
        return {
            "success": False, 
            "error": f"处理错误: {e}", 
            "output": "系统处理异常，请稍后重试"
        }


def get_message(message):
    API_KEy = "e4ee2f6cbf881a6ad8102631ffc457c6"
    API_SECRET = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
    headers = {
    "Content-Type": "application/json",
    "Accept": "text/event-stream",
    "Authorization": f"Bearer {API_KEy}:{API_SECRET}",
    }

    data = {
        "flow_id": """7358724588905893890""",
        "uid": "123",
        "parameters": {"AGENT_USER_INPUT": f"{message}"},
        "ext": {"bot_id": "adjfidjf", "caller": "workflow"},
        "stream": False,
    }
    payload = json.dumps(data)

    conn = http.client.HTTPSConnection("xingchen-api.xf-yun.com", timeout=120)
    conn.request(
    "POST", "/workflow/v1/chat/completions", payload, headers, encode_chunked=True
    )
    res = conn.getresponse()

    data = json.loads(res.readline().decode("utf-8"))
    print(data)
    
    # 提取并处理返回的内容
    try:
        if data.get('code') == 0 and 'choices' in data and len(data['choices']) > 0:
            # 获取content字符串
            content_str = data['choices'][0]['delta']['content']
            
            result = {
                'success': True,
                'content': content_str,
                'message': '成功获取行业资讯内容'
            }
            
            print(f"提取结果: 成功获取内容，长度: {len(content_str)} 字符")
            return result
        else:
            return {
                "success": False, 
                "error": "API响应失败", 
                "content": "",
                "message": "获取内容失败"
            }
            
    except json.JSONDecodeError as e:
        return {
            "success": False, 
            "error": f"JSON解析错误: {e}", 
            "content": "",
            "message": "数据解析失败"
        }
    except Exception as e:
        return {
            "success": False, 
            "error": f"处理错误: {e}", 
            "content": "",
            "message": "处理过程中发生错误"
        }
    


if __name__ == "__main__":
    message = "算法工程师"
    get_message(message)

