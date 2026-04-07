import os
import shutil

def move_files_to_direct_subfolders(A_path):
    """
    将A文件夹下所有层级的子文件夹中的文件移动到A的直接子文件夹中
    处理同名文件（优先用所在文件夹名+原文件名，冲突则加数字），删除空文件夹
    
    参数:
        A_path: A文件夹的路径
    """
    # 检查A文件夹是否存在
    if not os.path.exists(A_path) or not os.path.isdir(A_path):
        print(f"A文件夹不存在: {A_path}")
        return
    
    # 获取A的直接子文件夹列表（B级文件夹）
    direct_subfolders = []
    for item in os.listdir(A_path):
        item_path = os.path.join(A_path, item)
        if os.path.isdir(item_path):
            direct_subfolders.append(item_path)
    
    if not direct_subfolders:
        print(f"A文件夹下没有直接子文件夹: {A_path}")
        return
    
    # 收集所有子文件夹(包括B的子文件夹C、D等)中的文件
    all_files = []
    for root, dirs, files in os.walk(A_path):
        # 排除A文件夹本身
        if root == A_path:
            continue
        
        # 检查当前目录是否是A的直接子文件夹
        is_direct_subfolder = root in direct_subfolders
        
        # 如果是深层子文件夹，收集其中的文件
        if not is_direct_subfolder:
            for file in files:
                file_path = os.path.join(root, file)
                # 找到这个文件所属的直接子文件夹(B级)
                current_dir = root
                target_dir = None
                while current_dir != A_path:
                    parent_dir = os.path.dirname(current_dir)
                    if parent_dir == A_path:
                        target_dir = current_dir
                        break
                    current_dir = parent_dir
                
                if target_dir:
                    # 记录文件所在的深层文件夹名（用于重命名）
                    file_origin_folder = os.path.basename(root)
                    all_files.append((file_path, target_dir, file_origin_folder))
    
    # 移动文件到对应的直接子文件夹
    for file_path, target_dir, file_origin_folder in all_files:
        # 获取原文件名
        file_name = os.path.basename(file_path)
        # 优先使用：所在文件夹名 + 原文件名 作为新名称
        new_file_name = f"{file_origin_folder}_{file_name}"
        # 目标路径
        dest_path = os.path.join(target_dir, new_file_name)
        
        # 处理同名文件：如果仍冲突，在文件名后加数字
        counter = 1
        name, ext = os.path.splitext(new_file_name)
        while os.path.exists(dest_path):
            # 构建带数字后缀的新文件名
            conflict_new_name = f"{name}({counter}){ext}"
            dest_path = os.path.join(target_dir, conflict_new_name)
            counter += 1
        
        # 移动文件
        shutil.move(file_path, dest_path)
        print(f"移动文件: {file_path} -> {dest_path}")
    
    # 删除空文件夹（从最深层开始删除）
    for root, dirs, files in os.walk(A_path, topdown=False):
        # 排除A文件夹本身
        if root == A_path:
            continue
            
        if not os.listdir(root):  # 检查文件夹是否为空
            os.rmdir(root)
            print(f"删除空文件夹: {root}")

# 使用示例
if __name__ == "__main__":
    # 请替换为实际的A文件夹路径
    A_folder_path = r"\\192.168.31.182\迅雷下载"  # 这里需要填写A文件夹的实际地址
    
    # 检查A文件夹是否存在
    if not os.path.exists(A_folder_path) or not os.path.isdir(A_folder_path):
        print(f"A文件夹不存在: {A_folder_path}")
    else:
        move_files_to_direct_subfolders(A_folder_path)
        print("操作完成")