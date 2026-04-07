import os
import subprocess
from pathlib import Path

def get_video_duration(input_path):
    """获取视频总时长（秒）- 适配所有FFmpeg版本"""
    try:
        # ===================== 改这里 =====================
        ffmpeg_exe = r"D:\python\ffmpeg\bin\ffmpeg.exe"  # 你的ffmpeg.exe路径
        # =================================================
        cmd = [
            ffmpeg_exe,
            '-i', input_path,
            '-hide_banner'
        ]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding='utf-8'
        )
        # 解析时长
        stderr_output = result.stderr
        for line in stderr_output.split('\n'):
            if 'Duration:' in line:
                duration_str = line.split('Duration: ')[1].split(',')[0].strip()
                h, m, s = duration_str.split(':')
                total_seconds = float(h) * 3600 + float(m) * 60 + float(s)
                return total_seconds
        print(f"未在 {input_path} 中解析到时长")
        return None
    except Exception as e:
        print(f"获取 {input_path} 时长失败：{e}")
        return None

def crop_video(input_path, output_path, start_seconds, end_seconds):
    """无损裁剪视频"""
    crop_duration = end_seconds - start_seconds
    if crop_duration <= 0:
        print(f"裁剪时长无效：起始时间 {start_seconds} ≥ 结束时间 {end_seconds}")
        return False

    try:
        # ===================== 改这里 =====================
        ffmpeg_exe = r"D:\python\ffmpeg\bin\ffmpeg.exe"  # 你的ffmpeg.exe路径
        # =================================================
        cmd = [
            ffmpeg_exe,
            '-ss', str(start_seconds),
            '-i', input_path,
            '-to', str(crop_duration),
            '-c:v', 'copy',
            '-c:a', 'copy',
            '-avoid_negative_ts', 'make_zero',
            '-y',
            output_path
        ]
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding='utf-8'
        )
        if result.returncode != 0:
            print(f"裁剪失败 {input_path}：{result.stderr}")
            return False
        print(f"裁剪成功：{output_path}")
        return True
    except Exception as e:
        print(f"裁剪异常 {input_path}：{e}")
        return False

def batch_crop_videos(folder_path, start_seconds=5, end_offset=5, video_extensions=('.mp4', '.mov', '.avi', '.mkv', '.flv')):
    folder = Path(folder_path)
    if not folder.exists():
        print(f"文件夹不存在：{folder_path}")
        return

    for file in folder.iterdir():
        print(f"检测到文件：{file}")
        if file.is_dir() or file.suffix.lower() not in video_extensions:
            continue

        total_duration = get_video_duration(str(file))
        if total_duration is None:
            continue

        actual_end = max(total_duration - end_offset, start_seconds + 1)
        if actual_end <= start_seconds:
            print(f"{file.name} 时长过短，无法裁剪")
            continue

        output_name = f"{file.stem}_1{file.suffix}"
        output_path = folder / output_name
        crop_video(str(file), str(output_path), start_seconds, actual_end)

if __name__ == "__main__":
    # 固定配置
    TARGET_FOLDER = r"\\192.168.31.182\d盘\python处理"
    REMOVE_START = 74  # 去开头秒数
    REMOVE_END = 0    # 去结尾秒数

    batch_crop_videos(
        folder_path=TARGET_FOLDER,
        start_seconds=REMOVE_START,
        end_offset=REMOVE_END
    )
    print("批量裁剪完成！")