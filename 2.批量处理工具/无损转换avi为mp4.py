import os
import subprocess
import multiprocessing
from concurrent.futures import ProcessPoolExecutor, as_completed

# 配置参数
TARGET_FOLDER = r"D:\python\input"
ffmpeg_exe = r"D:\python\ffmpeg\bin\ffmpeg.exe"
# CRF参数：22（画质损失极小，速度比18快）
CRF_VALUE = 22
# 并发进程数：建议设为CPU核心数-1，避免占满资源
MAX_WORKERS = max(1, multiprocessing.cpu_count() - 1)


def check_ffmpeg_exists():
    """检查FFmpeg可执行文件是否存在"""
    if not os.path.exists(ffmpeg_exe):
        raise FileNotFoundError(f"FFmpeg可执行文件不存在：{ffmpeg_exe}")


def get_all_avi_files():
    """遍历文件夹，获取所有AVI文件路径（避免重复遍历）"""
    avi_files = []
    for root, dirs, files in os.walk(TARGET_FOLDER):
        for file in files:
            if file.lower().endswith(".avi"):
                input_file = os.path.join(root, file)
                output_file = os.path.splitext(input_file)[0] + ".mp4"
                # 跳过已存在的MP4文件
                if not os.path.exists(output_file):
                    avi_files.append((input_file, output_file))
    return avi_files


def convert_avi_to_mp4(file_pair):
    """
    单个文件转换函数（适配多进程）
    :param file_pair: (input_path, output_path) 元组
    :return: 转换是否成功（布尔值）
    """
    input_path, output_path = file_pair
    # FFmpeg优化参数
    cmd = [
        ffmpeg_exe,
        "-i", input_path,
        "-c:v", "libx264",
        "-crf", str(CRF_VALUE),
        "-c:a", "aac",
        "-preset", "medium",  # 核心提速：slow→medium
        "-movflags", "+faststart",
        "-y",
        output_path
    ]

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            timeout=3600  # 单个文件超时1小时
        )
        if result.returncode != 0:
            raise Exception(f"转换失败：{result.stderr[:200]}")

        # 校验输出文件有效性
        if os.path.exists(output_path) and os.path.getsize(output_path) > 1024:
            os.remove(input_path)  # 删除原AVI
            return True
        else:
            raise Exception("转换后的MP4文件无效（为空或不存在）")
    except Exception as e:
        # 记录失败原因（不在这里打印，统一在主进程处理）
        return (False, os.path.basename(input_path), str(e)[:200])


def batch_convert_avi_to_mp4():
    """多进程批量转换，实时打印进度统计"""
    # 初始化统计变量
    total_count = 0
    success_count = 0
    completed_count = 0  # 已完成的文件数（成功+失败）

    try:
        # 前置检查
        check_ffmpeg_exists()
        avi_files = get_all_avi_files()

        total_count = len(avi_files)
        if total_count == 0:
            print("⚠️ 未找到需要转换的AVI文件（已跳过已存在的MP4文件）")
            return f"共{total_count}文件，已成功{success_count}文件"

        print(f"📌 发现 {total_count} 个待转换的AVI文件")
        print(f"📌 启用 {MAX_WORKERS} 个并发进程进行转换...\n")

        # 多进程执行转换
        with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
            # 提交所有任务
            future_to_file = {executor.submit(convert_avi_to_mp4, file): file for file in avi_files}

            # 实时处理完成的任务并打印进度
            for future in as_completed(future_to_file):
                completed_count += 1
                result = future.result()

                # 处理转换结果
                if result is True:
                    success_count += 1
                    print(f"✅ 完成 [{completed_count}/{total_count}])
                else:
                    # 失败时打印具体原因
                    is_success, filename, error_msg = result
                    print(f"❌ 失败 [{completed_count}/{total_count}]：{filename} - {error_msg}")
                    print(f"   进度：共{total_count}文件，已成功{success_count}文件")

    except Exception as e:
        print(f"\n❌ 批量转换过程中出现异常：{str(e)}")

    # 最终汇总
    summary = f"共{total_count}文件，已成功{success_count}文件"
    print(f"\n📊 转换任务完成 | {summary}")
    return summary


if __name__ == "__main__":
    print("===== 多进程AVI转MP4（实时进度版）=====")
    final_result = batch_convert_avi_to_mp4()
    print("\n🚀 所有转换任务处理完成！")