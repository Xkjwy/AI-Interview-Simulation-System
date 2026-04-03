import http.client
import requests
import time
import hashlib
import base64
import json
import sqlite3
import os
from suntone_ise import data,process
import sys
def calculate_speech_score(evaluation_result):
    """
    计算语音评测的综合得分

    Args:
        evaluation_result (str): 评测结果JSON字符串

    Returns:
        dict: 包含总分和各维度得分的字典
    """
    # 如果输入是字符串，转换为JSON对象
    if isinstance(evaluation_result, str):
        try:
            result_data = json.loads(evaluation_result)
        except json.JSONDecodeError:
            return {"error": "无效的JSON数据"}
    else:
        result_data = evaluation_result

    # 提取各维度得分
    try:
        result = result_data.get("result", {})
        overall = result.get("overall", 0)  # 总体得分
        pronunciation = result.get("pronunciation", 0)  # 发音得分
        tone = result.get("tone", 0)  # 语调得分
        rhythm = result.get("rhythm", 0)  # 节奏得分
        fluency = result.get("fluency", 0)  # 流利度得分
        integrity = result.get("integrity", 0)  # 完整度得分
        speed = result.get("speed", 0)  # 语速

        # 句子级别评分
        sentences = result.get("sentences", [])
        sentence_scores = []

        for sentence in sentences:
            sentence_scores.append({
                "text": sentence.get("sentence", ""),
                "overall": sentence.get("overall", 0),
                "pronunciation": sentence.get("overall_pron", 0),
                "tone": sentence.get("tone", 0)
            })

        # 设置权重计算加权得分
        weights = {
            "pronunciation": 0.05,  # 发音占5%
            "tone": 0.1,  # 语调占10%
            "rhythm": 0.10,  # 节奏占10%
            "fluency": 0.4,  # 流利度占40%
            "integrity": 0.35  # 完整度占35%
        }

        # 计算加权得分
        weighted_score = (
                pronunciation * weights["pronunciation"] +
                tone * weights["tone"] +
                rhythm * weights["rhythm"] +
                fluency * weights["fluency"] +
                integrity * weights["integrity"]
        )

        # 四舍五入到整数
        weighted_score = round(weighted_score)

        # 构建返回结果
        score_result = {
            "overall": overall,  # API返回的原始总分
            "weighted_score": weighted_score,  # 我们计算的加权总分
            "pronunciation": pronunciation,
            "tone": tone,
            "rhythm": rhythm,
            "fluency": fluency,
            "integrity": integrity,
            "speed": speed,
            "sentence_scores": sentence_scores,
            "warnings": result.get("warning", [])
        }

        return score_result

    except Exception as e:
        return {"error": f"处理评分数据时出错: {str(e)}"}


def process_interview_audio_score(interview_id):
    """
    处理面试音频评分

    Args:
        interview_id (int): 面试ID

    Returns:
        dict: 面试音频评分结果
    """
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        c.execute('SELECT id, answer_audio_path,answer_text FROM interview_answers WHERE interview_id = ? AND answer_text IS NOT NULL', (interview_id,))
        audio_records = c.fetchall()

        # print(f"Found {len(audio_records)} audio records for interview ID {interview_id}")
        # print("Audio records:", audio_records)

        if not audio_records:
            print(f"未找到面试ID {interview_id} 的音频记录")
            return {"error": "未找到面试音频记录"}

        total_scores = {
            "overall": 0,
            "pronunciation": 0,
            "tone": 0,
            "rhythm": 0,
            "fluency": 0,
            "integrity": 0,
            "answers_evaluated": 0
        }

        answer_scores = []

        for record in audio_records:
            answer_id, audio_path,answer_text = record
            # print(answer_text)
            # print(f"Processing answer ID {answer_id} with audio path: {audio_path}")
            # 调用评测API获取评测结果

            nomalize_audio_path="../"+ audio_path
            abs_audio_path = os.path.abspath(audio_path)
            #print(f"Absolute audio path: { abs_audio_path}")
            data.ref_Text = answer_text
            data.audio_path = abs_audio_path
            #print(answer_text)
            print("正在处理音频:", abs_audio_path)
            # print( data.ref_Text)
            # print(data.audio_path)

            evaluation_result = process.run_tone(abs_audio_path ,answer_text)

            # 计算评分
            score = calculate_speech_score(evaluation_result)
            #print("得分结果:", score)
            # 如果评分出错，跳过此答案
            if "error" in score:
                print(f"Error processing answer ID {answer_id}: {score['error']}")
                continue

            # 累加各维度分数
            total_scores["overall"] += score["overall"]
            total_scores["pronunciation"] += score["pronunciation"]
            total_scores["tone"] += score["tone"]
            total_scores["rhythm"] += score["rhythm"]
            total_scores["fluency"] += score["fluency"]
            total_scores["integrity"] += score["integrity"]
            total_scores["answers_evaluated"] += 1

            # 存储此答案的评分
            answer_scores.append({
                "answer_id": answer_id,
                "audio_path": audio_path,
                "scores": score
            })


            #print(f"Answer ID {answer_id} scores: {score}")

            # #将评分结果保存到数据库，这是将每一条语音的得分保存，这里暂时注释掉了，我感觉单条语音的得分有没有都可以，而且没加数据库字段，我就暂时没改。
            # c.execute('''
            #     UPDATE interview_answers
            #     SET audio_score = ?
            #     WHERE id = ?
            # ''', (json.dumps(score), answer_id))

        conn.commit()

        # 计算平均分
        if total_scores["answers_evaluated"] > 0:
            avg_count = total_scores["answers_evaluated"]
            avg_scores = {
                "overall": round(total_scores["overall"] / avg_count, 1),
                "pronunciation": round(total_scores["pronunciation"] / avg_count, 1),
                "tone": round(total_scores["tone"] / avg_count, 1),
                "rhythm": round(total_scores["rhythm"] / avg_count, 1),
                "fluency": round(total_scores["fluency"] / avg_count, 1),
                "integrity": round(total_scores["integrity"] / avg_count, 1)
            }


            # 存储总体评分结果到数据库
            c.execute('''
                UPDATE interviews
                SET audio_score = ?, audio_pronunciation_score = ?, audio_fluency_score = ?, 
                    audio_tone_score = ?, audio_rhythm_score = ?, audio_integrity_score = ?
                WHERE id = ?
            ''', (avg_scores["overall"], avg_scores["pronunciation"], avg_scores["fluency"], 
                  avg_scores["tone"], avg_scores["rhythm"], avg_scores["integrity"], interview_id))
            conn.commit()
            print(f"面试ID {interview_id} 的音频评分结果: {avg_scores}")

            return {
                "success": True,
                "average_scores": avg_scores,
                "total_evaluated": total_scores["answers_evaluated"],
                "answer_details": answer_scores
            }
        else:
            return {"error": "没有有效的音频文件可评估"}

    except Exception as e:
        conn.rollback()
        return {"error": f"处理面试音频评分时出错: {str(e)}"}
    finally:
        conn.close()
