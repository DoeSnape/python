import os


def rename_exe_to_mp4(folder_path):
    """
    将指定文件夹下所有.exe后缀的文件重命名为.mp4后缀

    Args:
        folder_path (str): 目标文件夹路径
    """
    # 检查文件夹是否存在
    if not os.path.exists(folder_path):
        print(f"错误：文件夹 {folder_path} 不存在！")
        return

    # 遍历文件夹中的所有文件
    for filename in os.listdir(folder_path):
        # 拼接完整的文件路径
        old_file_path = os.path.join(folder_path, filename)

        # 跳过文件夹，只处理文件
        if os.path.isdir(old_file_path):
            continue

        # 分离文件名和后缀
        file_name, file_ext = os.path.splitext(filename)

        # 只处理.exe后缀的文件
        if file_ext.lower() == '.exe':
            # 构建新的文件名和路径
            new_filename = f"{file_name}.mp4"
            new_file_path = os.path.join(folder_path, new_filename)

            try:
                # 执行重命名操作
                os.rename(old_file_path, new_file_path)
                print(f"成功重命名：{filename} -> {new_filename}")
            except Exception as e:
                print(f"重命名失败 {filename}：{str(e)}")


# 定义目标文件夹路径（注意使用原始字符串r避免转义，或用双反斜杠）
target_folder = r"D:\python\解压"

# 调用函数执行重命名
if __name__ == "__main__":
    rename_exe_to_mp4(target_folder)