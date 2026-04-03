from importlib.metadata import version, PackageNotFoundError

def print_versions():
    """
    打印与 py-feat 库及其主要依赖相关的版本号。
    输出格式为 'package==version'，可直接用于 requirements.txt。
    """
    print("# --- py-feat and its dependencies ---")

    # py-feat 及其主要依赖项的列表 (使用pip安装时的名称)
    packages_to_check = [
        'py-feat',         # 主要的 py-feat 包
        'feat-utils',      # py-feat 的核心工具包
        'numpy',           # 数值计算
        'pandas',          # 数据处理
        'scikit-learn',    # 机器学习工具
        'scipy',           # 科学计算
        'torch',           # 深度学习框架
        'torchvision',     # PyTorch的计算机视觉库
        'Pillow',          # 图像处理
        'matplotlib',      # 绘图
        'requests',        # 用于下载模型
        'tqdm',            # 进度条显示
        'loguru',          # 日志记录
        'opencv-python',   # 计算机视觉库
    ]

    for package_name in packages_to_check:
        try:
            # 获取并以 "==" 格式打印版本号
            ver = version(package_name)
            print(f"{package_name}=={ver}")
        except PackageNotFoundError:
            # 如果库未安装，则打印注释提示
            print(f"# {package_name} (未安装)")

    print("# ------------------------------------")

if __name__ == "__main__":
    print_versions()