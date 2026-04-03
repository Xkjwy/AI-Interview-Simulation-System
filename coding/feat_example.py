import os
# 在导入任何会发起网络请求的库之前，设置环境变量
# 指定使用 Hugging Face 的国内镜像服务器，解决国内网络无法访问的问题
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

# 导入所需模块
from feat import Detector
from PIL import Image
import matplotlib.pyplot as plt

from feat.utils.io import get_resource_path

print(get_resource_path())

# 确保模型目录存在
# py-feat 会自动将模型下载到 ~/.feat/models/
# 您也可以通过环境变量指定自定义路径
# os.environ["FEAT_MODELS_PATH"] = "/path/to/your/models"

# 1. 初始化检测器 (使用新版API)
# 无需指定具体模型名称，库会加载默认的最佳模型
# 您可以指定设备，如 'cpu' 或 'cuda'
print("正在初始化检测器并从镜像下载模型（首次运行可能需要一些时间）...")
# try:
detector = Detector(device="cpu")
print("检测器初始化成功。")
# except Exception as e:
#     print(f"初始化检测器时发生错误: {e}")
#     print("请检查您的网络连接，或确认镜像 'https://hf-mirror.com' 可访问。")
#     exit()


# 2. 加载图像（换成你自己的图像路径）


# 3. 进行识别
# 对于单张图片，推荐使用 detect_image
print("正在处理图像...")
from feat.utils.io import get_test_data_path
from feat.plotting import imshow
import os

# Helper to point to the test data folder

test_data_dir = get_test_data_path()

# Get the full path
single_face_img_path = os.path.join(test_data_dir, "single_face.jpg")

# Plot it
imshow(single_face_img_path)
result = detector.detect_image(single_face_img_path, data_type="image")

print(type(result))  # instace of a Fex class

# Show results
# 检查是否检测到人脸
if result is not None and not result.empty:
    # 4. 打印结果
    print("\n[情绪识别结果]:")
    print(result.emotions)

    print("\n[面部动作单元 (AUs)]:")
    print(result.aus)