from flask import Blueprint, request, jsonify, session, render_template
import sqlite3
import os
from spark import resume_imporve, resume_ai

# 创建简历优化蓝图
resume_improve_bp = Blueprint('resume_improve', __name__, url_prefix='/resume_improve')

def get_db_connection():
    """获取数据库连接"""
    db_path = os.path.join('instance', 'users.db')
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

@resume_improve_bp.route('/save', methods=['POST'])
def save_resume():
    """
    保存简历内容接口
    """
    try:
        data = request.get_json()
        
        if not data:
            print("错误: 未收到有效的JSON数据")
            return jsonify({'success': False, 'message': '请提供有效的JSON数据'}), 400
        
        resume_id = data.get('resume_id', '')
        content = data.get('content', '')
        
        print(f"收到保存请求 - 简历ID: {resume_id}, 内容长度: {len(content) if content else 0}")
        
        if not resume_id:
            print("错误: 简历ID为空")
            return jsonify({'success': False, 'message': '简历ID不能为空'}), 400
        
        if not content:
            print("错误: 简历内容为空")
            return jsonify({'success': False, 'message': '简历内容不能为空'}), 400
        
        # 验证简历ID是否为有效的整数
        try:
            resume_id = int(resume_id)
        except (ValueError, TypeError):
            print(f"错误: 简历ID格式无效: {resume_id}")
            return jsonify({'success': False, 'message': '简历ID格式无效'}), 400
        
        # 更新数据库中的简历内容
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            
            # 首先检查简历是否存在
            cursor.execute('SELECT id FROM resumes WHERE id = ?', (resume_id,))
            existing_resume = cursor.fetchone()
            
            if not existing_resume:
                print(f"错误: 简历ID {resume_id} 不存在")
                return jsonify({'success': False, 'message': f'简历ID {resume_id} 不存在'}), 404
            
            # 执行更新操作
            cursor.execute(
                'UPDATE resumes SET markdown_content = ? WHERE id = ?',
                (content, resume_id)
            )
            
            if cursor.rowcount == 0:
                print(f"警告: 简历ID {resume_id} 更新失败，没有行被影响")
                return jsonify({'success': False, 'message': '简历更新失败，没有行被影响'}), 500
            
            conn.commit()
            print(f"成功: 简历ID {resume_id} 更新成功，影响了 {cursor.rowcount} 行")
            
            return jsonify({
                'success': True,
                'message': '简历保存成功',
                'resume_id': resume_id,
                'content_length': len(content)
            })
            
        except sqlite3.Error as e:
            print(f"数据库错误: {str(e)}")
            conn.rollback()
            return jsonify({
                'success': False,
                'message': f'数据库错误: {str(e)}'
            }), 500
        finally:
            conn.close()
            
    except Exception as e:
        print(f"服务器错误: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'服务器错误: {str(e)}'
        }), 500

@resume_improve_bp.route('/analyze', methods=['POST'])
def analyze_resume():
    """
    简历分析接口
    接收job_id和resume_id，从数据库获取数据进行分析，并更新数据库
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': '请提供有效的JSON数据'}), 400
        
        job_id = data.get('job_id')
        resume_id = data.get('resume_id')
        
        if not job_id or not resume_id:
            return jsonify({'error': '岗位ID和简历ID不能为空'}), 400
        
        # 从数据库获取岗位信息和简历内容
        conn = get_db_connection()
        
        # 获取岗位描述
        job_row = conn.execute(
            'SELECT title, description FROM jobs WHERE id = ?', 
            (job_id,)
        ).fetchone()
        
        if not job_row:
            conn.close()
            return jsonify({'error': '岗位不存在'}), 404
        
        # 获取简历内容
        resume_row = conn.execute(
            'SELECT markdown_content FROM resumes WHERE id = ?', 
            (resume_id,)
        ).fetchone()
        
        if not resume_row:
            conn.close()
            return jsonify({'error': '简历不存在'}), 404
        
        job_description = f"岗位名称：{job_row['title']}\n岗位描述：{job_row['description']}"
        resume_content = resume_row['markdown_content']
        
        if not resume_content or not job_description:
            conn.close()
            return jsonify({'error': '简历内容或岗位描述为空'}), 400
        
        # 调用简历分析函数
        result = resume_imporve(resume_content, job_description)
        
        if isinstance(result, dict) and 'output' in result and 'fenshu' in result:
            # 更新数据库中的分析结果
            conn.execute(
                'UPDATE resumes SET job_match_score = ?, improvement_suggestions = ? WHERE id = ?',
                (result['fenshu'], result['output'], resume_id)
            )
            conn.commit()
            conn.close()
            
            return jsonify({
                'success': True,
                'data': {
                    'analysis': result['output'],
                    'score': result['fenshu']
                }
            })
        else:
            conn.close()
            return jsonify({
                'success': False,
                'error': '分析失败',
                'data': result
            }), 500
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'服务器错误: {str(e)}'
        }), 500


@resume_improve_bp.route('/reanalyze', methods=['POST'])
def reanalyze_resume():
    """
    重新评测简历接口
    先保存简历内容，然后调用分析接口
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': '请提供有效的JSON数据'}), 400
        
        resume_id = data.get('resume_id')
        job_id = data.get('job_id')
        content = data.get('content', '')
        
        if not resume_id or not job_id:
            return jsonify({'error': '简历ID和岗位ID不能为空'}), 400
        
        if not content.strip():
            return jsonify({'error': '简历内容不能为空'}), 400
        
        # 更新简历内容到数据库
        conn = get_db_connection()
        
        # 验证简历是否存在
        resume_row = conn.execute(
            'SELECT id FROM resumes WHERE id = ?', 
            (resume_id,)
        ).fetchone()
        
        if not resume_row:
            conn.close()
            return jsonify({'error': '简历不存在'}), 404
        
        # 更新简历内容
        conn.execute(
            'UPDATE resumes SET markdown_content = ? WHERE id = ?',
            (content, resume_id)
        )
        conn.commit()
        conn.close()
        
        # 调用分析接口
        analyze_data = {
            'job_id': job_id,
            'resume_id': resume_id
        }
        
        # 内部调用分析函数
        from flask import current_app
        with current_app.test_request_context(
            '/resume_improve/analyze',
            method='POST',
            json=analyze_data
        ):
            analyze_result = analyze_resume()
            
            if hasattr(analyze_result, 'get_json'):
                result_data = analyze_result.get_json()
            else:
                result_data = analyze_result[0].get_json() if isinstance(analyze_result, tuple) else analyze_result
            
            if result_data.get('success'):
                return jsonify({
                    'success': True,
                    'message': '重新评测完成',
                    'match_score': result_data['data']['score'],
                    'suggestions': result_data['data']['analysis']
                })
            else:
                return jsonify({
                    'success': False,
                    'message': result_data.get('error', '分析失败')
                }), 500
        
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'服务器错误: {str(e)}'
        }), 500

@resume_improve_bp.route('/get_analysis', methods=['POST'])
def get_analysis():
    """
    获取简历分析结果接口
    接收job_id和resume_id，返回已存储的分析结果
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'error': '请提供有效的JSON数据'}), 400
        
        job_id = data.get('job_id')
        resume_id = data.get('resume_id')
        
        if not job_id or not resume_id:
            return jsonify({'error': '岗位ID和简历ID不能为空'}), 400
        
        # 从数据库获取分析结果
        conn = get_db_connection()
        try:
            # 获取简历的分析结果
            resume_row = conn.execute(
                'SELECT job_match_score, improvement_suggestions FROM resumes WHERE id = ?', 
                (resume_id,)
            ).fetchone()
            
            if not resume_row:
                return jsonify({'error': '简历不存在'}), 404
            
            # 如果有分析结果，返回数据
            if resume_row['job_match_score'] is not None and resume_row['improvement_suggestions']:
                return jsonify({
                    'success': True,
                    'data': {
                        'score': resume_row['job_match_score'],
                        'analysis': resume_row['improvement_suggestions']
                    }
                })
            else:
                # 如果没有分析结果，返回空数据
                return jsonify({
                    'success': True,
                    'data': {
                        'score': None,
                        'analysis': None
                    }
                })
                
        except sqlite3.Error as e:
            return jsonify({
                'success': False,
                'error': f'数据库错误: {str(e)}'
            }), 500
        finally:
            conn.close()
            
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'服务器错误: {str(e)}'
        }), 500

@resume_improve_bp.route('/get/<int:resume_id>', methods=['GET'])
def get_resume(resume_id):
    """
    获取简历内容接口
    """
    try:
        print(f"获取简历内容请求 - 简历ID: {resume_id}")
        
        conn = get_db_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                'SELECT id, markdown_content FROM resumes WHERE id = ?',
                (resume_id,)
            )
            
            resume = cursor.fetchone()
            
            if not resume:
                print(f"错误: 简历ID {resume_id} 不存在")
                return jsonify({'success': False, 'message': f'简历ID {resume_id} 不存在'}), 404
            
            print(f"成功: 获取简历ID {resume_id} 内容，长度: {len(resume['markdown_content']) if resume['markdown_content'] else 0}")
            
            return jsonify({
                'success': True,
                'data': {
                    'id': resume['id'],
                    'content': resume['markdown_content'] or ''
                }
            })
            
        except sqlite3.Error as e:
            print(f"数据库错误: {str(e)}")
            return jsonify({
                'success': False,
                'message': f'数据库错误: {str(e)}'
            }), 500
        finally:
            conn.close()
            
    except Exception as e:
        print(f"服务器错误: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'服务器错误: {str(e)}'
        }), 500

@resume_improve_bp.route('/test', methods=['GET'])
def test_blueprint():
    """
    测试蓝图是否正常工作
    """
    return jsonify({
        'message': 'Resume Improve Blueprint is working!',
        'blueprint_name': 'resume_improve'
    })

@resume_improve_bp.route('/ai_optimize', methods=['POST'])
def ai_optimize_resume():
    """
    AI优化简历接口
    接收简历内容和岗位信息，调用resume_ai函数生成优化后的简历
    """
    try:
        data = request.get_json()
        
        if not data:
            return jsonify({'success': False, 'message': '请提供有效的JSON数据'}), 400
        
        resume_id = data.get('resume_id')
        job_id = data.get('job_id')
        current_content = data.get('content', '')
        
        if not resume_id or not job_id:
            return jsonify({'success': False, 'message': '简历ID和岗位ID不能为空'}), 400
        
        # 从数据库获取岗位信息
        conn = get_db_connection()
        try:
            # 获取岗位描述
            job_row = conn.execute(
                'SELECT title, description FROM jobs WHERE id = ?', 
                (job_id,)
            ).fetchone()
            
            if not job_row:
                return jsonify({'success': False, 'message': '岗位不存在'}), 404
            
            # 如果没有提供当前内容，从数据库获取
            if not current_content.strip():
                resume_row = conn.execute(
                    'SELECT markdown_content FROM resumes WHERE id = ?', 
                    (resume_id,)
                ).fetchone()
                
                if not resume_row:
                    return jsonify({'success': False, 'message': '简历不存在'}), 404
                
                current_content = resume_row['markdown_content'] or ''
            
            if not current_content.strip():
                return jsonify({'success': False, 'message': '简历内容为空，无法进行AI优化'}), 400
            
            # 构建优化建议
            job_description = f"岗位名称：{job_row['title']}\n岗位描述：{job_row['description']}"
            suggestion = f"请根据以下岗位要求对简历进行AI优化：\n{job_description}\n\n请优化简历内容，使其更好地匹配岗位要求，突出相关技能和经验。"
            
            # 调用AI优化函数
            optimized_result = resume_ai(current_content, suggestion)
            
            # resume_ai函数返回字典格式 {'output': '优化后的内容'}
            if optimized_result and isinstance(optimized_result, dict) and 'output' in optimized_result:
                optimized_content = optimized_result['output']
                if optimized_content and optimized_content.strip():
                    return jsonify({
                        'success': True,
                        'message': 'AI优化完成',
                        'data': {
                            'optimized_content': optimized_content,
                            'original_content': current_content
                        }
                    })
                else:
                    return jsonify({
                        'success': False,
                        'message': 'AI优化返回内容为空',
                        'error': 'AI返回的优化内容为空'
                    }), 500
            else:
                return jsonify({
                    'success': False,
                    'message': 'AI优化失败，请稍后重试',
                    'error': str(optimized_result) if optimized_result else '未知错误'
                }), 500
                
        except sqlite3.Error as e:
            return jsonify({
                'success': False,
                'message': f'数据库错误: {str(e)}'
            }), 500
        finally:
            conn.close()
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'服务器错误: {str(e)}'
        }), 500