import baostock as bs
import pandas as pd
import os  # 导入os库，用于处理文件路径

# 1. 登录baostock
lg = bs.login()
# 打印登录结果
print(f'登录结果：{lg.error_code} {lg.error_msg}')

# 2. 定义参数
# 宁德时代的股票代码（深交所：300750.SZ）
stock_code = "300750.SZ"
# 时间范围：2020年1月1日到2025年11月30日
start_date = "2020-01-01"
end_date = "2025-11-30"
# 需要的字段（baostock原始字段）
fields = "date,open,close,high,low"

# 3. 获取日线数据
rs = bs.query_history_k_data_plus(
    code=stock_code,
    fields=fields,
    start_date=start_date,
    end_date=end_date,
    frequency="d",  # d表示日线，可选：d=日k线、w=周、m=月、5=5分钟等
    adjustflag="2"  # 3表示不复权，1=后复权，2=前复权
)

# 4. 处理数据，转换为DataFrame
data_list = []
while (rs.error_code == '0') & rs.next():
    # 获取一条记录，将记录合并到列表
    data_list.append(rs.get_row_data())

# 构建DataFrame
df = pd.DataFrame(
    data_list,
    columns=rs.fields  # 原始列名：date,open,close,high,low
)

# 5. 数据清洗与字段补充
# 转换数据类型（原始数据为字符串，需转为数值型）
df['open'] = pd.to_numeric(df['open'], errors='coerce')
df['close'] = pd.to_numeric(df['close'], errors='coerce')
df['high'] = pd.to_numeric(df['high'], errors='coerce')
df['low'] = pd.to_numeric(df['low'], errors='coerce')

# 转换date字段为日期格式（可选，导出后Excel中日期可正常筛选）
df['date'] = pd.to_datetime(df['date'], errors='coerce')

# 重命名字段为需求的名称
df.rename(
    columns={
        'open': 'open_price',
        'close': 'close_price',
        'high': 'high_price',
        'low': 'low_price'
    },
    inplace=True
)

# 补充标的字段（target）：宁德时代（或股票代码）
df['target'] = "宁德时代(300750.SZ)"

# 调整字段顺序
df = df[['date', 'target', 'open_price', 'close_price', 'high_price', 'low_price']]

# 6. 导出Excel到指定路径
# 定义导出路径
output_path = r"C:\Users\doe\Desktop\output"
# 定义文件名
file_name = "日线数据.xlsx"
# 拼接完整的文件路径
full_file_path = os.path.join(output_path, file_name)

# 检查目录是否存在，不存在则创建
if not os.path.exists(output_path):
    os.makedirs(output_path)
    print(f"目录 {output_path} 不存在，已自动创建")

# 导出DataFrame到Excel（使用openpyxl引擎，需提前安装：pip install openpyxl）
df.to_excel(full_file_path, index=False, engine='openpyxl')
print(f"数据已成功导出到：{full_file_path}")

# 7. 登出baostock
bs.logout()

# 查看数据前几行
print(df.head())