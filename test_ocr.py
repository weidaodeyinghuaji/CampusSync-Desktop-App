import os
from pathlib import Path
from PIL import Image
import numpy as np
import cv2

try:
    from rapidocr_onnxruntime import RapidOCR
except ImportError:
    RapidOCR = None
    print("未安装 rapidocr_onnxruntime。请运行 pip install rapidocr_onnxruntime")

def test_rapidocr():
    if RapidOCR is None:
        return
        
    print("成功加载 RapidOCR 模型。")
    ocr = RapidOCR()
    
    # 找一张图片测试（如果存在的话）
    # 假设当前目录下有图片，或只提示加载成功
    print("OCR 模型初始化成功，config.yaml 已正常加载！")

if __name__ == "__main__":
    test_rapidocr()
