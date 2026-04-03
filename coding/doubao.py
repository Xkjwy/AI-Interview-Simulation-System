def reply(text):
    """
    调用豆包模型获取回复
    :param text: 输入的文本
    :return: 模型的回复
    """
    """
This example describes how to use the workflow interface to chat.
"""

    import os
    from cozepy import COZE_CN_BASE_URL, Coze, TokenAuth

    # 豆包API配置
    coze_api_token = 'cztei_lStagE8zxID8d2crsLpjGReyloin59hpBgcI8Cy0YqEPQzFqfimjWeUWnm68tMLNE'
    coze_api_base = COZE_CN_BASE_URL
    workflow_id = '7549210592432603136'

    # 初始化豆包客户端
    coze = Coze(auth=TokenAuth(token=coze_api_token), base_url=coze_api_base)

    try:
        # 调用工作流获取回复
        workflow = coze.workflows.runs.create(
            workflow_id=workflow_id,
            parameters={
                "content": text
            }
        )
        
        print("workflow.data", workflow.data)
        
        # 提取并返回回复内容
        if workflow.data and hasattr(workflow.data, 'output'):
            output = workflow.data.output
            print("原始输出:", output)
            
            # 尝试解析JSON格式的响应
            try:
                import json
                if isinstance(output, str):
                    # 如果是字符串，尝试解析JSON
                    parsed_data = json.loads(output)
                    if isinstance(parsed_data, dict) and 'words' in parsed_data:
                        return parsed_data['words']
                    else:
                        return output
                elif isinstance(output, dict) and 'words' in output:
                    # 如果已经是字典且包含words字段
                    return output['words']
                else:
                    return str(output)
            except json.JSONDecodeError:
                # 如果不是JSON格式，直接返回原始内容
                return output
        elif workflow.data:
            data_str = str(workflow.data)
            print("workflow.data字符串:", data_str)
            
            # 尝试从字符串中解析JSON
            try:
                import json
                parsed_data = json.loads(data_str)
                if isinstance(parsed_data, dict) and 'words' in parsed_data:
                    return parsed_data['words']
                else:
                    return data_str
            except json.JSONDecodeError:
                return data_str
        else:
            return "抱歉，我现在无法回答您的问题。"
            
    except Exception as e:
        print(f"Coze API调用失败: {e}")
        return f"调用失败: {str(e)}"


reply("你好")
