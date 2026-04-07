import baostock as bs
import pandas as pd

#### 登陆系统 ####
lg = bs.login()
# 显示登陆返回信息
print('login respond error_code:' + lg.error_code)
print('login respond  error_msg:' + lg.error_msg)

# 宁德时代股票代码：sz.300750
# 5分钟线指标：date,time,open,high,low,close
rs = bs.query_history_k_data_plus(
    "sz.000002",  # 宁德时代股票代码
    "date,time,open,high,low,close",  # 需要的字段
    start_date='2025-12-19',  # 开始日期
    end_date='2025-12-19',  # 结束日期
    frequency="5",  # 5分钟线
    adjustflag="2"  # 不复权（1：后复权，2：前复权，3：不复权）
)

# 打印查询返回信息
print('query_history_k_data_plus respond error_code:' + rs.error_code)
print('query_history_k_data_plus respond  error_msg:' + rs.error_msg)

#### 处理结果集 ####
data_list = []
while (rs.error_code == '0') and rs.next():
    row_data = rs.get_row_data()
    # 提取原始日期和时间
    date_ori = row_data[0]  # 2025-12-19
    time_ori = row_data[1]  # 09:35:00

    # 1. 处理为Excel可识别的时间格式：2025-12-19 09:35:00（核心需求）
    full_time_excel = f"{date_ori} {time_ori}"  # 直接拼接得到目标格式

    # 2. 可选：保留原指定的长格式时间（20251219093500000），若不需要可删除此部分
    date_str = date_ori.replace('-', '')  # 20251219
    time_str = time_ori.replace(':', '')  # 093500
    full_time_long = f"{date_str}{time_str}000"  # 20251219093500000

    # 组装数据：核心是Excel识别的时间格式，可选保留长格式
    processed_data = [
        full_time_excel,  # 主要时间列：2025-12-19 09:35:00
        # full_time_long,  # 可选：保留长格式列，若不需要则注释/删除
        row_data[2],  # 开盘价
        row_data[5],  # 收盘价
        row_data[3],  # 最高价
        row_data[4]  # 最低价
    ]
    data_list.append(processed_data)

# 构建DataFrame（列名对应处理后的字段）
# 若保留长格式列，需在columns中添加'time_long'
columns = ['time', 'open', 'close', 'high', 'low']
# 若保留长格式列，替换为：columns = ['time', 'time_long', 'open', 'close', 'high', 'low']
result = pd.DataFrame(data_list, columns=columns)

#### 输出结果 ####
# 保存到CSV文件（Excel可直接打开，解决中文乱码）
result.to_csv("D:\\ningde_5min_k_data_20251219.csv", index=False, encoding='utf-8-sig')
# 可选：保存为Excel文件（需安装openpyxl）
# result.to_excel("D:\\ningde_5min_k_data_20251219.xlsx", index=False, engine='openpyxl')

# 打印结果
print(result)

#### 登出系统 ####
bs.logout()