import datetime
import os
import sqlite3
from typing import List, Tuple
import numpy as np
import pandas as pd

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

from feat import Detector
from PIL import Image
import matplotlib.pyplot as plt
import os

def feat_init():
    try:
        # 使用 logging 或者直接返回，避免 print 导致的 I/O 错误
        detector = Detector(device="cpu")
        return detector
    except Exception as e:
        # 直接抛出异常，让上层处理
        raise Exception(f"初始化检测器时发生错误: {e}")


def evaluate_emotion_score(emotions: pd.DataFrame) -> float:
    """根据单张图片的情绪数据计算得分"""
    try:
        # 提取主要情绪的置信度
        positive_score = emotions['happiness'].iloc[0] or 0
        neutral_score = emotions['neutral'].iloc[0] or 0
        negative_score = emotions[['anger', 'disgust', 'fear', 'sadness', 'surprise']].max(axis=1).iloc[0] or 0

        # 简单的加权计分：鼓励积极和中性，惩罚消极
        score = (positive_score * 100) + (neutral_score * 60) - (negative_score * 80)
        return max(0, min(100, score))  # 保证分数在0-100之间
    except Exception as e:
        # 返回默认分数，避免 print 导致的 I/O 错误
        return 50.0  # 返回默认分数


def generate_emotion_feedback(score: float) -> str:
    """根据情绪得分生成评价文本"""
    if score >= 80:
        return "情绪积极正面，展现了高度的热情和自信。"
    elif score >= 60:
        return "情绪平稳，表现出专业和冷静的态度。"
    else:
        return "情绪略显消极或紧张，建议适当放松。"


def evaluate_au_score(aus: pd.DataFrame) -> float:
    """根据面部动作单元(AU)计算得分，评估放松程度"""
    try:
        # 关注与微笑和紧张相关的AU
        smile_au = aus[['AU06', 'AU12']].mean(axis=1).iloc[0] or 0  # AU06:眼角, AU12:嘴角上扬
        tension_au = aus[['AU04', 'AU07', 'AU23']].mean(axis=1).iloc[0] or 0  # AU04:皱眉, AU07:眼睑紧绷, AU23:嘴唇紧抿

        # 计分：鼓励微笑，惩罚紧张
        score = 50 + (smile_au * 50) - (tension_au * 50)
        return max(0, min(100, score))
    except Exception as e:
        # 返回默认分数，避免 print 导致的 I/O 错误
        return 50.0  # 返回默认分数


def generate_au_feedback(score: float) -> str:
    """根据AU得分生成评价文本"""
    if score >= 80:
        return "面部肌肉放松，表情自然真诚，亲和力强。"
    elif score >= 60:
        return "面部表情基本自然，无明显紧张迹象。"
    else:
        return "面部肌肉有紧绷迹象，可能反映出内心的紧张感。"


def summarize_results(emotion_scores: List, au_scores: List) -> Tuple[float,float,float, str]:
    """在循环外进行汇总评价"""
    if not emotion_scores:
        return 0, 0, 0, "未能分析任何有效截图，无法生成汇总报告。"

    # 计算平均分
    avg_emotion_score = np.mean(emotion_scores)
    avg_au_score = np.mean(au_scores)

    # 综合评分（可调整权重）
    final_score = avg_emotion_score * 0.6 + avg_au_score * 0.4

    # 生成汇总评价
    summary = f"综合分析报告 (基于 {len(emotion_scores)} 张有效截图):\n"
    summary += generate_emotion_feedback(avg_emotion_score)+"\n"
    summary += generate_au_feedback(avg_au_score)+"\n"
    if final_score >= 80:
        summary += "【综合评价】: 整体表现非常出色，情绪积极，表情自然，展现了极高的专业素养和自信心。"
    elif final_score >= 60:
        summary += "【综合评价】: 整体表现良好，情绪稳定，表情得体，给面试官留下了积极的印象。"
    else:
        summary += "【综合评价】: 表现尚可，但在情绪控制或表情自然度方面有提升空间，建议未来面试中更加注意放松。"

    return avg_emotion_score, avg_au_score,final_score, summary


def save_screenshot_analysis(conn, file_path, emotion_score, au_score):
    """保存截图分析结果到数据库"""
    try:
        c = conn.cursor()
        normalized_path = file_path.replace('/', '\\')
        #
        c.execute('''
                       UPDATE interview_screenshots 
                       SET emotion_score = ?, AU_score = ?
                       WHERE screenshot_path = ?
                   ''', (emotion_score, au_score, normalized_path))

        # 获取插入记录的ID
        conn.commit()
    except Exception as e:
        # 静默处理错误，避免 print 导致的 I/O 错误
        return None
def feat_detect(interview_id):
    detector = feat_init()
    # 使用 f-string 根据 interview_id 动态生成文件夹路径
    folder_path = f"user_data/screenshots/interview_{interview_id}"

    # 检查文件夹是否存在
    if not os.path.isdir(folder_path):
        # 静默返回，避免 print 导致的 I/O 错误
        return
    conn = sqlite3.connect('instance/users.db')
    emotion_scores = []
    emotion_feedbacks = []
    au_scores = []
    au_feedbacks = []
    for file_name in os.listdir(folder_path):
        if file_name.endswith(".jpg") or file_name.endswith(".png"):
            img_path = os.path.join(folder_path, file_name)
            # 移除 print 语句，避免 I/O 错误
            result = detector.detect_image(img_path, data_type="image")
            #result = detector.detect(img_path, data_type="image")# 改回去了
            if result is not None and not result.empty:
                # print(f"\n[情绪识别结果] for {file_name}:")
                # print(result.emotions)

                e_score = evaluate_emotion_score(result.emotions)
                e_feedback = generate_emotion_feedback(e_score)
                emotion_scores.append(e_score)
                emotion_feedbacks.append(e_feedback)
                # print(f"  - 情绪得分: {e_score:.1f}, 评价: {e_feedback}")

                # print(f"\n[面部动作单元 (AUs)] for {file_name}:")
                # print(result.aus)
                # 2. 评估面部动作单元
                a_score = evaluate_au_score(result.aus)
                a_feedback = generate_au_feedback(a_score)
                au_scores.append(a_score)
                au_feedbacks.append(a_feedback)
                # print(f"  - 表情得分: {a_score:.1f}, 评价: {a_feedback}")

                save_screenshot_analysis(conn, img_path, e_score, a_score)
            # else:
                # 移除 print 语句，避免 I/O 错误
    # 汇总所有结果
    # print("\n--- 所有截图处理完毕，生成汇总报告 ---")
    avg_emotion_score, avg_au_score,feat_final_score, summary_report = summarize_results(emotion_scores, au_scores)

    conn = sqlite3.connect('instance/users.db')
    c = conn.cursor()

    c.execute(
        'UPDATE interviews SET feat_final_score = ?,feat_emotion_score=?,feat_au_score=?,feat_evaluation=?  WHERE id = ?',
        (feat_final_score,avg_emotion_score,avg_au_score,summary_report, interview_id)
    )
    conn.commit()
    c.close()

    # 移除 print 语句，避免 I/O 错误