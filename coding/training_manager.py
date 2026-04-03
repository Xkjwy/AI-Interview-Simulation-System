import sqlite3
import json
import os
from datetime import datetime
from suntone_ise import data, process
from spark import reply


def save_training_answer(user_id, job_id, question_text, answer_text=None, answer_audio_path=None):
    """
    保存训练问题和答案
    
    Args:
        user_id (int): 用户ID
        job_id (str): 面试ID
        question_text (str): 问题文本
        answer_text (str, optional): 答案文本
        answer_audio_path (str, optional): 音频文件路径
    
    Returns:
        dict: 保存结果
    """
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        c.execute('''
            INSERT INTO training_answers 
            (user_id, job_id, question_text, answer_text, answer_audio_path, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
        ''', (user_id, job_id, question_text, answer_text, answer_audio_path, datetime.now()))
        
        answer_id = c.lastrowid
        conn.commit()
        
        return {
            "success": True,
            "answer_id": answer_id,
            "message": "训练答案保存成功"
        }
        
    except Exception as e:
        return {"error": f"保存训练答案时出错: {str(e)}"}
    finally:
        conn.close()


def calculate_training_speech_score(evaluation_result):
    """
    计算训练语音评测的综合得分
    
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
            "warnings": result.get("warning", [])
        }

        return score_result

    except Exception as e:
        return {"error": f"处理评分数据时出错: {str(e)}"}


def process_training_audio_evaluation(user_id, job_id, audio_file, answer_text, answer_id=None):
    """
    处理训练音频评测
    
    Args:
        user_id (int): 用户ID
        job_id (str): 岗位ID
        audio_file: 音频文件对象
        answer_text (str): 答案文本
    
    Returns:
        dict: 音频评测结果
    """
    try:
        # 保存音频文件
        audio_dir = "static/training_audio"
        os.makedirs(audio_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        audio_filename = f"training_{user_id}_{timestamp}.wav"
        audio_path = os.path.join(audio_dir, audio_filename)
        audio_file.save(audio_path)
        
        # 获取绝对路径
        abs_audio_path = os.path.abspath(audio_path)
        
        # 设置评测参数
        data.ref_Text = answer_text
        data.audio_path = abs_audio_path
        
        print(f"正在处理训练音频: {abs_audio_path}")
        
        # 调用音频评测API
        evaluation_result = process.run_tone(abs_audio_path, answer_text)
        print("音频评测结果:",evaluation_result)
        # 计算评分
        score = calculate_training_speech_score(evaluation_result)
        print(score)
        if "error" in score:
            return {"error": f"音频评测出错: {score['error']}"}
        
        # 更新数据库中的音频评测结果
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 使用answer_id精确更新对应记录
        if answer_id:
            c.execute('''
                UPDATE training_answers 
                SET answer_audio_path = ?, audio_score = ?, audio_evaluation = ?, detailed_scores = ?
                WHERE id = ?
            ''', (audio_path, score["weighted_score"], json.dumps(score), json.dumps(evaluation_result), answer_id))
        else:
            # 兼容旧版本：使用ORDER BY created_at DESC LIMIT 1来更新最新的记录
            c.execute('''
                UPDATE training_answers 
                SET answer_audio_path = ?, audio_score = ?, audio_evaluation = ?, detailed_scores = ?
                WHERE id = (
                    SELECT id FROM training_answers 
                    WHERE user_id = ? AND job_id = ? 
                    ORDER BY created_at DESC 
                    LIMIT 1
                )
            ''', (audio_path, score["weighted_score"], json.dumps(score), json.dumps(evaluation_result), user_id, job_id))
        
        conn.commit()
        conn.close()
        
        return {
            "success": True,
            "audio_score": score["weighted_score"],
            "detailed_scores": score,
            "audio_path": audio_path
        }
        
    except Exception as e:
        return {"error": f"处理训练音频评测时出错: {str(e)}"}


def process_training_text_evaluation(user_id, job_id,  answer_text, event_id=None, answer_id=None):
    """
    处理训练文本评测
    
    Args:
        user_id (int): 用户ID
        job_id (str): 岗位ID
        question_text (str): 问题文本
        answer_text (str): 答案文本
        event_id (str): 事件ID，用于AI评测
    
    Returns:
        dict: 文本评测结果
    """
    try:
        # 调用文本评测API
        print(event_id, answer_text)
        evaluation_result = reply(event_id, answer_text)
        
        # 解析评测结果，提取分数
        text_score = extract_text_score(evaluation_result)
        
        # 更新数据库中的文本评测结果
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 如果evaluation_result是字典，转换为JSON字符串存储
        if isinstance(evaluation_result, dict):
            evaluation_json = json.dumps(evaluation_result, ensure_ascii=False)
        else:
            evaluation_json = evaluation_result
        
        # 使用answer_id精确更新对应记录
        if answer_id:
            c.execute('''
                UPDATE training_answers 
                SET text_score = ?, text_evaluation = ?
                WHERE id = ?
            ''', (text_score, evaluation_json, answer_id))
        else:
            # 兼容旧版本：使用ORDER BY created_at DESC LIMIT 1来更新最新的记录
            c.execute('''
                UPDATE training_answers 
                SET text_score = ?, text_evaluation = ?
                WHERE id = (
                    SELECT id FROM training_answers 
                    WHERE user_id = ? AND job_id = ? 
                    ORDER BY created_at DESC 
                    LIMIT 1
                )
            ''', (text_score, evaluation_json, user_id, job_id))
        
        conn.commit()
        conn.close()
        
        return {
            "success": True,
            "text_score": text_score,
            "text_evaluation": evaluation_result
        }
        
    except Exception as e:
        return {"error": f"处理训练文本评测时出错: {str(e)}"}


def extract_text_score(evaluation_result):
    """
    从文本评测结果中提取分数
    
    Args:
        evaluation_result (str or dict): 评测结果，可能是字符串或字典
    
    Returns:
        float: 提取的分数，如果无法提取则返回0
    """
    try:
        # 如果输入是字典类型（AI返回的结构化数据）
        if isinstance(evaluation_result, dict):
            # 从score字段中提取分数
            scores = evaluation_result.get('score', [])
            names = evaluation_result.get('name', [])
            
            if scores and names:
                # 计算总分数（排除"总分"项）
                total_score = 0
                total_weight = 0
                
                for i, score_str in enumerate(scores):
                    # 跳过"总分"项，只计算具体维度的分数
                    if i < len(names) and names[i] == '总分':
                        continue
                        
                    if isinstance(score_str, str) and '/' in score_str:
                        # 解析 "分数/总分" 格式，如 "25/40"
                        try:
                            current_score, max_score = score_str.split('/')
                            current_score = float(current_score)
                            max_score = float(max_score)
                            if max_score > 0:
                                total_score += current_score
                                total_weight += max_score
                        except ValueError:
                            continue
                
                # 转换为百分制
                if total_weight > 0:
                    return round((total_score / total_weight) * 100, 2)
                else:
                    return 0.0
            else:
                return 0.0
        
        # 如果输入是字符串类型（传统格式）
        elif isinstance(evaluation_result, str):
            import re
            
            # 尝试匹配各种可能的分数格式
            patterns = [
                r'分数[：:](\d+(?:\.\d+)?)',
                r'得分[：:](\d+(?:\.\d+)?)',
                r'评分[：:](\d+(?:\.\d+)?)',
                r'(\d+(?:\.\d+)?)分',
                r'(\d+(?:\.\d+)?)%'
            ]
            
            for pattern in patterns:
                match = re.search(pattern, evaluation_result)
                if match:
                    score = float(match.group(1))
                    # 如果是百分制，直接返回
                    if '%' in pattern:
                        return score
                    else:
                        return score
            
            # 如果没有找到明确的分数，返回默认值
            return 0.0
        
        else:
            # 其他类型，返回默认值
            return 0.0
        
    except Exception as e:
        print(f"提取文本分数时出错: {str(e)}")
        return 0.0


def calculate_final_score(user_id, job_id, answer_id=None):
    """
    计算训练答案的最终得分
    
    Args:
        user_id (int): 用户ID
        job_id (str): 岗位ID
    
    Returns:
        dict: 最终得分结果
    """
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        # 使用answer_id精确查询和更新记录
        if answer_id:
            c.execute('''
                SELECT text_score, audio_score, id 
                FROM training_answers 
                WHERE id = ?
            ''', (answer_id,))
        else:
            # 兼容旧版本：获取最新的文本和音频得分
            c.execute('''
                SELECT text_score, audio_score, id 
                FROM training_answers 
                WHERE user_id = ? AND job_id = ?
                ORDER BY created_at DESC 
                LIMIT 1
            ''', (user_id, job_id))
        
        result = c.fetchone()
        if not result:
            return {"error": "未找到对应的训练答案"}
        
        text_score, audio_score, record_id = result
        text_score = text_score or 0
        audio_score = audio_score or 0
        
        # 计算最终得分（文本占70%，音频占30%）
        final_score = text_score * 0.7 + audio_score * 0.3
        final_score = round(final_score, 2)
        
        # 更新最终得分（使用具体的record_id）
        c.execute('''
            UPDATE training_answers 
            SET final_score = ?
            WHERE id = ?
        ''', (final_score, record_id))
        
        conn.commit()
        conn.close()
        
        return {
            "success": True,
            "final_score": final_score,
            "text_score": text_score,
            "audio_score": audio_score
        }
        
    except Exception as e:
        return {"error": f"计算最终得分时出错: {str(e)}"}


def get_user_training_answers(user_id, limit=10, job_id=None):
    """
    获取用户的训练答案列表
    
    Args:
        user_id (int): 用户ID
        limit (int): 返回记录数限制
        job_id (int, optional): 岗位ID，用于筛选特定岗位的训练记录
    
    Returns:
        dict: 训练答案列表
    """
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        if job_id is not None:
            c.execute('''
                SELECT * FROM training_answers 
                WHERE user_id = ? AND job_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            ''', (user_id, job_id, limit))
        else:
            c.execute('''
                SELECT * FROM training_answers 
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            ''', (user_id, limit))
        
        answers = c.fetchall()
        conn.close()
        
        # 处理text_evaluation字段，如果是JSON字符串则解析为字典
        processed_answers = []
        for answer in answers:
            text_evaluation = answer[9]
            if isinstance(text_evaluation, str) and text_evaluation.strip().startswith('{'):
                try:
                    text_evaluation = json.loads(text_evaluation)
                except (json.JSONDecodeError, ValueError):
                    # 如果解析失败，保持原字符串
                    pass
            
            processed_answers.append({
                "id": answer[0],
                "user_id": answer[1],
                "job_id": answer[2],
                "question_text": answer[3],
                "answer_text": answer[4],
                "answer_audio_path": answer[5],
                "text_score": answer[6],
                "audio_score": answer[7],
                "final_score": answer[8],
                "text_evaluation": text_evaluation,
                "audio_evaluation": answer[10],
                "detailed_scores": answer[11],
                "created_at": answer[12]
            })
        
        return {
            "success": True,
            "answers": processed_answers
        }
        
    except Exception as e:
        return {"error": f"获取训练答案列表时出错: {str(e)}"}


def get_training_answer_details(answer_id, user_id):
    """
    获取训练答案详情
    
    Args:
        answer_id (int): 答案ID
        user_id (int): 用户ID（用于权限验证）
    
    Returns:
        dict: 训练答案详情
    """
    try:
        conn = sqlite3.connect('instance/users.db')
        c = conn.cursor()
        
        c.execute('''
            SELECT * FROM training_answers 
            WHERE id = ? AND user_id = ?
        ''', (answer_id, user_id))
        
        answer = c.fetchone()
        conn.close()
        
        if not answer:
            return {"error": "未找到训练答案或无权限访问"}
        
        # 处理text_evaluation字段，如果是JSON字符串则解析为字典
        text_evaluation = answer[9]
        if isinstance(text_evaluation, str) and text_evaluation.strip().startswith('{'):
            try:
                text_evaluation = json.loads(text_evaluation)
            except (json.JSONDecodeError, ValueError):
                # 如果解析失败，保持原字符串
                pass
        
        return {
            "success": True,
            "answer": {
                "id": answer[0],
                "user_id": answer[1],
                "job_id": answer[2],
                "question_text": answer[3],
                "answer_text": answer[4],
                "answer_audio_path": answer[5],
                "text_score": answer[6],
                "audio_score": answer[7],
                "final_score": answer[8],
                "text_evaluation": text_evaluation,
                "audio_evaluation": answer[10],
                "detailed_scores": answer[11],
                "created_at": answer[12]
            }
        }
        
    except Exception as e:
        return {"error": f"获取训练答案详情时出错: {str(e)}"}