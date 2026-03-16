#!/bin/bash
# HEIC 批量转 JPG 脚本
# 使用方法：把 HEIC 文件放在 input 文件夹，然后运行此脚本

INPUT_DIR="/Users/whope/.openclaw/workspace/heic_convert/input"
OUTPUT_DIR="/Users/whope/.openclaw/workspace/heic_convert/output"

# 创建目录
mkdir -p "$INPUT_DIR" "$OUTPUT_DIR"

echo "=========================================="
echo "🖼️  HEIC 批量转 JPG 工具"
echo "=========================================="
echo ""
echo "输入目录: $INPUT_DIR"
echo "输出目录: $OUTPUT_DIR"
echo ""

# 检查是否有 HEIC 文件
heic_count=$(find "$INPUT_DIR" -name "*.HEIC" -o -name "*.heic" | wc -l)

if [ "$heic_count" -eq 0 ]; then
    echo "⚠️  未找到 HEIC 文件"
    echo ""
    echo "请把 HEIC 文件放到: $INPUT_DIR"
    echo "然后重新运行此脚本"
    exit 1
fi

echo "找到 $heic_count 个 HEIC 文件"
echo "开始转换..."
echo ""

# 使用 macOS sips 命令转换
converted=0
failed=0

for file in "$INPUT_DIR"/*.HEIC "$INPUT_DIR"/*.heic; do
    if [ -f "$file" ]; then
        filename=$(basename "$file")
        name_without_ext="${filename%.*}"
        output_file="$OUTPUT_DIR/${name_without_ext}.jpg"
        
        echo -n "转换: $filename ... "
        
        if sips -s format jpeg "$file" --out "$output_file" > /dev/null 2>&1; then
            echo "✅ 成功"
            ((converted++))
        else
            echo "❌ 失败"
            ((failed++))
        fi
    fi
done

echo ""
echo "=========================================="
echo "转换完成!"
echo "成功: $converted 个"
echo "失败: $failed 个"
echo "输出位置: $OUTPUT_DIR"
echo "=========================================="
