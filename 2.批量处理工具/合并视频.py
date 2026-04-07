import os
import subprocess
import glob

# 配置参数
TARGET_FOLDER = r"D:\python\input"
ffmpeg_exe = r"D:\python\ffmpeg\bin\ffmpeg.exe"
# 支持的视频格式（可根据需要添加）
SUPPORTED_FORMATS = ('.mp4', '.mkv', '.avi', '.mov', '.flv', '.ts')
# 输出文件名
OUTPUT_FILE = os.path.join(TARGET_FOLDER, "merged_video.mp4")
# 临时文件列表路径
LIST_FILE = os.path.join(TARGET_FOLDER, "file_list.txt")


def natural_sort_key(s):
    """
    自然排序的辅助函数，确保文件名中的数字按数值排序
    """
    import re
    return [int(text) if text.isdigit() else text.lower() for text in re.split('([0-9]+)', s)]


def merge_videos():
    try:
        # 1. 获取目标文件夹中的所有视频文件
        video_files = []
        for file in glob.glob(os.path.join(TARGET_FOLDER, "*")):
            # 筛选文件且后缀在支持的格式中
            if os.path.isfile(file) and file.lower().endswith(SUPPORTED_FORMATS):
                video_files.append(file)

        if not video_files:
            print("错误：目标文件夹中未找到任何视频文件！")
            return

        # 2. 按文件名自然排序
        video_files.sort(key=natural_sort_key)
        print(f"找到 {len(video_files)} 个视频文件，排序后：")
        for idx, file in enumerate(video_files, 1):
            print(f"{idx}. {os.path.basename(file)}")

        # 3. 生成ffmpeg需要的文件列表文本
        with open(LIST_FILE, 'w', encoding='utf-8') as f:
            for file in video_files:
                # 使用file协议，路径替换为ffmpeg支持的格式
                file_path = f"file '{file.replace('\\', '/')}'"
                f.write(file_path + '\n')

        # 4. 构建ffmpeg命令（无损合并）
        # -c copy 表示直接复制流，不重新编码，实现无损
        # -safe 0 允许使用绝对路径
        cmd = [
            ffmpeg_exe,
            '-f', 'concat',
            '-safe', '0',
            '-i', LIST_FILE,
            '-c', 'copy',
            '-y',  # 覆盖已存在的输出文件
            OUTPUT_FILE
        ]

        # 5. 执行ffmpeg命令
        print("\n开始合并视频...")
        result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')

        # 检查执行结果
        if result.returncode == 0:
            print(f"\n合并成功！输出文件：{OUTPUT_FILE}")
            # 删除临时文件列表
            os.remove(LIST_FILE)
        else:
            print(f"\n合并失败！错误信息：{result.stderr}")

    except Exception as e:
        print(f"\n程序执行出错：{str(e)}")
    finally:
        # 确保临时文件被删除
        if os.path.exists(LIST_FILE):
            os.remove(LIST_FILE)


if __name__ == "__main__":
    merge_videos()