from datetime import datetime
import os
import platform
import time
import baostock as bs
import pandas as pd

def get_download_path():
    """根据系统类型返回对应的Downloads路径（自动适配当前用户）"""
    os_type = platform.system()
    try:
        if os_type == "Windows":
            # 自动获取当前Windows用户的Downloads路径（修复硬编码问题）
            return os.path.join(os.path.expanduser("~"), "Downloads")
        elif os_type == "Darwin":  # macOS
            # 自动获取当前macOS用户的Downloads路径（修复硬编码问题）
            return os.path.join(os.path.expanduser("~"), "Downloads")
        else:  # Linux
            return os.path.join(os.path.expanduser("~"), "Downloads")
    except Exception as e:
        # 兜底：如果获取失败，使用当前目录
        print(f"获取Downloads路径失败: {e}，使用当前目录")
        return "./"

# 1. 初始化配置
output_dir = get_download_path()
# 确保输出目录存在（不存在则创建）
os.makedirs(output_dir, exist_ok=True)
# 生成带时间戳的Excel文件名（完整路径）
timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
output_file = os.path.join(output_dir, f"hs300_stocks_{timestamp}.xlsx")

# 2. 登录baostock（增加异常处理）
lg = bs.login()
if lg.error_code != '0':
    print(f"登录失败: {lg.error_msg}")
    exit(1)  # 登录失败直接退出
print(f"登录成功: {lg.error_msg}")

# 3. 获取沪深300成分股数据
rs = bs.query_hs300_stocks()
if rs.error_code != '0':
    print(f"沪深300成分股查询失败: {rs.error_msg}")
    bs.logout()
    exit(1)

# 4. 解析成分股数据
hs300_stocks = []
while rs.error_code == '0' and rs.next():
    hs300_stocks.append(rs.get_row_data())

if not hs300_stocks:
    print("未获取到沪深300成分股数据")
    bs.logout()
    exit(1)

# 5. 转为DataFrame并保留核心字段
result_df = pd.DataFrame(hs300_stocks, columns=rs.fields)
result_df = result_df[["code", "code_name"]].copy()  # copy避免SettingWithCopyWarning
# 关键修改：将列名直接设为中文，新增「上市时间」列（替代原ipo_date）
result_df["上市时间"] = "未知"
result_df["行业"] = "未知"  # 同步将industry改为中文列名「行业」

# 6. 循环获取股票基础信息（增加延迟和异常处理）
total = len(result_df)
for idx, row in result_df.iterrows():
    stock_code = row["code"]
    stock_name = row["code_name"]
    try:
        # 查询股票基础信息
        stock_rs = bs.query_stock_basic(code=stock_code)
        if stock_rs.error_code == '0' and stock_rs.next():
            fields = stock_rs.fields
            stock_data = stock_rs.get_row_data()
            stock_dict = dict(zip(fields, stock_data))
            # 关键修改：更新「上市时间」和「行业」列（对应中文列名）
            result_df.at[idx, "上市时间"] = stock_dict.get("ipoDate", "未知")
            result_df.at[idx, "行业"] = stock_dict.get("industry", "未知")
        # 增加0.1秒延迟，避免触发接口频率限制
        time.sleep(0.1)
        print(f"进度: {idx+1}/{total} | 已处理 {stock_code} {stock_name}")
    except Exception as e:
        print(f"进度: {idx+1}/{total} | 处理失败 {stock_code} {stock_name}: {e}")
        continue

# 7. 保存Excel文件（增加异常处理）
try:
    result_df.to_excel(output_file, index=False)
    print(f"\n数据保存成功！文件路径: {output_file}")
    print(f"共获取 {len(result_df)} 只沪深300成分股数据")
    print(f"输出列名：{list(result_df.columns)}")  # 打印最终列名，方便确认
except Exception as e:
    print(f"\n保存Excel失败: {e}")
    # 兜底：保存为CSV文件
    csv_file = output_file.replace(".xlsx", ".csv")
    result_df.to_csv(csv_file, index=False, encoding="utf-8-sig")
    print(f"已兜底保存为CSV文件: {csv_file}")

# 8. 登出
bs.logout()
print("已登出baostock，程序结束")