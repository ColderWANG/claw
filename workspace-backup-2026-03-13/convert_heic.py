#!/usr/bin/env python3
"""
HEIC 转 JPG 转换脚本
从飞书下载 HEIC 文件并转换为 JPG
"""

import os
import sys
import requests
from pathlib import Path

# 飞书文件列表
heic_files = [
    {"file_key": "file_v3_00vd_e6d756d6-c3e9-404d-9655-b70ad518278g", "file_name": "1770455496282.heic"},
    {"file_key": "file_v3_00vd_40319757-aa4d-4dfa-bd2f-dd9d58ec80cg", "file_name": "1770459661578.heic"},
    {"file_key": "file_v3_00vd_eee3a0c0-aeaf-4e24-a1d2-c9cfaf3664ag", "file_name": "1765359601417.heic"},
    {"file_key": "file_v3_00vd_e4518054-1230-4935-9b0d-51a32e28cbcg", "file_name": "1770557704137.heic"},
    {"file_key": "file_v3_00vd_50e8d73a-5dd6-4792-9799-0d74b0ee96eg", "file_name": "1771668956171.heic"},
    {"file_key": "file_v3_00vd_a5546a3a-60d2-4415-aa3a-e3361f1fa45g", "file_name": "IMG_9998.HEIC.heic"},
    {"file_key": "file_v3_00vd_db9cf997-de4f-483b-a84d-0cdc71bfba4g", "file_name": "IMG_9961.HEIC.heic"},
]

def convert_heic_to_jpg(input_path, output_path):
    """将 HEIC 转换为 JPG"""
    try:
        from PIL import Image
        import pillow_heif
        
        # 注册 HEIF 支持
        pillow_heif.register_heif_opener()
        
        # 打开并保存
        img = Image.open(input_path)
        img.save(output_path, "JPEG", quality=95)
        print(f"✅ 转换成功: {output_path}")
        return True
    except Exception as e:
        print(f"❌ 转换失败: {e}")
        return False

def main():
    # 创建工作目录
    work_dir = Path("/Users/whope/.openclaw/workspace/heic_convert")
    work_dir.mkdir(exist_ok=True)
    
    input_dir = work_dir / "input"
    output_dir = work_dir / "output"
    input_dir.mkdir(exist_ok=True)
    output_dir.mkdir(exist_ok=True)
    
    print(f"工作目录: {work_dir}")
    print(f"输出目录: {output_dir}")
    print()
    
    # 检查依赖
    try:
        import pillow_heif
        print("✅ pillow-heif 已安装")
    except ImportError:
        print("❌ 需要安装 pillow-heif: pip install pillow-heif")
        sys.exit(1)
    
    print(f"\n共 {len(heic_files)} 个文件待转换\n")
    
    # 注意：实际下载需要使用飞书 API
    # 这里先创建示例说明
    print("⚠️  需要从飞书下载文件，请使用以下方式之一：")
    print("1. 在飞书中右键文件 → 下载到本地")
    print("2. 使用 openclaw feishu 工具下载")
    print()
    print("下载后放到: {input_dir}")
    print("然后运行此脚本进行转换")

if __name__ == "__main__":
    main()
