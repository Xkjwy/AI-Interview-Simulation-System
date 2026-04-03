#!/usr/bin/env python3
# -*-coding:utf-8 -*-
import base64
import ssl
import _thread as thread


import websocket
import jsonpath
from suntone_ise.sample import aipass_client
from suntone_ise.sample import ne_utils
from suntone_ise.data import *

answer = None
# 收到websocket连接建立的处理
def on_open(ws):
    def run():
        # 清除文件
        ne_utils.del_file('./suntone_ise/resource/output')
        # 判断是否是多模请求
        exist_audio = jsonpath.jsonpath(request_data, "$.payload.*.audio")
        exist_video = jsonpath.jsonpath(request_data, "$.payload.*.video")
        multi_mode = True if exist_audio and exist_video else False

        # 获取frame，用于设置发送数据的频率
        frame_rate = None
        if jsonpath.jsonpath(request_data, "$.payload.*.frame_rate"):
            frame_rate = jsonpath.jsonpath(request_data, "$.payload.*.frame_rate")[0]
        time_interval = 40
        if frame_rate:
            time_interval = round((1 / frame_rate) * 1000)

        # 获取待发送的数据
        media_path2data = aipass_client.prepare_req_data(request_data)
        # 发送数据
        aipass_client.send_ws_stream(ws, request_data, media_path2data, multi_mode, time_interval)

    thread.start_new_thread(run, ())


# 收到websocket消息的处理
def on_message(ws, message):
    aipass_client.deal_message(ws, message)
    message = eval(message)
    if message["header"]["status"] == 2:
        text = message["payload"]["result"]["text"]
        text_de = base64.b64decode(text)
        #print("text字段解析结果：\n", str(text_de, "utf-8"))
        global answer
        answer = str(text_de, "utf-8")


# 收到websocket错误的处理
def on_error(ws, error):
    print("### error:", error)


# 收到websocket关闭的处理
def on_close(ws,a,b):
    print("*** 执行结束，连接自动关闭 ***")


def run_tone(audio_path,text):
    # 程序启动的时候设置APPID
    print("正在执行科大讯飞语音评测...")
    request_data['header']['app_id'] = APPId
    # 修改请求参数
    request_data['parameter']['st']['refText'] =text # 不设置参考文本
    request_data['payload']['data']['audio'] = audio_path  # 设置音频路径

    auth_request_url = ne_utils.build_auth_request_url(request_url, "GET", APIKey, APISecret)
    websocket.enableTrace(False)
    ws = websocket.WebSocketApp(auth_request_url, on_message=on_message, on_error=on_error, on_close=on_close)
    ws.on_open = on_open
    ws.run_forever(sslopt={"cert_reqs": ssl.CERT_NONE})
    return answer
