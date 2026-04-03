import http.client
import requests
import time
import hashlib
import base64
import json
import sqlite3
import os
import sys

def process_expression_and_body_language(interview_id):
    """
    处理面部表情与肢体语言

    Args:
        interview_id (int): 面试ID

    Returns:
        str: 在每次结束面试后处理该过程中的面部表情等，的汇集相关评分到interview数据库
    """
    # 面部表情API配置
    URL = "http://tupapi.xfyun.cn/v1/expression"
    APPID = "a984ea4f"
    API_KEY = "17aa4abf111f07c66442408156ded084"

    try:
        # 连接数据库获取截图路径
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT screenshot_path FROM interview_screenshots WHERE interview_id = ?', (interview_id,))
        screenshots = c.fetchall()

        if not screenshots:
            return "没有找到该面试的截图记录"

        # 定义表情统计
        emotion_counts = {
            "其他(非人脸)": 0,
            "其他表情": 0,
            "喜悦": 0,
            "愤怒": 0,
            "悲伤": 0,
            "惊恐": 0,
            "厌恶": 0,
            "中性": 0
        }
        emotion_labels = ["其他(非人脸)", "其他表情", "喜悦", "愤怒", "悲伤", "惊恐", "厌恶", "中性"]
        total_images = len(screenshots)
        success_analyzed = 0

        # 处理每一张截图
        for screenshot in screenshots:
            screenshot_path = screenshot[0]
            if not os.path.exists(screenshot_path):
                continue

            # 获取文件名
            image_name = os.path.basename(screenshot_path)

            # 构建请求头
            header = get_face_header(image_name, file_path=screenshot_path)

            # 读取文件内容
            with open(screenshot_path, 'rb') as f:
                file_content = f.read()

            # 发送请求
            response = requests.post(URL, headers=header, data=file_content)
            result = response.json()

            # 处理结果
            if result.get('code') == 0 and 'data' in result and 'fileList' in result['data']:
                for item in result['data']['fileList']:
                    label = item.get('label')
                    if 0 <= label < len(emotion_labels):
                        emotion_counts[emotion_labels[label]] += 1
                        success_analyzed += 1

        # 计算表情评分
        face_score = calculate_face_expression_score(emotion_counts, success_analyzed)

        # 计算表情比例
        emotion_percentages = {}
        for emotion, count in emotion_counts.items():
            if success_analyzed > 0:
                emotion_percentages[emotion] = round(count / success_analyzed * 100, 2)
            else:
                emotion_percentages[emotion] = 0



        # 将结果保存到interviews表

        c.execute(
            'UPDATE interviews SET face_spark_score = ? WHERE id = ?',
            (face_score, interview_id)
        )
        conn.commit()

        # 生成易读的结果文本
        if success_analyzed > 0:
            dominant_emotion = max(emotion_percentages.items(), key=lambda x: x[1] if x[0] != "其他(非人脸)" else -1)
            result_text = f"面试表情分析结果：总共分析了{success_analyzed}张有效截图。"
            result_text += f"主要表情为「{dominant_emotion[0]}」，占比{dominant_emotion[1]}%。"

            # 添加积极表情分析
            positive_emotions = emotion_percentages.get("喜悦", 0) + emotion_percentages.get("中性", 0)
            result_text += f"积极表情(喜悦+中性)占比{round(positive_emotions, 2)}%。"

            # 添加消极表情分析
            negative_emotions = emotion_percentages.get("愤怒", 0) + emotion_percentages.get("悲伤",
                                                                                             0) + emotion_percentages.get(
                "惊恐", 0) + emotion_percentages.get("厌恶", 0)
            result_text += f"消极表情(愤怒+悲伤+惊恐+厌恶)占比{round(negative_emotions, 2)}%。"
            result_text += f"表情评分：{face_score}分（满分100分）"

            print(f"面试ID {interview_id} 的表情分析结果: {result_text}")
            return result_text
        else:
            return "无法分析面试表情，可能是截图质量问题或API调用失败"

    except Exception as e:
        print(f"处理面试表情时出错: {e}")
        return f"处理面试表情时出错: {str(e)}"
    finally:
        if 'conn' in locals():
            conn.close()


def calculate_face_expression_score(emotion_counts, total_valid):
    """
    计算面部表情评分

    Args:
        emotion_counts (dict): 各种表情的计数
        total_valid (int): 有效分析的图像数

    Returns:
        float: 表情评分（0-100分）
    """
    if total_valid <= 0:
        return 0.0

    # 定义各表情权重 - 积极表情权重高，消极表情权重低
    emotion_weights = {
        "喜悦": 1.0,  # 积极情绪，高分
        "中性": 0.8,  # 较积极，中高分
        "其他表情": 0.5,  # 中性评分
        "其他(非人脸)": 0.0,  # 不计入评分
        "愤怒": 0.3,  # 消极情绪，低分
        "悲伤": 0.4,  # 消极情绪，较低分
        "惊恐": 0.3,  # 消极情绪，低分
        "厌恶": 0.2,  # 强烈消极情绪，极低分
    }

    # 计算加权分数
    weighted_sum = 0
    counted_emotions = 0

    for emotion, count in emotion_counts.items():
        if emotion != "其他(非人脸)":  # 忽略非人脸图片
            weighted_sum += count * emotion_weights[emotion]
            counted_emotions += count

    # 防止除零错误
    if counted_emotions <= 0:
        return 0.0

    # 计算最终得分（0-100分）
    base_score = (weighted_sum / counted_emotions) * 100

    # 应用非线性调整，使得分数分布更合理
    adjusted_score = min(100, max(0, base_score))

    return round(adjusted_score, 2)


def get_face_header(image_name, file_path=None, image_url=None):
    """
    构建面部表情识别API请求头

    Args:
        image_name (str): 图片名称
        file_path (str, optional): 图片文件路径
        image_url (str, optional): 图片URL

    Returns:
        dict: API请求头
    """
    curTime = str(int(time.time()))

    # 构建参数
    if image_url:
        param = {"image_name": image_name, "image_url": image_url}
    else:
        param = {"image_name": image_name}

    param_str = json.dumps(param)
    paramBase64 = base64.b64encode(param_str.encode('utf-8'))

    # API_KEY来自于控制台
    API_KEY = "17aa4abf111f07c66442408156ded084"
    APPID = "a984ea4f"

    m2 = hashlib.md5()
    m2.update((API_KEY + curTime + str(paramBase64, 'utf-8')).encode('utf-8'))
    checkSum = m2.hexdigest()

    header = {
        'X-CurTime': curTime,
        'X-Param': paramBase64,
        'X-Appid': APPID,
        'X-CheckSum': checkSum,
    }
    return header
