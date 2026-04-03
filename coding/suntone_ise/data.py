APPId = "a984ea4f"
APIKey = "e4ee2f6cbf881a6ad8102631ffc457c6"
APISecret = "NTc3ZDFhY2NkMzhlYzM4OWUyYjkyOTUz"
audio_path = "../history/suntone/resource/input/audio/您好，欢迎来到科大讯飞.mp3"
ref_Text= "您好，欢迎来到科大讯飞。"
# 请求数据
request_data = {
	"header":{
		"app_id":"123456",
		"status":0
	},
	"parameter":{
		"st":{
			"lang":"cn",
			"core":"para",
			"refText":"您好，欢迎来到科大讯飞。",
			"result":{
				"encoding":"utf8",
				"compress":"raw",
				"format":"plain"
			}
			# "getParam":0,
			# "attachAudioUrl":0,
			# "vad":0,
			# "seek":0,
			# "ref_length":0,
			# "phoneme_output":0,
			# "slack":0,
			# "scale":0,
			# "precision":0,
			# "refPinyin":"",
			# "serverTimeout":0,
			# "output_rawtext":0,
			# "realtime_feedback":0,
			# "customized_lexicon":"",
			# "phoneme_diagnosis":0,
			# "dict_type":"",
			# "paragraph_need_word_score":0,
		}
	},
	"payload":{
		"data":{
			"encoding":"lame",
			"sample_rate":16000,
			"channels":1,
			"bit_depth":16,
			"status":0,
			"seq":0,
			"audio":audio_path,
			"frame_size":0
		}
	}
}

# 请求地址
request_url = "wss://cn-east-1.ws-api.xf-yun.com/v1/private/s8e098720"

# 用于快速定位响应值

response_path_list = ['$..payload.result', ]