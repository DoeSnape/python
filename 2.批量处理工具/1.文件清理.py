import os
import shutil

network_path = r"\\192.168.31.182\d盘\python处理"

def remove_dot_files_folders_and_html(path):
    # 第一步：遍历所有内容（自底向上）
    for root, dirs, files in os.walk(path, topdown=False):
        # 删除 .html 文件 + 所有以 '.' 开头的文件（如 ._xxx.jpg, .DS_Store 等）
        for file in files:
            if file.lower().endswith('.html') or file.lower().endswith('.db') or file.startswith('.'):
                file_path = os.path.join(root, file)
                try:
                    os.remove(file_path)
                    print(f"已删除文件: {file_path}")
                except Exception as e:
                    print(f"无法删除文件 {file_path}: {e}")

        # 删除以 '.' 开头的文件夹
        for dir_name in dirs[:]:
            if dir_name.startswith('.'):
                dir_path = os.path.join(root, dir_name)
                try:
                    shutil.rmtree(dir_path)
                    print(f"已删除 .开头文件夹: {dir_path}")
                except Exception as e:
                    print(f"无法删除文件夹 {dir_path}: {e}")

    # 第二步：递归删除空文件夹
    def remove_empty_dirs(path):
        removed = True
        while removed:
            removed = False
            for root, dirs, files in os.walk(path, topdown=False):
                for d in dirs:
                    dir_path = os.path.join(root, d)
                    if not os.listdir(dir_path):
                        try:
                            os.rmdir(dir_path)
                            print(f"已删除空文件夹: {dir_path}")
                            removed = True
                        except Exception as e:
                            print(f"无法删除空文件夹 {dir_path}: {e}")

    remove_empty_dirs(path)

if __name__ == "__main__":
    if not os.path.exists(network_path):
        print(f"路径不存在: {network_path}")
    else:
        remove_dot_files_folders_and_html(network_path)
        print("清理完成！")