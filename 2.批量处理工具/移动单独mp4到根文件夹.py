import os
import shutil

def move_single_mp4_to_root(root_folder):
    """
    检查指定根文件夹的所有子文件夹，将仅含一个MP4文件的子文件夹中的MP4移动到根目录，
    并删除所有空文件夹（包括原本为空的文件夹和移动文件后产生的空文件夹）；
    若子文件夹包含多个文件/文件夹则不处理。
    
    参数:
        root_folder: 根文件夹路径（绝对路径或相对路径）
    """
    # 验证根文件夹是否存在
    if not os.path.isdir(root_folder):
        print(f"错误：根文件夹不存在 - {root_folder}")
        return
    
    # 记录处理结果
    moved_files = []
    deleted_folders = []
    
    # 第一步：处理MP4文件移动逻辑
    print("=== 开始处理MP4文件移动 ===")
    for folder_name in os.listdir(root_folder):
        subfolder_path = os.path.join(root_folder, folder_name)
        
        # 只处理目录（跳过文件）
        if not os.path.isdir(subfolder_path):
            continue
        
        try:
            # 获取子文件夹内的所有文件（不包含子目录）
            files_in_subfolder = [
                f for f in os.listdir(subfolder_path)
                if os.path.isfile(os.path.join(subfolder_path, f))
            ]
            
            # 筛选MP4文件（不区分大小写）
            mp4_files = [
                f for f in files_in_subfolder
                if f.lower().endswith('.mp4')
            ]
            
            # 条件：仅存在一个文件，且该文件是MP4
            if len(files_in_subfolder) == 1 and len(mp4_files) == 1:
                mp4_filename = mp4_files[0]
                mp4_source = os.path.join(subfolder_path, mp4_filename)
                mp4_dest = os.path.join(root_folder, mp4_filename)
                
                # 处理目标路径重名问题
                if os.path.exists(mp4_dest):
                    name, ext = os.path.splitext(mp4_filename)
                    counter = 1
                    while os.path.exists(os.path.join(root_folder, f"{name}_{counter}{ext}")):
                        counter += 1
                    mp4_dest = os.path.join(root_folder, f"{name}_{counter}{ext}")
                    print(f"警告：根目录已存在 {mp4_filename}，将重命名为 {os.path.basename(mp4_dest)}")
                
                # 移动MP4文件到根目录
                shutil.move(mp4_source, mp4_dest)
                moved_files.append((mp4_source, mp4_dest))
                print(f"已移动：{mp4_source} -> {mp4_dest}")
                
                # 删除移动文件后产生的空文件夹
                if not os.listdir(subfolder_path):
                    os.rmdir(subfolder_path)
                    deleted_folders.append(subfolder_path)
                    print(f"已删除空文件夹：{subfolder_path}")
            else:
                print(f"不处理：{subfolder_path} "
                      f"(总文件数：{len(files_in_subfolder)}, MP4文件数：{len(mp4_files)})")
        
        except PermissionError:
            print(f"错误：没有权限访问文件夹 - {subfolder_path}")
        except Exception as e:
            print(f"错误：处理文件夹 {subfolder_path} 时发生异常 - {str(e)}")
    
    # 第二步：额外扫描并删除根文件夹下所有空文件夹（包括原本就为空的）
    print("\n=== 开始扫描并删除所有空文件夹 ===")
    for folder_name in os.listdir(root_folder):
        subfolder_path = os.path.join(root_folder, folder_name)
        
        # 只处理目录，且未被之前的步骤删除过
        if os.path.isdir(subfolder_path) and subfolder_path not in deleted_folders:
            try:
                # 检查文件夹是否为空（不递归检查子目录，仅当前目录）
                if not os.listdir(subfolder_path):
                    os.rmdir(subfolder_path)
                    deleted_folders.append(subfolder_path)
                    print(f"已删除空文件夹：{subfolder_path}")
                else:
                    # 可选：如果需要递归删除深层空文件夹，取消下面的注释
                    # delete_empty_subfolders(subfolder_path, deleted_folders)
                    pass
            except PermissionError:
                print(f"错误：没有权限删除文件夹 - {subfolder_path}")
            except Exception as e:
                print(f"错误：删除文件夹 {subfolder_path} 时发生异常 - {str(e)}")
    
    # 输出处理总结
    print("\n" + "="*50)
    print(f"处理完成！")
    print(f"成功移动 {len(moved_files)} 个MP4文件")
    print(f"成功删除 {len(deleted_folders)} 个空文件夹")
    if moved_files:
        print("\n移动详情：")
        for src, dest in moved_files:
            print(f"  从：{src}")
            print(f"  到：{dest}")
    if deleted_folders:
        print("\n删除的空文件夹：")
        for folder in deleted_folders:
            print(f"  - {folder}")

def delete_empty_subfolders(folder_path, deleted_folders):
    """
    递归删除文件夹下的所有空子文件夹（可选功能）
    参数:
        folder_path: 要扫描的文件夹路径
        deleted_folders: 记录已删除文件夹的列表
    """
    for root, dirs, files in os.walk(folder_path, topdown=False):
        for dir_name in dirs:
            dir_path = os.path.join(root, dir_name)
            if not os.listdir(dir_path):
                try:
                    os.rmdir(dir_path)
                    deleted_folders.append(dir_path)
                    print(f"已递归删除空文件夹：{dir_path}")
                except Exception as e:
                    print(f"错误：递归删除文件夹 {dir_path} 时发生异常 - {str(e)}")

# -------------------------- 配置区域 --------------------------
root_directory = r"\\192.168.31.182\ssd盘\BT下载\隐身的名字.Vanished.Name.S01E02.2026.2160p.WEB-DL.DV.H.265.25fps.10bit.DDP.5.1-CSWEB"
# ---------------------------------------------------------------

if __name__ == "__main__":
    move_single_mp4_to_root(root_directory)